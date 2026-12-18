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
from .telegram import TelegramError, load_credentials, send_messages

LOG = logging.getLogger(__name__)
MODEL = "@cf/google/gemma-4-26b-a4b-it"
CAP = 5
FENCE = re.compile(r"\A```(?:json)?\s*(\{.*\})\s*```\Z", re.S | re.I)


class WorkersAI:
    cache_namespace = f"workers-ai:{MODEL}:v1"

    def __init__(self, account_id: str, token: str) -> None:
        if not re.fullmatch(r"[0-9a-fA-F]{32}", account_id):
            raise ValueError("Invalid Cloudflare account ID.")
        self.url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions"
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
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": PROMPT + "\nReturn one JSON object with string keys "
                         "headline, summary, relevance, evidence. Do not use code fences."},
                        {"role": "user", "content": json.dumps(
                            {"headline": headline, "description": description}, ensure_ascii=False
                        )},
                    ],
                    "max_completion_tokens": 1536,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "temperature": 0.2,
                },
                timeout=(5, 65),
                allow_redirects=False,
            )
        except requests.RequestException:
            raise ProviderUnavailable("Workers AI network failure") from None
        if response.status_code != 200:
            raise ProviderUnavailable(f"Workers AI HTTP {response.status_code}")
        try:
            payload = response.json()
            # Some Workers AI gateways wrap the Chat Completions envelope.
            choice = payload.get("result", payload)["choices"][0]
            if choice.get("finish_reason") == "length":
                raise SummaryError("Workers AI output reached the completion limit")
            raw = choice["message"]["content"]
            if not isinstance(raw, str) or not raw.strip():
                raise SummaryError("Workers AI response had no final answer")
            cleaned = raw.strip()
            match = FENCE.fullmatch(cleaned)
            return json.loads(match[1] if match else cleaned)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            raise SummaryError("Invalid Workers AI chat completion JSON") from None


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


def smoke_test(*, send_demo: bool = False) -> int:
    """Validate two real inferences; send a labeled demo only when explicitly requested."""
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
    blocks = []
    try:
        for headline, description in fixtures:
            result = validate_summary(fallback.summarize(headline, description), headline, description)
            blocks.append(f"{result.headline}\n\nဘာဖြစ်တာလဲ။ {result.summary}\n\n"
                          f"ဘာကြောင့် အရေးပါသလဲ။ {result.relevance}")
    except ProviderUnavailable as error:
        LOG.error("Workers AI smoke test failed: %s", error)
        return 1
    except SummaryError as error:
        LOG.error("Workers AI smoke test rejected a response: %s", error)
        return 1
    if send_demo:
        # Never touch the scheduled delivery ledger or send a partially validated demo.
        message = "TechPulse AI · DEMO\nစမ်းသပ်ဒေတာပါ။ တကယ့်သတင်း မဟုတ်ပါ။\n\n" + "\n\n".join(
            f"{number}. {block}" for number, block in enumerate(blocks, 1)
        )
        if len(message.encode("utf-16-le")) // 2 > 4096:
            LOG.error("Demo too long for one Telegram message. Nothing sent.")
            return 1
        try:
            token, chat_id = load_credentials()
            send_messages([message], token, chat_id, parse_mode=None)
        except TelegramError as error:
            LOG.error("Demo delivery not confirmed: %s", error)
            return 1
        LOG.info("Exactly one TechPulse demo message was acknowledged by Telegram.")
    else:
        print("\n\n".join(blocks))
        LOG.info("Workers AI smoke test passed: two validated Burmese stories, no Telegram send.")
    return 0
