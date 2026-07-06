from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    url: str
    title: str
    content: str
    publishedDate: str | None = Field(default=None)


class SearchResponse(BaseModel):
    results: list[SearchResult]


class SearchOptions(BaseModel):
    query: str
    page_number: int = Field(default=1, ge=1)
    count: int = Field(default=10, ge=1, le=20)


class SearchError(Exception):
    def __init__(
        self,
        message: str,
        reason: str,
        error_type: str = "search_error",
        evidence_path: str | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        self.message = message
        self.reason = reason
        self.error_type = error_type
        self.evidence_path = evidence_path
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class CacheStatus(BaseModel):
    size: int
    maxSize: int
    ttlSeconds: int


class CircuitStatus(BaseModel):
    isOpen: bool
    cooldownSeconds: float
    retryAfterSeconds: float
    sourceErrorType: str | None = None
    reason: str | None = None
    evidencePath: str | None = None


class ProfileStatus(BaseModel):
    headless: bool
    browserProfileDir: str
    diagnosticDir: str
    locale: str
    timezoneId: str
    viewportWidth: int
    viewportHeight: int
    bingSetlang: str
    bingCc: str


class ThrottleStatus(BaseModel):
    serializeBingRequests: bool
    minRequestIntervalSeconds: float
    secondsSinceLastBingRequest: float | None


class StatusResponse(BaseModel):
    status: str
    cache: dict[str, CacheStatus]
    circuitBreaker: CircuitStatus | None = None
    profiles: list[dict[str, object]]
    profile: ProfileStatus
    throttle: ThrottleStatus
