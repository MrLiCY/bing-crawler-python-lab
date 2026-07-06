from pathlib import Path
from urllib.parse import urlencode

from playwright.async_api import BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from bing_crawler_lab.bing_diagnostics import (
    build_diagnostic_stem,
    diagnose_bing_page,
    write_html_diagnostic,
)
from bing_crawler_lab.config import settings
from bing_crawler_lab.schemas import SearchError


def build_bing_search_url(query: str, page_number: int = 1) -> str:
    first = max(page_number - 1, 0) * 10 + 1
    params = {
        "q": query,
        "first": str(first),
        "setlang": settings.bing_setlang,
        "cc": settings.bing_cc,
    }
    return f"https://www.bing.com/search?{urlencode(params)}"


async def get_page_content_with_retry(page, retry_count: int = 3) -> str:
    last_error: Exception | None = None

    for _ in range(retry_count):
        try:
            return await page.content()
        except Exception as exc:
            last_error = exc
            await page.wait_for_timeout(1000)

    raise last_error or RuntimeError("Failed to get page content")


async def fetch_bing_search_html(
    context: BrowserContext,
    query: str,
    page_number: int = 1,
) -> str:
    url = build_bing_search_url(query, page_number)
    page = None

    try:
        page = await context.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=60_000)

        try:
            await page.wait_for_selector("li.b_algo", state="attached", timeout=15_000)
        except PlaywrightTimeoutError as exc:
            html = await get_page_content_with_retry(page)
            diagnosis = diagnose_bing_page(html)
            evidence_path = await save_page_diagnostic(page, query, diagnosis.page_type, html)
            raise SearchError(
                message=message_for_page_type(diagnosis.page_type),
                reason=diagnosis.reason,
                error_type=diagnosis.page_type,
                evidence_path=evidence_path,
            ) from exc

        try:
            await page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass

        html = await get_page_content_with_retry(page)
        diagnosis = diagnose_bing_page(html)
        if diagnosis.page_type != "normal_results":
            evidence_path = await save_page_diagnostic(page, query, diagnosis.page_type, html)
            raise SearchError(
                message=message_for_page_type(diagnosis.page_type),
                reason=diagnosis.reason,
                error_type=diagnosis.page_type,
                evidence_path=evidence_path,
            )

        return html
    except SearchError:
        raise
    except PlaywrightTimeoutError as exc:
        raise SearchError(
            message="Bing search timed out.",
            reason=str(exc),
            error_type="timeout",
        ) from exc
    except PlaywrightError as exc:
        raise SearchError(
            message="Bing browser automation failed.",
            reason=str(exc),
            error_type="browser_error",
        ) from exc
    finally:
        if page is not None:
            await page.close()


def message_for_page_type(page_type: str) -> str:
    if page_type == "turnstile_verification":
        return "Bing verification required."
    if page_type == "verification_page":
        return "Bing returned a verification page."
    if page_type == "empty_or_blocked_serp":
        return "Bing returned an empty or blocked result page."
    return "Bing did not return a normal result page."


async def save_page_diagnostic(page, query: str, page_type: str, html: str) -> str:
    directory = Path(settings.diagnostic_dir)
    stem = build_diagnostic_stem(query, page_type)
    html_path = write_html_diagnostic(directory, stem, html)
    png_path = directory / f"{stem}.png"
    await page.screenshot(path=str(png_path), full_page=True)
    return str(png_path if png_path.exists() else html_path)
