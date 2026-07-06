import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from bing_crawler_lab.bing_client import fetch_bing_search_html
from bing_crawler_lab.bing_parser import parse_bing_results
from bing_crawler_lab.browser_manager import (
    get_browser_profiles,
    start_browser,
    stop_browser,
)
from bing_crawler_lab.config import settings
from bing_crawler_lab.cache import TTLCache
from bing_crawler_lab.circuit_breaker import should_open_circuit
from bing_crawler_lab.profile_pool import ManagedProfile, ProfilePool
from bing_crawler_lab.schemas import SearchError, SearchResponse, SearchResult, StatusResponse
from bing_crawler_lab.tracing import set_trace_attribute

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await start_browser()
    profile_pool.load(get_browser_profiles())
    try:
        yield
    finally:
        await stop_browser()

app = FastAPI(title="Bing Crawler Lab", lifespan=lifespan)
search_cache = TTLCache[list[SearchResult]](
    ttl_seconds=settings.cache_ttl_seconds,
    max_size=settings.cache_max_size,
)
error_cache = TTLCache[SearchError](
    ttl_seconds=settings.error_cache_ttl_seconds,
    max_size=settings.cache_max_size,
)
search_lock = asyncio.Lock()
profile_pool = ProfilePool()

last_bing_request_at: float = 0.0

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/status", response_model=StatusResponse)
async def status() -> StatusResponse:
    seconds_since_last_request = None
    if last_bing_request_at > 0:
        seconds_since_last_request = time.perf_counter() - last_bing_request_at

    return StatusResponse(
        status="ok",
        cache={
            "search": search_cache.stats(),
            "error": error_cache.stats(),
        },
        circuitBreaker=None,
        profiles=profile_pool.status(),
        profile={
            "headless": settings.headless,
            "browserProfileDir": settings.browser_profile_dir,
            "diagnosticDir": settings.diagnostic_dir,
            "locale": settings.locale,
            "timezoneId": settings.timezone_id,
            "viewportWidth": settings.viewport_width,
            "viewportHeight": settings.viewport_height,
            "bingSetlang": settings.bing_setlang,
            "bingCc": settings.bing_cc,
        },
        throttle={
            "serializeBingRequests": settings.serialize_bing_requests,
            "minRequestIntervalSeconds": settings.min_request_interval_seconds,
            "secondsSinceLastBingRequest": seconds_since_last_request,
        },
    )


@app.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(min_length=1),
    pageno: int = Query(default=1, ge=1),
    format: str = Query(default="json"),
    count: int = Query(default=10, ge=1, le=20),
) -> SearchResponse:
    start_time = time.perf_counter()
    cache_key = f"{q.strip()}:{pageno}:{count}"

    cached_results = search_cache.get(cache_key)
    if cached_results is not None:
        set_trace_attribute("bing.outcome", "cache_hit")
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(f"search cache_hit key={cache_key} elapsed_ms={elapsed_ms:.1f}")
        return SearchResponse(results=cached_results)

    cached_error = error_cache.get(cache_key)
    if cached_error is not None:
        set_trace_attribute("bing.outcome", "error_cache_hit")
        set_trace_attribute("bing.error.type", cached_error.error_type)
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(f"search error_cache_hit key={cache_key} elapsed_ms={elapsed_ms:.1f}")
        raise search_http_exception(cached_error)

    if settings.serialize_bing_requests:
        async with search_lock:
            return await run_uncached_search(q, pageno, count, cache_key, start_time)

    return await run_uncached_search(q, pageno, count, cache_key, start_time)

async def run_uncached_search(
    q: str,
    pageno: int,
    count: int,
    cache_key: str,
    start_time: float,
) -> SearchResponse:
    cached_results = search_cache.get(cache_key)
    if cached_results is not None:
        set_trace_attribute("bing.outcome", "cache_hit")
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(f"search cache_hit_after_lock key={cache_key} elapsed_ms={elapsed_ms:.1f}")
        return SearchResponse(results=cached_results)

    profile = select_profile_or_raise(cache_key, start_time)

    try:
        await wait_before_bing_request()
        html = await fetch_bing_search_html(
            profile.browser.context,
            q,
            page_number=pageno,
        )
        results = parse_bing_results(html, count=count)
        search_cache.set(cache_key, results)

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        set_trace_attribute("bing.outcome", "success")
        set_trace_attribute("bing.result.count", len(results))
        set_trace_attribute("bing.request.elapsed_ms", elapsed_ms)
        print(
            f"search cache_miss key={cache_key} "
            f"profile={profile.browser.name} "
            f"results={len(results)} elapsed_ms={elapsed_ms:.1f}"
        )

        return SearchResponse(results=results)
    except SearchError as exc:
        set_trace_attribute("bing.error.type", exc.error_type)
        if should_open_circuit(exc):
            set_trace_attribute("bing.circuit.action", "opened")
            profile_pool.open_circuit(profile, exc)
            print(
                f"search circuit_opened key={cache_key} "
                f"profile={profile.browser.name} "
                f"type={exc.error_type} cooldown_seconds="
                f"{settings.verification_cooldown_seconds:.1f}"
            )

        error_cache.set(cache_key, exc)

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(
            f"search error key={cache_key} profile={profile.browser.name} "
            f"type={exc.error_type} message={exc.message} "
            f"elapsed_ms={elapsed_ms:.1f}"
        )
        raise search_http_exception(exc) from exc


def select_profile_or_raise(cache_key: str, start_time: float) -> ManagedProfile:
    profile = profile_pool.select()
    if profile is not None:
        set_trace_attribute("bing.profile.name", profile.browser.name)
        return profile

    error = profile_pool.unavailable_error()
    set_trace_attribute("bing.outcome", "search_unavailable")
    set_trace_attribute("bing.error.type", error.error_type)
    set_trace_attribute(
        "bing.circuit.retry_after_seconds",
        error.retry_after_seconds,
    )
    elapsed_ms = (time.perf_counter() - start_time) * 1000
    print(
        f"search unavailable key={cache_key} "
        f"retry_after_seconds={error.retry_after_seconds} "
        f"elapsed_ms={elapsed_ms:.1f}"
    )
    raise search_http_exception(error)


def search_http_exception(error: SearchError) -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={
            "message": error.message,
            "reason": error.reason,
            "type": error.error_type,
            "evidencePath": error.evidence_path,
            "retryAfterSeconds": error.retry_after_seconds,
        },
    )


async def wait_before_bing_request() -> None:
    global last_bing_request_at

    min_interval = settings.min_request_interval_seconds
    if min_interval <= 0:
        last_bing_request_at = time.perf_counter()
        return

    now = time.perf_counter()
    elapsed = now - last_bing_request_at
    wait_seconds = min_interval - elapsed

    if wait_seconds > 0:
        print(f"search throttle sleep_seconds={wait_seconds:.2f}")
        await asyncio.sleep(wait_seconds)

    last_bing_request_at = time.perf_counter()
