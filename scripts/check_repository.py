"""Reject tracked credential files and recognizable provider keys.

This scans the Git index (including binary files, treated as text) for known
credential shapes. It is not a full-history audit and cannot detect every
secret format; enable GitHub secret scanning/push protection in repository
settings for additional coverage.
"""

import re
import subprocess
from pathlib import PurePosixPath

KEY_PATTERN = (
    r"gsk_[A-Za-z0-9]{35,}|AIza[A-Za-z0-9_-]{32,}|AQ\.[A-Za-z0-9_-]{35,}|"
    r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|[0-9]{8,}:[A-Za-z0-9_-]{30,}|"
    r"AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"sk-(proj-)?[A-Za-z0-9_-]{32,}|glpat-[A-Za-z0-9_-]{20,}|"
    r"npm_[A-Za-z0-9]{36}|pypi-[A-Za-z0-9_-]{32,}|"
    r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"
)
SQLITE_FILE = re.compile(r"\.(?:db|sqlite3?)(?:$|[.-])", re.IGNORECASE)


def main() -> int:
    names = subprocess.check_output(["git", "ls-files", "-z"]).decode(errors="replace").split("\0")
    for name in names:
        base = PurePosixPath(name).name
        if (
            base == ".env"
            or (base.startswith(".env.") and base != ".env.example")
            or SQLITE_FILE.search(base)
        ):
            print("Repository check failed: a credentials or SQLite state file is tracked.")
            return 1
    result = subprocess.run(
        ["git", "grep", "--cached", "-a", "-l", "-E", KEY_PATTERN, "--", "."],
        check=False,
        capture_output=True,
    )
    if result.returncode == 0:
        print("Repository check failed: a tracked file matches a provider credential pattern.")
        return 1
    if result.returncode != 1:
        print("Repository check failed: could not scan the Git index.")
        return 1
    print("Tracked file and credential-pattern checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
