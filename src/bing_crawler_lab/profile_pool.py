from dataclasses import dataclass

from bing_crawler_lab.browser_manager import BrowserProfile
from bing_crawler_lab.circuit_breaker import CircuitBreaker
from bing_crawler_lab.config import settings
from bing_crawler_lab.schemas import SearchError


@dataclass
class ManagedProfile:
    browser: BrowserProfile
    breaker: CircuitBreaker


class ProfilePool:
    def __init__(self) -> None:
        self._profiles: list[ManagedProfile] = []
        self._next_index = 0

    def load(self, browser_profiles: list[BrowserProfile]) -> None:
        self._profiles = [
            ManagedProfile(
                browser=browser_profile,
                breaker=CircuitBreaker(settings.verification_cooldown_seconds),
            )
            for browser_profile in browser_profiles
        ]
        self._next_index = 0

    def select(self) -> ManagedProfile | None:
        if not self._profiles:
            return None

        total = len(self._profiles)
        for offset in range(total):
            index = (self._next_index + offset) % total
            profile = self._profiles[index]
            if profile.breaker.get_open_error() is None:
                self._next_index = (index + 1) % total
                return profile

        return None

    def open_circuit(self, profile: ManagedProfile, error: SearchError) -> None:
        profile.breaker.open_from_error(error)

    def unavailable_error(self) -> SearchError:
        return SearchError(
            message="No healthy Bing browser profile is available.",
            reason="all_profiles_unavailable",
            error_type="search_unavailable",
            retry_after_seconds=self.min_retry_after_seconds(),
        )

    def min_retry_after_seconds(self) -> float | None:
        retry_values = [
            retry_after
            for profile in self._profiles
            if (retry_after := profile.breaker.retry_after_seconds()) > 0
        ]
        if not retry_values:
            return None
        return min(retry_values)

    def status(self) -> list[dict[str, object]]:
        return [
            {
                "name": profile.browser.name,
                "browserProfileDir": profile.browser.profile_dir,
                "status": (
                    "cooling_down"
                    if profile.breaker.retry_after_seconds() > 0
                    else "healthy"
                ),
                "circuitBreaker": profile.breaker.status(),
            }
            for profile in self._profiles
        ]

    def total_count(self) -> int:
        return len(self._profiles)

    def available_count(self) -> int:
        return sum(
            1
            for profile in self._profiles
            if profile.breaker.get_open_error() is None
        )
