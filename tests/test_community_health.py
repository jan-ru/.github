"""The default community health files: each where GitHub looks for it, saying what the spec says it does.

GitHub's own part, using a `.github` repository's files for a repository that has none of its own, is not run here;
these tests read the files as GitHub would serve them.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, f"{path.name} has no front matter"
    return yaml.safe_load(match.group(1))


def table_repos(text: str, heading: str) -> list[str]:
    section = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return re.findall(r"^\| \[([^\]]+)\]\(https://github\.com/jan-ru/", section, re.M)


def test_the_security_policy_sends_reports_to_private_reporting():
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert text.startswith("# Security policy\n")
    assert "**do not open a public issue**" in text
    assert "**Security** tab" in text and "**Report a vulnerability**" in text


def test_the_issue_templates_are_a_bug_report_and_a_feature_request_with_their_labels():
    templates = {p.name: front_matter(p) for p in sorted((ROOT / "ISSUE_TEMPLATE").glob("*.md"))}
    assert {name: (t["name"], t["labels"]) for name, t in templates.items()} == {
        "bug_report.md": ("Bug report", "bug"),
        "feature_request.md": ("Feature request", "enhancement"),
    }
    # no config.yml, so blank issues stay allowed
    assert not list((ROOT / "ISSUE_TEMPLATE").glob("config.y*ml"))


def test_the_pr_template_has_its_sections_and_the_definition_of_done():
    text = (ROOT / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## (.+)$", text, re.M)
    assert headings == ["Related issue", "Summary of changes", "Test plan", "Definition of Done"]
    assert "- [ ] No secrets, client data or personal data are included." in text


def test_the_profile_gives_every_repository_its_dependabot_coverage():
    text = (ROOT / "profile" / "README.md").read_text(encoding="utf-8")
    repos = table_repos(text, "Repositories")
    covered = table_repos(text, "Dependabot coverage")
    assert repos and covered
    assert set(covered) <= set(repos)
    none_yet = re.search(r"^(.+) (?:has|have) no Dependabot configuration yet\.$", text, re.M)
    uncovered = re.split(r", | and ", none_yet.group(1)) if none_yet else []
    assert sorted(covered + uncovered) == sorted(repos)
