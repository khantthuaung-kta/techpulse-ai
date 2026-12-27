# Changelog

## Unreleased

- Added an optional Cloudflare Workers AI backup for Burmese summaries: when Groq returns HTTP 429, unfinished stories fall back to Workers AI instead of being skipped, with a **Test Workers AI** workflow option to validate the backup path without sending to Telegram.
- Fixed the daily workflow so the live send step receives `TECHPULSE_DIGEST_READ_TOKEN`; the Dot-authored digest is now reachable in scheduled delivery, not only in preview checks. Added a workflow-contract test for required send-step secrets.
- Hardened source collection with streaming response-size caps, early title limits, and an overall collection deadline that preserves partial-source results.
- Fixed the upstream release tracker to accept only each project's stable release tags (rejecting alpha/beta/rc and monorepo package releases), migrated `facebook/react` to `react/react`, and added fixture tests.
- Removed the full test suite from the scheduled preview/send path in favour of the offline demo smoke check; pytest and coverage tooling now live in `requirements-dev.txt`.
- Aligned and SHA-pinned GitHub Actions across workflows and applied the pending Dependabot dependency floors (requests, feedparser, pytest, Ruff, types-requests, checkout, setup-python).
- Removed the unused duplicate `select_articles()` ranking path; `rank_digest()` is the single ranking implementation.
- Local `--check-dot-preview` now loads `.env`, matching `--send` and `--dry-run`.
- A content-specific Gemini HTTP 400 now skips only that item instead of stopping summaries for the rest of the digest; location, auth, and quota failures still stop the provider.
- Strengthened the tracked-file credential scan with additional provider patterns and binary-file scanning.
- Added project/packaging metadata and coverage reporting; broadened Ruff rules. `python -m techpulse` is the canonical entry point (`python -m src.main` remains a compatibility alias).
- Added read-only CI for linting, type checks, regression tests, the offline demo, and dependency auditing.
- Documented architecture, deployment verification, failure recovery, and portfolio demonstration.

## Project milestones

- **Phase 5** · Local authorized Telegram polling, saved topic preferences, and bookmarks.
- **Phase 4** · Durable Yangon-date delivery claims and Telegram receipts, local SQLite delivery state, and safe rate-limit handling.
- **Phase 3** · Career-focused ranking, source and category caps, and vetted publisher and GitHub release sources.
- **Phase 2** · Optional Gemini and Groq Burmese summaries, validated publisher excerpts, and original-headline fallback.
- **Phase 1** · Daily Telegram digest, Hacker News and RSS collection, and the 07:00 Yangon workflow.
