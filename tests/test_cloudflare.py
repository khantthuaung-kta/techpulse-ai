import json
import os
from unittest.mock import Mock

import pytest

from techpulse import __main__ as cli
from techpulse.cloudflare import (
    CAP,
    MODEL,
    OnGroqRateLimit,
    WorkersAI,
    configured_workers_ai,
)
from techpulse.summaries import ProviderRateLimited, ProviderUnavailable, SummaryError

ACCOUNT = "a" * 32


def test_only_rate_limit_switches_and_does_not_retry_groq():
    first = {"headline": "primary"}
    other = {"headline": "backup"}
    primary = Mock(cache_namespace="groq", **{"summarize.side_effect": [first, ProviderRateLimited()]})
    backup = Mock(cache_namespace="cloudflare", **{"summarize.return_value": other})
    provider = OnGroqRateLimit(primary, backup)
    assert provider.summarize("a", "one") == first
    assert provider.summarize("b", "two") == other
    assert provider.summarize("c", "three") == other
    assert primary.summarize.call_count == 2
    assert backup.summarize.call_count == 2


@pytest.mark.parametrize("error", [SummaryError(), ProviderUnavailable("Groq HTTP 403")])
def test_other_primary_errors_do_not_trigger_backup(error):
    primary = Mock(cache_namespace="groq", **{"summarize.side_effect": error})
    backup = Mock(cache_namespace="cloudflare")
    with pytest.raises(type(error)):
        OnGroqRateLimit(primary, backup).summarize("a", "one")
    backup.summarize.assert_not_called()


def test_workers_ai_request_and_cap(monkeypatch):
    result = {"headline": "မြန်မာစာ"}
    post = Mock(return_value=Mock(status_code=200, **{
        "json.return_value": {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]},
    }))
    monkeypatch.setattr("techpulse.cloudflare.requests.post", post)
    provider = WorkersAI(ACCOUNT, "mock-token")
    for _ in range(CAP):
        assert provider.summarize("Title", "Publisher source") == result
    with pytest.raises(ProviderUnavailable, match="request cap"):
        provider.summarize("Another", "Publisher source")
    assert post.call_count == CAP
    args, kwargs = post.call_args
    assert args == (f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1/chat/completions",)
    assert kwargs["headers"] == {"Authorization": "Bearer mock-token"}
    assert kwargs["allow_redirects"] is False
    assert kwargs["json"]["model"] == MODEL
    assert kwargs["json"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert json.loads(kwargs["json"]["messages"][1]["content"]) == {
        "headline": "Title", "description": "Publisher source",
    }


def test_workers_ai_rejects_errors_without_returning_secret(monkeypatch):
    response = Mock(status_code=403)
    monkeypatch.setattr("techpulse.cloudflare.requests.post", Mock(return_value=response))
    with pytest.raises(ProviderUnavailable, match=r"^Workers AI HTTP 403$"):
        WorkersAI(ACCOUNT, "mock-token").summarize("a", "b")
    response.json.assert_not_called()


def test_backup_requires_free_plan_and_account(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "mock-token")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", ACCOUNT)
    monkeypatch.setenv("CLOUDFLARE_FREE_TIER_CONFIRMED", "false")
    assert configured_workers_ai() is None
    monkeypatch.setenv("CLOUDFLARE_FREE_TIER_CONFIRMED", "true")
    assert configured_workers_ai() is not None
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a/b")
    assert configured_workers_ai() is None


def test_smoke_never_needs_telegram(monkeypatch):
    load_credentials = Mock(side_effect=AssertionError("must not use Telegram"))
    monkeypatch.setattr(cli, "load_credentials", load_credentials)
    run = Mock(return_value=0)
    monkeypatch.setattr(cli, "smoke_test", run)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert cli.main(["--check-cloudflare"]) == 0
    assert not os.getenv("TELEGRAM_CHAT_ID")
    run.assert_called_once()
    load_credentials.assert_not_called()


@pytest.mark.parametrize("valid", [True, False])
def test_demo_is_one_plain_message_only_after_both_valid(monkeypatch, valid):
    from techpulse import cloudflare

    call_count = 0

    def summarize(headline, description):
        nonlocal call_count
        call_count += 1
        if not valid and call_count == 2:
            return {}
        return {
            "headline": "မြန်မာသတင်း ခေါင်းစဉ်",
            "summary": "ပြောင်းလဲမှုကို မြန်မာလို ရှင်းပြထားပါတယ်။",
            "relevance": "အသုံးပြုသူက ကိုယ့်စီမံကိန်းမှာ စမ်းလို့ရပါတယ်။",
            "evidence": description,
        }

    provider = Mock(cache_namespace="workers", summarize=summarize)
    monkeypatch.setattr(cloudflare, "configured_workers_ai", lambda: provider)
    credentials = Mock(return_value=("mock-token", "mock-chat"))
    deliver = Mock()
    monkeypatch.setattr(cloudflare, "load_credentials", credentials)
    monkeypatch.setattr(cloudflare, "send_messages", deliver)
    assert cloudflare.smoke_test(send_demo=True) == (0 if valid else 1)
    if valid:
        deliver.assert_called_once()
        assert deliver.call_args.kwargs["parse_mode"] is None
        messages = deliver.call_args.args[0]
        assert len(messages) == 1 and "DEMO" in messages[0]
        assert "1. မြန်မာသတင်း" in messages[0] and "2. မြန်မာသတင်း" in messages[0]
    else:
        deliver.assert_not_called()
        credentials.assert_not_called()
