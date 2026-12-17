"""Track upstream release changes without generating artificial daily commits.

Only each project's published stable releases are tracked: drafts,
prereleases, alpha/beta/rc tags, and monorepo package releases are rejected
even when GitHub's prerelease flag is false. No AI or Telegram secrets are
needed. A failed source preserves its previous valid saved snapshot.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

# Repository -> pattern for that project's own stable release tags.
REPOSITORIES = {
    "fastapi/fastapi": re.compile(r"\d+\.\d+\.\d+"),
    "react/react": re.compile(r"v\d+\.\d+\.\d+"),
    "odoo/owl": re.compile(r"v\d+\.\d+\.\d+"),
    "expo/expo": re.compile(r"expo@\d+\.\d+\.\d+"),
    "microsoft/vscode": re.compile(r"\d+\.\d+\.\d+"),
}
RENAMED = {"facebook/react": "react/react"}
PRERELEASE_MARKER = re.compile(
    r"(?:^|[-_.])(?:alpha|beta|rc|preview|pre|dev|nightly|canary)(?:[-_.]?\d*)?$",
    re.IGNORECASE,
)
OUTPUT = Path("data/upstream-releases.json")
REPORT = Path("docs/upstream-release-watch.md")


def is_stable_tag(repository: str, tag: object) -> bool:
    pattern = REPOSITORIES.get(repository)
    return (
        pattern is not None
        and isinstance(tag, str)
        and pattern.fullmatch(tag) is not None
        and PRERELEASE_MARKER.search(tag) is None
    )


def validate_release(repository: str, release: object) -> dict | None:
    """Return a normalized snapshot entry, or None if not a valid stable release."""
    if not isinstance(release, dict):
        return None
    if release.get("draft") is not False or release.get("prerelease") is not False:
        return None
    tag = release.get("tag_name")
    if not is_stable_tag(repository, tag):
        return None
    url = release.get("html_url")
    expected_prefix = f"/{repository}/releases/tag/"
    if not isinstance(url, str):
        return None
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != "github.com"
        or not parts.path.casefold().startswith(expected_prefix.casefold())
        or parts.path[len(expected_prefix):] not in {tag, quote(str(tag), safe="")}
    ):
        return None
    published = release.get("published_at")
    if not isinstance(published, str):
        return None
    try:
        parsed = datetime.fromisoformat(published.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    name = release.get("name")
    title = name.strip() if isinstance(name, str) and name.strip() else str(tag)
    return {"tag": tag, "title": title, "published_at": published, "url": url}


def select_release(repository: str, releases: object) -> dict:
    if not isinstance(releases, list):
        raise ValueError(f"Invalid release list for {repository}")
    for release in releases:
        entry = validate_release(repository, release)
        if entry is not None:
            return entry
    raise ValueError(f"No published stable release found for {repository}")


def valid_saved(repository: str, entry: object) -> dict | None:
    """Validate a previously saved snapshot entry (tag/url/date shape)."""
    if not isinstance(entry, dict):
        return None
    return validate_release(repository, {
        "draft": False,
        "prerelease": False,
        "tag_name": entry.get("tag"),
        "name": entry.get("title"),
        "published_at": entry.get("published_at"),
        "html_url": entry.get("url"),
    })


def newest_release(repository: str) -> dict:
    # 100 entries: some projects publish many prereleases/package releases
    # between stable releases (e.g. odoo/owl, expo/expo).
    url = f"https://api.github.com/repos/{repository}/releases?per_page=100"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "techpulse-release-watch",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=25) as response:
        releases = json.load(response)
    return select_release(repository, releases)


def normalize_previous(previous: dict) -> dict:
    normalized = {}
    for repo, entry in previous.items():
        canonical = RENAMED.get(repo, repo)
        if canonical in REPOSITORIES:
            valid = valid_saved(canonical, entry)
            if valid is not None:
                normalized[canonical] = valid
    return normalized


def main() -> int:
    previous = {}
    if OUTPUT.exists():
        previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            previous = {}
    updated = normalize_previous(previous)
    successes = 0
    for repo in REPOSITORIES:
        try:
            updated[repo] = newest_release(repo)
            successes += 1
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as error:
            print(f"Warning: {repo}: {error}; keeping existing valid data if any")
    if successes == 0:
        print("No upstream sources available; refusing to replace the snapshot.")
        return 1

    updated = {key: updated[key] for key in sorted(updated)}
    if updated == previous:
        print("No actual release changes; no files updated.")
        return 0

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Upstream release watch",
        "",
        "Automatically tracks actual published stable releases relevant to TechPulse AI.",
        "Sources are the upstream projects linked below. No daily filler commits are made.",
        "",
        "| Project | Latest stable tag | Published (UTC) | Release |",
        "| --- | --- | --- | --- |",
    ]
    for repo, release in updated.items():
        tag = release["tag"].replace("|", "\\|")
        published = (release.get("published_at") or "Unknown")[:10]
        lines.append(f"| `{repo}` | `{tag}` | {published} | [View release]({release['url']}) |")
    lines.extend(["", "Generated by `scripts/update_upstream_releases.py`.", ""])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Updated upstream release watch from {successes} available sources.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
