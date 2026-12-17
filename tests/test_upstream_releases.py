import pytest

from scripts.update_upstream_releases import (
    is_stable_tag,
    normalize_previous,
    select_release,
    validate_release,
)


def release(repo, tag, **overrides):
    entry = {
        "draft": False,
        "prerelease": False,
        "tag_name": tag,
        "name": tag,
        "published_at": "2026-12-01T00:00:00Z",
        "html_url": f"https://github.com/{repo}/releases/tag/{tag.replace('@', '%40')}",
    }
    entry.update(overrides)
    return entry


@pytest.mark.parametrize(("repo", "tag", "stable"), [
    ("expo/expo", "patch-project@59.0.1", False),
    ("expo/expo", "jest-expo@59.0.2", False),
    ("expo/expo", "expo@59.0.2", True),
    ("odoo/owl", "v3.0.0-alpha.40", False),
    ("odoo/owl", "v3.0.0-beta.3", False),
    ("odoo/owl", "v3.0.0-rc.1", False),
    ("odoo/owl", "v2.8.2", True),
    ("react/react", "v19.3.1", True),
    ("fastapi/fastapi", "0.168.1", True),
    ("microsoft/vscode", "1.151.0", True),
    ("microsoft/vscode", "1.152.0-insider", False),
])
def test_stable_tag_filtering(repo, tag, stable):
    assert is_stable_tag(repo, tag) is stable


def test_select_release_skips_package_and_alpha_releases():
    expo = [release("expo/expo", "patch-project@59.0.1"),
            release("expo/expo", "expo@59.0.2")]
    assert select_release("expo/expo", expo)["tag"] == "expo@59.0.2"
    owl = [release("odoo/owl", "v3.0.0-alpha.40"),
           release("odoo/owl", "v2.8.2")]
    assert select_release("odoo/owl", owl)["tag"] == "v2.8.2"


@pytest.mark.parametrize("overrides", [
    {"draft": True},
    {"prerelease": True},
    {"published_at": None},
    {"published_at": "not-a-date"},
    {"published_at": "2026-12-01T00:00:00"},
    {"html_url": "https://example.com/react/react/releases/tag/v19.3.1"},
    {"html_url": "https://github.com/react/react/releases/tag/v0.0.0"},
    {"tag_name": None},
])
def test_validate_release_rejects_invalid_fields(overrides):
    assert validate_release("react/react", release("react/react", "v19.3.1", **overrides)) is None


def test_normalize_previous_migrates_rename_and_drops_invalid():
    previous = {
        "facebook/react": {
            "tag": "v19.3.1", "title": "19.3.1",
            "published_at": "2026-10-14T17:06:15Z",
            "url": "https://github.com/react/react/releases/tag/v19.3.1",
        },
        "odoo/owl": {
            "tag": "v3.0.0-alpha.40", "title": "v3.0.0-alpha.40",
            "published_at": "2026-06-26T12:29:27Z",
            "url": "https://github.com/odoo/owl/releases/tag/v3.0.0-alpha.40",
        },
    }
    normalized = normalize_previous(previous)
    assert list(normalized) == ["react/react"]
    assert normalized["react/react"]["tag"] == "v19.3.1"
