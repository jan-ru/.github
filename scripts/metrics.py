"""This repository's own metrics.json, format v1 (jan-ru/control-tower ADR-0003), written by
.github/workflows/metrics.yml. docs/specs/ci.md says what it holds and what it leaves out. What was not measured is
left out, never 0.

Usage: python scripts/metrics.py [--junit FILE] [--gate NAME=OUTCOME ...] [--secrets-found N] > metrics.json
The repository, commit, ref and run come from GitHub Actions' environment. Standard library only, Python 3.14+.
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path


def measured_ref(env: Mapping[str, str]) -> str:
    """GITHUB_REF; on a pull request, whose refs/pull/N/merge the format does not allow, its head branch."""
    if env["GITHUB_REF"].startswith("refs/pull/"):
        return f"refs/heads/{env['GITHUB_HEAD_REF']}"
    return env["GITHUB_REF"]


def count_tests(junit: Path) -> dict[str, int]:
    """The counts in pytest's JUnit report; an error (a fixture or a module that broke) is a failure."""
    suites = list(ET.parse(junit).getroot().iter("testsuite"))
    total, errors, failures, skipped = (
        sum(int(s.get(key, "0")) for s in suites) for key in ("tests", "errors", "failures", "skipped")
    )
    failed = errors + failures
    return {"passed": total - failed - skipped, "failed": failed, "skipped": skipped}


def compose(
    env: Mapping[str, str],
    now: datetime,
    tests: dict[str, int] | None,
    gates: list[tuple[str, str]],
    secrets_found: int | None,
) -> dict:
    """metrics.json; None is not measured."""
    repo = env["GITHUB_REPOSITORY"]
    doc: dict = {
        "schema_version": 1,
        "repo": repo,
        "commit": env["GITHUB_SHA"],
        "ref": measured_ref(env),
        "measured_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {"run_url": f"{env['GITHUB_SERVER_URL']}/{repo}/actions/runs/{env['GITHUB_RUN_ID']}"},
    }
    if tests is not None:
        doc["quality"] = {"tests": tests}
    if secrets_found is not None:
        doc["security"] = {"secrets_found": secrets_found}
    if gates:
        doc["gates"] = [{"name": name, "passed": outcome == "success"} for name, outcome in gates]
    return doc


def gate(text: str) -> tuple[str, str]:
    name, sep, outcome = text.partition("=")
    if not sep or not name:
        raise argparse.ArgumentTypeError(f"not NAME=OUTCOME: {text!r}")
    return name, outcome


def secrets_count(text: str) -> int | None:
    """A count, or None for the empty value a failed scan leaves."""
    if text == "":
        return None
    if not text.isdigit():
        raise argparse.ArgumentTypeError(f"not a count: {text!r}")
    return int(text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Write this repository's metrics.json to standard output.")
    parser.add_argument("--junit", type=Path)
    parser.add_argument("--gate", type=gate, action="append", default=[])
    parser.add_argument("--secrets-found", type=secrets_count)
    args = parser.parse_args()
    tests = count_tests(args.junit) if args.junit and args.junit.is_file() else None
    json.dump(compose(os.environ, datetime.now(UTC), tests, args.gate, args.secrets_found), sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
