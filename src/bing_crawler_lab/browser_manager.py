from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import BrowserContext, Playwright, async_playwright

from bing_crawler_lab.config import settings


@dataclass(frozen=True)
class BrowserProfile:
    name: str
    profile_dir: str
    context: BrowserContext


_playwright: Playwright | None = None
_profiles: list[BrowserProfile] = []


async def start_browser() -> None:
    global _playwright, _profiles

    if _profiles:
        return

    _playwright = await async_playwright().start()

    for index, profile_dir in enumerate(get_profile_dirs()):
        context = await _playwright.chromium.launch_persistent_context(
            user_data_dir=str(Path(profile_dir)),
            headless=settings.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ],
            user_agent=settings.user_agent,
            locale=settings.locale,
            timezone_id=settings.timezone_id,
            viewport={
                "width": settings.viewport_width,
                "height": settings.viewport_height,
            },
        )
        _profiles.append(
            BrowserProfile(
                name=f"profile-{index}",
                profile_dir=profile_dir,
                context=context,
            )
        )


async def stop_browser() -> None:
    global _playwright, _profiles

    for profile in _profiles:
        await profile.context.close()
    _profiles = []

    if _playwright is not None:
        await _playwright.stop()
        _playwright = None


def get_browser_profiles() -> list[BrowserProfile]:
    if not _profiles:
        raise RuntimeError("Browser profiles are not started")
    return _profiles


def get_profile_dirs() -> list[str]:
    configured_dirs = [
        item.strip()
        for item in settings.browser_profile_dirs.split(",")
        if item.strip()
    ]
    if configured_dirs:
        return configured_dirs

    return [settings.browser_profile_dir]
