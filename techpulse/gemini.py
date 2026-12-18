"""Gemini Developer API adapter for explicitly unbilled projects."""

import json
import time

import requests

from .summaries import PROMPT, SCHEMA, ProviderUnavailable, SummaryError

MODEL = "gemini-3.1-flash-lite"
TIMEOUT = (5, 15)


class GeminiProvider:
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.cache_namespace = f"gemini:{model}"
        self.endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def summarize(self, headline: str, description: str) -> object:
        payload = {
            "systemInstruction": {"parts": [{"text": PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(
                {"headline": headline, "description": description}, ensure_ascii=False
            )}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": SCHEMA,
                "maxOutputTokens": 2560,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }
        for attempt in range(2):
            try:
                response = requests.post(
                    self.endpoint, headers={"x-goog-api-key": self.api_key},
                    json=payload, timeout=TIMEOUT, allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt:
                    raise ProviderUnavailable("Gemini network failure") from None
            except requests.RequestException:
                raise ProviderUnavailable("Gemini request failure") from None
            else:
                status = response.status_code
                if status == 200:
                    return read_candidate(response)
                if status == 400:
                    if location_unsupported(response):
                        raise ProviderUnavailable(
                            "Gemini HTTP 400: free-tier API access unavailable from this location"
                        )
                    if provider_wide_bad_request(response):
                        raise ProviderUnavailable("Gemini HTTP 400: provider rejected the request configuration")
                    # Content-specific rejection: skip this item, keep summarizing later ones.
                    raise SummaryError("Gemini rejected this item (HTTP 400)")
                if status not in {500, 502, 503, 504} or attempt:
                    raise ProviderUnavailable(f"Gemini HTTP {status}")
            time.sleep(1)
        raise ProviderUnavailable("Gemini retry limit reached")


def _error_fields(response: requests.Response) -> tuple[str, str]:
    try:
        error = response.json()["error"]
        message, status = error.get("message", ""), error.get("status", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", ""
    return (message if isinstance(message, str) else "",
            status if isinstance(status, str) else "")


def location_unsupported(response: requests.Response) -> bool:
    message, _ = _error_fields(response)
    return "location is not supported" in message.casefold()


def provider_wide_bad_request(response: requests.Response) -> bool:
    """True for HTTP 400s that will recur for every item (bad key/config)."""
    message, status = _error_fields(response)
    text = f"{status} {message}".casefold()
    return any(marker in text for marker in (
        "api_key_invalid", "api key not valid", "permission_denied",
        "unauthenticated", "invalid api key",
    ))


def read_candidate(response: requests.Response) -> object:
    try:
        candidate = response.json()["candidates"][0]
        if candidate["finishReason"] != "STOP":
            raise ValueError
        parts = candidate["content"]["parts"]
        text = "".join(part["text"] for part in parts if not part.get("thought"))
        return json.loads(text)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise SummaryError("invalid Gemini response") from None
