import time

from bing_crawler_lab.schemas import SearchError


class CircuitBreaker:
    def __init__(self, cooldown_seconds: float) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._opened_until: float = 0.0
        self._reason = ""
        self._source_error_type = ""
        self._evidence_path: str | None = None

    def open_from_error(self, error: SearchError) -> None:
        if self.cooldown_seconds <= 0:
            return

        self._opened_until = time.monotonic() + self.cooldown_seconds
        self._reason = error.reason
        self._source_error_type = error.error_type
        self._evidence_path = error.evidence_path

    def get_open_error(self) -> SearchError | None:
        retry_after = self.retry_after_seconds()
        if retry_after <= 0:
            return None

        return SearchError(
            message="Bing crawler is cooling down after verification.",
            reason=(
                f"profile_circuit_open; source={self._source_error_type}; "
                f"retry_after_seconds={retry_after:.1f}; reason={self._reason}"
            ),
            error_type="profile_circuit_open",
            evidence_path=self._evidence_path,
            retry_after_seconds=retry_after,
        )

    def retry_after_seconds(self) -> float:
        return max(0.0, self._opened_until - time.monotonic())

    def status(self) -> dict[str, object]:
        retry_after = self.retry_after_seconds()
        return {
            "isOpen": retry_after > 0,
            "cooldownSeconds": self.cooldown_seconds,
            "retryAfterSeconds": retry_after if retry_after > 0 else 0.0,
            "sourceErrorType": self._source_error_type or None,
            "reason": self._reason or None,
            "evidencePath": self._evidence_path,
        }


def should_open_circuit(error: SearchError) -> bool:
    return error.error_type in {"turnstile_verification", "verification_page"}
