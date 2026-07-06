from dataclasses import dataclass
from pathlib import Path
import re
import time

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class PageDiagnosis:
    page_type: str
    reason: str


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.split())


def diagnose_bing_page(html: str) -> PageDiagnosis:
    soup = BeautifulSoup(html, "html.parser")
    text = clean_text(soup.get_text(" "))
    lowered_html = html.lower()
    lowered_text = text.lower()

    if soup.select_one("li.b_algo") is not None:
        return PageDiagnosis("normal_results", "organic_results_found")

    turnstile_marker = detect_turnstile_marker(lowered_html)
    if turnstile_marker:
        return PageDiagnosis("turnstile_verification", turnstile_marker)

    verification_marker = detect_verification_marker(lowered_text)
    if verification_marker:
        return PageDiagnosis("verification_page", verification_marker)

    return PageDiagnosis("empty_or_blocked_serp", summarize_text(text))


def detect_turnstile_marker(lowered_html: str) -> str | None:
    markers = [
        "challenges.cloudflare.com/turnstile",
        "cfconfig",
        "/challenge/verify",
        "captchasuccesspostmessage",
        "verificationcomplete",
    ]
    for marker in markers:
        if marker in lowered_html:
            return marker
    return None


def detect_verification_marker(lowered_text: str) -> str | None:
    markers = [
        "请验证你是真人",
        "请解决以下难题以继续",
        "正在验证",
        "verify you are human",
        "unusual traffic",
        "captcha",
        "robot",
    ]
    for marker in markers:
        if marker.lower() in lowered_text:
            return marker
    return None


def summarize_text(text: str, limit: int = 240) -> str:
    summary = clean_text(text)
    if not summary:
        return "no_visible_text"
    return summary[:limit]


def build_diagnostic_stem(query: str, page_type: str) -> str:
    safe_query = re.sub(r"[^a-zA-Z0-9_-]+", "-", query.strip())[:48].strip("-")
    if not safe_query:
        safe_query = "query"
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    return f"bing-{page_type}-{safe_query}-{timestamp}"


def write_html_diagnostic(directory: Path, stem: str, html: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    html_path = directory / f"{stem}.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path
