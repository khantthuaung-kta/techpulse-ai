"""Optional, bounded Workers AI fallback for public publisher excerpts."""

import json
import logging
import os
import re

import requests

from .summaries import (
    PROMPT,
    ProviderRateLimited,
    ProviderUnavailable,
    SummaryError,
    SummaryProvider,
    validate_summary,
)

LOG = logging.getLogger(__name__)
MODEL = "@cf/google/gemma-4-26b-a4b-it"
CAP = 5
FENCE = re.compile(r"\A```(?:json)?\s*(\{.*\})\s*```\Z", re.S | re.I)


class WorkersAI:
    cache_namespace = f"workers-ai:{MODEL}:v1"

    def __init__(self, account_id: str, token: str) -> None:
        if not re.fullmatch(r"[0-9a-fA-F]{32}", account_id):
            raise ValueError("Invalid Cloudflare account ID.")
        self.url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{MODEL}"
        self.token = token
        self.remaining = CAP

    def summarize(self, headline: str, description: str) -> object:
        if not self.remaining:
            raise ProviderUnavailable("Workers AI per-digest request cap reached")
        self.remaining -= 1
        try:
            response = requests.post(
                self.url,
                headers={"Authorization": f"Bearer {self.token}"},
                json={
                    "messages": [
                        {"role": "system", "content": PROMPT + "\nReturn one JSON object with string keys "
                         "headline, summary, relevance, evidence. Do not use code fences."},
                        {"role": "user", "content": json.dumps(
                            {"headline": headline, "description": description}, ensure_ascii=False
                        )},
                    ],
                    "max_completion_tokens": 2048,
                    "temperature": 0.2,
                },
                timeout=(5, 50),
                allow_redirects=False,
            )
        except requests.RequestException:
            raise ProviderUnavailable("Workers AI network failure") from None
        if response.status_code != 200:
            raise ProviderUnavailable(f"Workers AI HTTP {response.status_code}")
        try:
            envelope = response.json()
            result = envelope["result"]
            if envelope.get("success") is not True or not isinstance(result, dict):
                raise TypeError
            raw = result.get("response")
            # The service documents both native result.response and chat-completions output.
            if raw is None:
                choice = result["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise TypeError
                raw = choice["message"]["content"]
            cleaned = raw.strip()
            match = FENCE.fullmatch(cleaned)
            return json.loads(match[1] if match else cleaned)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            raise SummaryError("Invalid Workers AI summary response") from None


class OnGroqRateLimit:
    """After Groq's first HTTP 429, send only unfinished articles to Workers AI."""

    def __init__(self, primary: SummaryProvider, backup: SummaryProvider) -> None:
        self.primary = primary
        self.backup = backup
        self.cache_namespace = f"{primary.cache_namespace}|{backup.cache_namespace}:on-429"
        self.primary_limited = False

    def summarize(self, headline: str, description: str) -> object:
        if not self.primary_limited:
            try:
                return self.primary.summarize(headline, description)
            except ProviderRateLimited:
                self.primary_limited = True
                LOG.info("Groq reached its rate limit; using Workers AI for remaining stories.")
        return self.backup.summarize(headline, description)


def configured_workers_ai() -> WorkersAI | None:
    if os.getenv("CLOUDFLARE_FREE_TIER_CONFIRMED", "").strip().lower() != "true":
        return None
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not token:
        return None
    try:
        return WorkersAI(account, token)
    except ValueError:
        return None


def smoke_test() -> int:
    """Run two real non-delivery probes using synthetic English and Japanese sources."""
    provider = configured_workers_ai()
    if provider is None:
        LOG.error("Workers AI smoke test needs verified Free configuration and credentials.")
        return 1
    fixtures = (
        ("FastAPI preview adds opt-in route metrics",
         "The FastAPI preview adds opt-in per-route request counts for local development. "
         "Metrics are disabled by default and the preview does not include latency histograms."),
        ("東京の店舗で受け取り試験。",
         "ある小売企業は、東京都内の一部店舗でオンライン注文の店頭受け取りを試験的に始めた。"
         "対象は一部の商品に限られ、試験終了後の継続は決まっていない。"),
    )
    # Force the same transition used in production, without exhausting the real Groq plan.
    class SimulatedLimitedGroq:
        cache_namespace = "smoke:simulated-groq-429"

        def summarize(self, headline: str, description: str) -> object:
            raise ProviderRateLimited("Simulated Groq HTTP 429")

    fallback = OnGroqRateLimit(SimulatedLimitedGroq(), provider)
    try:
        for headline, description in fixtures:
            result = validate_summary(fallback.summarize(headline, description), headline, description)
            print(f"\n{result.headline}\n{result.summary}\n{result.relevance}")
    except ProviderUnavailable as error:
        LOG.error("Workers AI smoke test failed: %s", error)
        return 1
    except SummaryError:
        LOG.error("Workers AI smoke test did not produce two valid Burmese summaries.")
        return 1
    LOG.info("Workers AI smoke test passed: two validated Burmese stories, no Telegram send.")
    return 0
