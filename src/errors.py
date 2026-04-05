from enum import Enum


class ErrorCode(str, Enum):
    URL_INVALID = "URL_INVALID"
    FETCH_BLOCKED = "FETCH_BLOCKED"
    EXTRACTION_EMPTY = "EXTRACTION_EMPTY"


class ScrapeError(Exception):
    def __init__(self, message: str, error_code: ErrorCode):
        super().__init__(message)
        self.error_code = error_code
