"""Bounded retries for read-only Google API requests."""

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


def read_json(request, timeout):
    for attempt in range(MAX_ATTEMPTS):
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code not in RETRYABLE_STATUS or attempt == MAX_ATTEMPTS - 1:
                raise
            retry_after = error.headers.get("Retry-After", "") if error.headers else ""
            delay = min(int(retry_after), 30) if retry_after.isascii() and retry_after.isdecimal() else 2 ** attempt
            error.close()
        except (URLError, TimeoutError):
            if attempt == MAX_ATTEMPTS - 1:
                raise
            delay = 2 ** attempt
        time.sleep(delay)
