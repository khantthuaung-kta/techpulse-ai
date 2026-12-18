# TechPulse AI

TechPulse AI is a Python news bot that sends a **daily Burmese tech briefing to Telegram**. It is built for developers who want to keep up with Python, Odoo, AI, developer tools, and Japan IT without reading several feeds each morning.

### What a reader gets

Each edition can contain up to five stories: **what changed**, **why it matters or what to try**, and a link to the original source. GitHub Actions starts the daily job at **07:00 Yangon time**; Telegram arrival can be later.

1. Collect recent articles from publisher feeds, GitHub releases, and Hacker News.
2. Remove duplicates and rank the stories by freshness and topic preferences.
3. Use publisher-provided text to write and check Burmese summaries. Groq writes first; on HTTP 429, the optional Cloudflare Workers AI backup picks up unfinished stories. Headline-only or unvalidated items are skipped in Burmese mode.
4. Send the digest to the configured Telegram chat and record the receipt so reruns don't send the whole edition again.

[See an offline example](docs/portfolio.md) · [Architecture](docs/architecture.md) · [Deployment and recovery](docs/deployment.md)

## Setup from scratch

### 1. Get the project and preview it

Fork this repository on GitHub if you want your own scheduled bot. Clone your fork, replacing `YOUR-USER` below, and run the offline demo with Python 3.12:

```sh
git clone https://github.com/YOUR-USER/techpulse-ai.git
cd techpulse-ai
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.demo
```

The offline demo needs no keys. To fetch current sources without AI or Telegram, try `AI_PROVIDER=off python -m techpulse --dry-run`.

### 2. Create a Telegram bot and pick its destination

1. Open [@BotFather](https://t.me/BotFather), send `/newbot`, and save its token privately as `TELEGRAM_BOT_TOKEN`.
2. For a **private chat**, open your bot and send `/start`. Get the numeric chat ID from `message.chat.id` in [Telegram's getUpdates response](https://core.telegram.org/bots/api#getupdates). For a **public channel**, add the bot as an admin with permission to post and use the channel's `@username`. Save the destination as `TELEGRAM_CHAT_ID`.
3. Optionally test the connection locally: copy `.env.example` to `.env`, fill in those two values, then run `python -m techpulse --test-telegram`. That command sends one test message. Keep `.env` out of Git.

For a new private bot with no poller or webhook, this local command prints only the private chat IDs. Enter the token at the hidden prompt, not in the command itself:

```sh
python - <<'PY'
from getpass import getpass
import requests

token = getpass("Telegram bot token: ")
try:
    response = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15)
except requests.RequestException:
    raise SystemExit("Could not reach the Telegram Bot API.") from None
if not response.ok:
    raise SystemExit(f"Telegram returned HTTP {response.status_code}.")
for update in response.json().get("result", []):
    chat = update.get("message", {}).get("chat", {})
    if chat.get("type") == "private":
        print(chat["id"])
PY
```

### 3. Set the GitHub Actions configuration

Open your fork's **Settings → Secrets and variables → Actions**. Add the values below under **Variables** or **Secrets** as indicated:

| What to connect | Repository variables | Repository secrets |
| --- | --- | --- |
| Telegram | — | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| Groq for Burmese summaries | `AI_PROVIDER=groq`, `GROQ_FREE_TIER_CONFIRMED=true` | `GROQ_API_KEY` |
| Cloudflare as a Groq backup (optional) | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_FREE_TIER_CONFIRMED=true` | `CLOUDFLARE_API_TOKEN` |

Create a key in [Groq Console](https://console.groq.com/keys) and verify the organization is on the Free plan before setting its confirmation variable. For the optional backup, get the account ID and an account-scoped Workers AI token from the [Cloudflare REST API quickstart](https://developers.cloudflare.com/workers-ai/get-started/rest-api/). Set the Cloudflare confirmation variable only after verifying Workers Free. Don't put API keys in plain-text Variables or in the repo.

### 4. Preview, test, and let it run

Enable Actions on your fork and keep the daily workflow on the default branch. Open **Actions → Daily TechPulse AI digest → Run workflow**:

- **Preview first:** Leave the send boxes unchecked. Open the preview job logs and look for Burmese story text.
- **Check the backup:** Select **Test Workers AI** to simulate Groq hitting its limit and validate English and Japanese sample stories without sending to Telegram.
- **Send a labeled demo:** Select **Send ONE labeled synthetic demo** by itself to test the Cloudflare-to-Telegram path. To send an actual digest manually, use **Send a live Telegram digest** instead. A successful live send uses that day's delivery slot.

Then let the scheduled job run. Check the first scheduled run and confirm the message arrived in Telegram.

<a name="optional-burmese-summaries-with-gemini"></a>

## Other modes and customization

- **Gemini instead of Groq:** Set `AI_PROVIDER=gemini`, `GEMINI_FREE_TIER_CONFIRMED=true`, and the `GEMINI_API_KEY` secret. Use an eligible API project with no linked billing.
- **No AI:** Set `AI_PROVIDER=off` for original headlines. For the optional private digest inbox, use `TECHPULSE_DIGEST_READ_TOKEN` with read-only access to the inbox and publish the plain-text edition as `digests/YYYY-MM-DD.md` on its `main` branch.
- **Choose what you read:** Edit `feeds.toml` for sources and `preferences.toml` for ranking. Use `python -m techpulse --dry-run --explain` to see why items were selected.
- **Interactive bot:** Run `python -m techpulse --poll-telegram` for `/help`, `/latest`, and bookmarks. This mode doesn't call an AI provider.

### Delivery ledger and recovery

The scheduled job records one receipt per Yangon date in `delivery/YYYY-MM-DD.json` on `techpulse-delivery-state`. If a send times out or only partly arrives, check Telegram and the ledger before trying again. Follow the [recovery runbook](docs/deployment.md#recover-a-failed-delivery).

[Contributing and tests](CONTRIBUTING.md)
