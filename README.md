# TechPulse AI

A daily Telegram digest for developers following Python, Odoo, AI, and Japan IT. It ranks stories from publisher feeds, GitHub releases, and Hacker News, then turns source-backed stories into a readable Burmese briefing.

- **Daily delivery:** 07:00 Yangon time via GitHub Actions.
- **Burmese digest:** Up to five validated stories, with what changed, why it matters, and links to the original sources.
- **Backup:** Groq writes first. On HTTP 429 only, Cloudflare Workers AI (Gemma 4) picks up the remaining stories. If neither produces a valid summary, Burmese mode does not send a headline-only digest.

[Offline preview](docs/portfolio.md) · [Deployment and recovery](docs/deployment.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md)

## Try it locally

Requires Python 3.12. From the repository root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.demo
```

The offline demo needs no credentials or network access. For live sources without AI or Telegram delivery, run `AI_PROVIDER=off python -m techpulse --dry-run`. A normal `--dry-run` can use your configured AI quota.

## Configure scheduled delivery

In **Settings → Secrets and variables → Actions**, set the following:

| Purpose | Repository variables | Repository secrets |
| --- | --- | --- |
| Telegram | — | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| Groq (primary) | `AI_PROVIDER=groq`, `GROQ_FREE_TIER_CONFIRMED=true` | `GROQ_API_KEY` |
| Cloudflare (optional backup) | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_FREE_TIER_CONFIRMED=true` | `CLOUDFLARE_API_TOKEN` |

Only set a Free Tier confirmation after verifying the account's plan. Use an account-scoped Workers AI token, not a global API key. Never commit secrets. For local configuration, copy `.env.example` to `.env` and add the settings you need there.

Open **Actions → Daily TechPulse AI digest → Run workflow** on `main`:

- Leave **Send a live Telegram digest** unchecked to preview without posting.
- **Test Workers AI** simulates Groq hitting its rate limit, then checks two synthetic stories against Cloudflare without posting.
- **Send ONE labeled synthetic demo** sends one test message through the bot only if both stories validate. Do not select it for ordinary previews.

<a name="optional-burmese-summaries-with-gemini"></a>

### Other modes

- **Gemini:** Instead of Groq, set `AI_PROVIDER=gemini`, `GEMINI_FREE_TIER_CONFIRMED=true`, and the `GEMINI_API_KEY` secret. Use an eligible API project with no linked billing.
- **No AI:** Set `AI_PROVIDER=off` for original headlines. To use the optional private digest inbox in this mode, configure `TECHPULSE_DIGEST_READ_TOKEN` with read-only access to the inbox and save the plain-text edition as `digests/YYYY-MM-DD.md` on its `main` branch.

### Delivery ledger and recovery

Scheduled delivery uses the Yangon date and stores one receipt in `delivery/YYYY-MM-DD.json` on `techpulse-delivery-state`. If a send times out or only partly arrives, check Telegram and the ledger before trying again. See the [recovery steps](docs/deployment.md#recover-a-failed-delivery).

## Customize

- Edit `feeds.toml` for sources and `preferences.toml` for ranking.
- Run `python -m techpulse --dry-run --explain` to inspect ranking decisions.
- Run `python -m techpulse --poll-telegram` for the optional interactive bot. Its `/help`, `/latest`, and bookmark commands are separate from scheduled delivery and don't call an AI provider.
