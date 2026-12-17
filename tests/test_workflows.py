import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAILY = (ROOT / ".github/workflows/daily-news.yml").read_text()
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.yml"))


def step_block(text, step_name):
    start = text.index(f"- name: {step_name}")
    rest = text[start + 1:]
    match = re.search(r"\n      - name: ", rest)
    return rest[:match.start()] if match else rest


def test_live_send_step_receives_all_required_secrets():
    send = step_block(DAILY, "Send the news digest to Telegram")
    for secret in (
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "TECHPULSE_DIGEST_READ_TOKEN",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
    ):
        assert f"{secret}: ${{{{ secrets.{secret} }}}}" in send, secret


def test_scheduled_path_uses_smoke_check_not_full_test_suite():
    assert "pytest" not in DAILY
    assert DAILY.count("python -m scripts.demo --check") == 2


def test_all_actions_are_sha_pinned():
    for workflow in WORKFLOWS:
        for line in workflow.read_text().splitlines():
            if "uses:" in line:
                assert re.search(r"uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d", line), (
                    workflow.name, line)


def test_pytest_is_a_dev_only_dependency():
    assert "pytest" not in (ROOT / "requirements.txt").read_text()
    assert "pytest" in (ROOT / "requirements-dev.txt").read_text()
