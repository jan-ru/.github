# Company-data action Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan
> task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A composite action, `actions/company-data`, that fails a repository's check when a tracked file holds company data.

**Architecture:** One standard-library Python script reads git's index and the repository's `.company-data.toml`, applies
four rules and prints GitHub annotations. A thin `action.yml` runs it with its own Python. Tests run the script as a
subprocess on small git repositories.

**Tech Stack:** Python 3.14 standard library, bash, GitHub composite actions, pytest 9.2.0, PyYAML 6.0.5.

**Spec:** the approved design, in the issue jan-ru/a-bos-effect#54 (`gh issue view 54 -R jan-ru/a-bos-effect`), and issue #29.

## Global Constraints

- This repository is **public**. Never name a real company, and never say which repository or file holds real company data,
  in code, tests, documents or commit messages. Test data is made up; a valid IBAN is built at run time.
- The output holds the file, the line and the rule, never what was found. This holds for stdout and stderr.
- A missing or invalid list fails the check.
- Standard library only, Python 3.14 or newer. Lines are at most 120 characters.
- Every tracked file belongs to a feature in `features.toml`; every behaviour statement in a spec cites its tests.
- Never commit over a failing check. Commit messages end with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.
- Do not push, and do not open a pull request.

The two checks, run from the root of the worktree (in the steps: "both checks"):

```sh
uv run -q --no-project --python 3.14 --with pytest==9.2.0 --with PyYAML==6.0.5 python -m pytest -q tests
python3.14 /Users/jrm/Projects/control-tower/scripts/features.py --root .
```

`tests/test_ci.py` needs control-tower: run pytest with `CONTROL_TOWER=/Users/jrm/Projects/control-tower` set.

---

### Task 1: The script: the list, data files, audit files and IBANs

**Files:**
- Create: `actions/company-data/company_data.py`, `tests/test_company_data.py`, `docs/specs/company-data.md`,
  `docs/adr/0003-a-shared-check-refuses-company-data.md`
- Modify: `features.toml`, `docs/adr/README.md`

**Interfaces:**
- Produces, in the script: `Allowed(companies: set[str], approved: dict[str, str], exceptions: dict[str, tuple[str, str]])`;
  `lines(text: str) -> Iterator[tuple[int, str]]`; `findings(path, content, allowed) -> list[tuple[int | None, str]]`, in
  which `numbered` is the list of `lines(text)`.
- Produces, in the tests: the fixture `run(files, listed=EMPTY)`, `refused(result, *messages, never=())`,
  `approved(path, content)`, `exception(path, content)`, `git(cwd, *args)`, and the constants `SCRIPT`, `LIST`, `EMPTY`.

- [ ] **Step 1: Write the failing tests** in `tests/test_company_data.py`:

````python
"""actions/company-data: the script, run as a caller runs it, on small git repositories with made-up data.

Every company, hash and IBAN here is invented. An IBAN is built at run time, from a bank code that does not exist, so
that no valid one stands in this file. Each refusal is also checked for what it may not do: repeat what it found.
"""

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "actions" / "company-data" / "company_data.py"
LIST = ".company-data.toml"
EMPTY = "made_up_companies = []\n"
AUDIT = '<?xml version="1.0"?>\n<!-- one -->\n<!-- two -->\n<auditfile xmlns="x"><name>Planted BV</name></auditfile>\n'


def iban(account: str = "0123456789") -> str:
    """A Dutch IBAN with a right check number, of the made-up bank TEST."""
    digits = "".join(str(int(c, 36)) for c in f"TEST{account}NL00")
    return f"NL{98 - int(digits) % 97:02d}TEST{account}"


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def sha256(content: str | bytes) -> str:
    return hashlib.sha256(content.encode() if isinstance(content, str) else content).hexdigest()


def approved(path: str, content: str | bytes) -> str:
    return f'[[approved]]\npath = "{path}"\nsha256 = "{sha256(content)}"\nreason = "invented"\n'


def exception(path: str, content: str | bytes) -> str:
    return f'[[exception]]\npath = "{path}"\nsha256 = "{sha256(content)}"\nissue = "jan-ru/example#1"\n'


@pytest.fixture
def run(tmp_path: Path):
    """Put the files in a new repository's index and run the check on it."""

    def _run(files: dict[str, str | bytes], listed: str | None = EMPTY) -> subprocess.CompletedProcess[str]:
        repo = tmp_path / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        if listed is not None:
            files = {LIST: listed, **files}
        for name, content in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_bytes(content.encode() if isinstance(content, str) else content)
        git(repo, "add", "-A")
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(repo)], capture_output=True, text=True)

    return _run


def refused(result: subprocess.CompletedProcess[str], *messages: str, never: tuple[str, ...] = ()) -> None:
    """It failed with exactly these messages, and neither stream repeats what was planted."""
    assert result.returncode == 1
    errors = [line.split("::", 2)[2] for line in result.stdout.splitlines() if line.startswith("::error")]
    assert errors == list(messages)
    assert result.stderr == ""
    for planted in never:
        assert planted not in result.stdout


def test_a_repository_without_company_data_passes(run):
    result = run({"README.md": "hello\n", "src/a.py": "x = 1\n"})
    assert (result.returncode, result.stdout, result.stderr) == (0, "No company data found in 3 tracked files\n", "")


@pytest.mark.parametrize("name", ["a.csv", "b/Book.XLSX", "c.pdf", "d.duckdb", "e.tar.gz", "f.beancount", "g.docx"])
def test_a_data_file_that_is_not_on_the_list_is_refused(run, name):
    refused(run({name: "Planted BV\n"}), f"{name}: a data file, not on the list", never=("Planted",))


def test_a_data_file_passes_with_exactly_the_content_on_the_list(run):
    assert run({"a.csv": "x\n"}, EMPTY + approved("a.csv", "x\n")).returncode == 0


def test_a_listed_file_with_other_content_is_refused(run):
    result = run({"a.csv": "Planted BV\n"}, EMPTY + approved("a.csv", "x\n"))
    refused(result, "a.csv: a data file, not the content that is on the list", never=("Planted",))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_an_audit_file_is_refused_under_any_name(run, encoding):
    result = run({"notes.txt": AUDIT.encode(encoding)})
    refused(result, "notes.txt: an audit file (XAF), not on the list", never=("Planted",))


def test_an_audit_file_passes_when_it_is_on_the_list(run):
    assert run({"notes.txt": AUDIT}, EMPTY + approved("notes.txt", AUDIT)).returncode == 0


def test_source_that_mentions_the_audit_file_tag_passes(run):
    assert run({"a.py": 'TAG = "<auditfile>"\n', "b.html": "<!-- <auditfile> --><p>x</p>\n"}).returncode == 0


def test_a_valid_iban_is_refused_with_its_line(run):
    planted = iban()
    spaced = " ".join(planted[i : i + 4] for i in range(0, 18, 4))
    result = run({"a.md": f"one\n{planted}\nthree\n{spaced}\n"})
    rule = "a valid IBAN, not on the list"
    refused(result, f"a.md:2: {rule}", f"a.md:4: {rule}", never=(planted, spaced))


def test_a_valid_iban_after_an_escaped_line_break_is_refused(run):
    planted = iban()
    refused(run({"a.ts": f'x = "one\\n{planted}"\n'}), "a.ts:1: a valid IBAN, not on the list", never=(planted,))


def test_an_iban_with_a_wrong_check_number_passes(run):
    assert run({"a.md": "NL00TEST0123456789\n"}).returncode == 0


def test_a_valid_iban_passes_when_the_file_is_on_the_list(run):
    text = f"{iban()}\n"
    assert run({"a.md": text}, EMPTY + approved("a.md", text)).returncode == 0


def test_an_exception_passes_with_a_warning_that_names_its_issue(run):
    result = run({"a.csv": "Planted BV\n"}, EMPTY + exception("a.csv", "Planted BV\n"))
    assert result.returncode == 0
    assert "::warning file=a.csv::a.csv: a temporary exception, until jan-ru/example#1\n" in result.stdout
    assert "Planted" not in result.stdout


def test_an_exception_does_not_hold_for_other_content(run):
    result = run({"a.csv": "Planted BV\n"}, EMPTY + exception("a.csv", "x\n"))
    refused(result, "a.csv: a data file, not the content that is on the list", never=("Planted",))


def test_a_missing_list_is_refused(run):
    refused(run({"a.md": "x\n"}, listed=None), f"{LIST} is missing: git does not track it")


ENTRY = approved("a.csv", "x\n")


@pytest.mark.parametrize(
    ("listed", "message"),
    [
        ("Planted = [", " is not valid TOML"),
        ("", " needs made_up_companies, a list of names (it may be empty)"),
        ('made_up_companies = "Planted"', " needs made_up_companies, a list of names (it may be empty)"),
        ('made_up_companies = ["Planted", " "]', " needs made_up_companies, a list of names (it may be empty)"),
        (EMPTY + "Planted = 1", " has an unknown key"),
        (EMPTY + "approved = 1", ": approved is not a list of [[approved]] tables"),
        (EMPTY + ENTRY + 'Planted = "x"', ": [[approved]] number 1 needs exactly path, sha256 and reason"),
        (EMPTY + '[[approved]]\npath = "Planted"', ": [[approved]] number 1 needs exactly path, sha256 and reason"),
        (EMPTY + ENTRY.replace("invented", " "), ": [[approved]] number 1 has an empty path or reason"),
        (
            EMPTY + ENTRY.replace(sha256("x\n"), "Planted"),
            ": [[approved]] number 1 has no valid sha256 (64 lowercase hex digits)",
        ),
        (EMPTY + ENTRY + ENTRY, ": [[approved]] number 2 names a path that is already listed"),
        (
            EMPTY + ENTRY + exception("a.csv", "x\n"),
            ": [[exception]] number 1 names a path that is already listed",
        ),
        (
            EMPTY + exception("a.csv", "x\n").replace("jan-ru/example#1", "Planted"),
            ": [[exception]] number 1 has no valid issue (owner/repository#number)",
        ),
    ],
)
def test_an_invalid_list_is_refused_without_repeating_it(run, listed, message):
    refused(run({}, listed), LIST + message, never=("Planted",))


def test_what_git_has_staged_is_read_and_not_the_working_tree(tmp_path, run):
    assert run({"a.md": "x\n"}).returncode == 0
    (tmp_path / "repo" / "a.md").write_text(iban())
    again = subprocess.run([sys.executable, "-I", str(SCRIPT), str(tmp_path / "repo")], capture_output=True, text=True)
    assert again.returncode == 0


def test_a_folder_that_is_not_a_repository_is_refused(tmp_path):
    result = subprocess.run([sys.executable, "-I", str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    refused(result, "git could not list the tracked files")


def test_a_repository_with_nothing_tracked_is_refused(run):
    refused(run({}, listed=None), "git lists no tracked files")


def test_an_unexpected_error_is_refused_without_its_text(tmp_path):
    """Without git on PATH the script stops on an error that it does not expect."""
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(tmp_path)], capture_output=True, text=True, env={"PATH": str(tmp_path)}
    )
    refused(result, "the check stopped on an unexpected FileNotFoundError")


def test_a_path_cannot_write_a_workflow_command_of_its_own(run):
    result = run({"a\n::warning::x,y:z%.csv": "x\n"})
    assert result.returncode == 1
    assert result.stdout.splitlines()[0] == (
        "::error file=a%0A%3A%3Awarning%3A%3Ax%2Cy%3Az%25.csv::"
        "a%0A::warning::x,y:z%25.csv: a data file, not on the list"
    )
    assert not any(line.startswith("::warning") for line in result.stdout.splitlines())
````

- [ ] **Step 2: Run them.** `uv run … python -m pytest -q tests/test_company_data.py`. Expected: every test fails, because the
  script does not exist.

- [ ] **Step 3: Write `actions/company-data/company_data.py`:**

````python
"""Refuse company data in a repository's tracked files (ADR-0003). docs/specs/company-data.md says what it does.

Usage: python company_data.py [ROOT]
It reads what git has staged or committed, not the working tree, and the repository's list, `.company-data.toml`.
It prints the file, the line and the rule, never what it found: the output is a log.
Standard library only, Python 3.14+.
"""

import hashlib
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass, field

LIST = ".company-data.toml"

DATA_FILE = re.compile(
    r"\.(xaf|xlsx?|xlsm|xlsb|ods|csv|tsv|pdf|docx?|duckdb|sqlite3?|db|parquet|mdb|accdb|zip|gz|tgz|tar|7z|mt940|sta"
    r"|xbrl|beancount)$",
    re.IGNORECASE,
)
AUDIT_ROOT = re.compile(r"<(\w+:)?auditfile[\s/>]", re.IGNORECASE)
IBAN = re.compile(r"\bNL[0-9]{2} ?[A-Z]{4}(?: ?[0-9]){10}\b")

SHA256 = re.compile(r"[0-9a-f]{64}")
ISSUE = re.compile(r"[\w.-]+/[\w.-]+#[0-9]+")


class Refused(Exception):
    """The check cannot run. Its text is printed, so it never holds anything read from a file."""


@dataclass
class Allowed:
    companies: set[str] = field(default_factory=set)
    approved: dict[str, str] = field(default_factory=dict)  # path -> SHA-256
    exceptions: dict[str, tuple[str, str]] = field(default_factory=dict)  # path -> SHA-256, issue


def filled(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_list(content: bytes) -> Allowed:
    """The repository's list; anything unexpected in it refuses the run."""
    try:
        doc = tomllib.loads(content.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise Refused(f"{LIST} is not valid TOML") from None
    if set(doc) - {"made_up_companies", "approved", "exception"}:
        raise Refused(f"{LIST} has an unknown key")
    companies = doc.get("made_up_companies")
    if not isinstance(companies, list) or not all(filled(c) for c in companies):
        raise Refused(f"{LIST} needs made_up_companies, a list of names (it may be empty)")
    allowed = Allowed(companies=set(companies))
    for kind, last in (("approved", "reason"), ("exception", "issue")):
        entries = doc.get(kind, [])
        if not isinstance(entries, list):
            raise Refused(f"{LIST}: {kind} is not a list of [[{kind}]] tables")
        for n, entry in enumerate(entries, 1):
            where = f"{LIST}: [[{kind}]] number {n}"
            if not isinstance(entry, dict) or set(entry) != {"path", "sha256", last}:
                raise Refused(f"{where} needs exactly path, sha256 and {last}")
            path, sha256, why = entry["path"], entry["sha256"], entry[last]
            if not filled(path) or not filled(why):
                raise Refused(f"{where} has an empty path or {last}")
            if not isinstance(sha256, str) or not SHA256.fullmatch(sha256):
                raise Refused(f"{where} has no valid sha256 (64 lowercase hex digits)")
            if path in allowed.approved or path in allowed.exceptions:
                raise Refused(f"{where} names a path that is already listed")
            if kind == "approved":
                allowed.approved[path] = sha256
            elif ISSUE.fullmatch(why):
                allowed.exceptions[path] = (sha256, why)
            else:
                raise Refused(f"{where} has no valid issue (owner/repository#number)")
    return allowed


def tracked(root: str) -> Iterator[tuple[str, bytes]]:
    """Every file in git's index with its content; a submodule has none."""
    listed = subprocess.run(["git", "-C", root, "ls-files", "-s", "-z"], capture_output=True)
    if listed.returncode != 0:
        raise Refused("git could not list the tracked files")
    entries = [e.split(b"\t", 1) for e in listed.stdout.split(b"\0") if e]
    if not entries:
        raise Refused("git lists no tracked files")
    with subprocess.Popen(
        ["git", "-C", root, "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as git:
        for meta, path in entries:
            mode, oid, _stage = meta.split()
            if mode == b"160000":
                continue
            git.stdin.write(oid + b"\n")
            git.stdin.flush()
            header = git.stdout.readline().split()
            if len(header) != 3:
                raise Refused("git could not read a tracked file")
            content = git.stdout.read(int(header[2]))
            git.stdout.read(1)
            yield os.fsdecode(path), content


def decode(content: bytes) -> str:
    utf16 = content.startswith((b"\xff\xfe", b"\xfe\xff"))
    return content.decode("utf-16" if utf16 else "utf-8-sig", "replace")


def lines(text: str) -> Iterator[tuple[int, str]]:
    """Each line with its number. An escaped line break inside a string splits the line, which keeps its number."""
    for number, line in enumerate(text.split("\n"), 1):
        for part in re.split(r"\\+[nr]", line):
            yield number, re.sub(r"\\+([\"'])", r"\1", part)


def is_audit_file(text: str) -> bool:
    """Is the root element an audit file's? Source that only mentions the tag is not one."""
    rest = text.lstrip()
    while True:
        end = next((e for s, e in (("<?", "?>"), ("<!--", "-->"), ("<!", ">")) if rest.startswith(s)), None)
        if end is None:
            return AUDIT_ROOT.match(rest) is not None
        rest = rest.partition(end)[2].lstrip()


def is_valid_iban(iban: str) -> bool:
    return int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1


def findings(path: str, content: bytes, allowed: Allowed) -> list[tuple[int | None, str]]:
    """What is refused in one file: the line, when there is one, and the rule."""
    sha256 = hashlib.sha256(content).hexdigest()
    if path in allowed.exceptions and allowed.exceptions[path][0] == sha256:
        return []
    text = decode(content)
    numbered = list(lines(text))
    found: list[tuple[int | None, str]] = []
    if allowed.approved.get(path) != sha256:
        listed = path in allowed.approved or path in allowed.exceptions
        unless = "not the content that is on the list" if listed else "not on the list"
        if DATA_FILE.search(path):
            found.append((None, f"a data file, {unless}"))
        if is_audit_file(text):
            found.append((None, f"an audit file (XAF), {unless}"))
        ibans = {n for n, line in numbered for i in IBAN.findall(line) if is_valid_iban(i.replace(" ", ""))}
        found += [(n, f"a valid IBAN, {unless}") for n in sorted(ibans)]
    return found


def annotate(level: str, message: str, path: str | None = None, line: int | None = None) -> None:
    """One GitHub workflow command; the log shows only its message, so that names the file and the line too."""

    def escape(text: str) -> str:
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    where = ""
    if path is not None:
        where = " file=" + escape(path).replace(":", "%3A").replace(",", "%2C") + (f",line={line}" if line else "")
        message = f"{path}{f':{line}' if line else ''}: {message}"
    print(f"::{level}{where}::{escape(message)}")


def check(root: str) -> int:
    files = list(tracked(root))
    content = dict(files).get(LIST)
    if content is None:
        raise Refused(f"{LIST} is missing: git does not track it")
    allowed = read_list(content)
    for path, (_, issue) in allowed.exceptions.items():
        annotate("warning", f"a temporary exception, until {issue}", path)
    found = [(path, line, rule) for path, data in files for line, rule in findings(path, data, allowed)]
    for path, line, rule in found:
        annotate("error", rule, path, line)
    if found:
        print("Company data does not belong in a repository: keep it in the data folder.")
        print("If it was already pushed, that is an incident: tell the owner, and do not repeat the content.")
        return 1
    print(f"No company data found in {len(files)} tracked files")
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        return check(argv[1] if len(argv) > 1 else ".")
    except Refused as refused:
        annotate("error", str(refused))
    except Exception as error:  # a traceback could repeat what a file holds
        annotate("error", f"the check stopped on an unexpected {type(error).__name__}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
````

- [ ] **Step 4: Run them again.** Expected: all pass.

- [ ] **Step 5: Write `docs/specs/company-data.md`:**

````markdown
# The company-data action: a check that refuses company data in a repository

- **Date:** 2027-01-02
- **Status:** implemented and tested here; no repository calls it yet
- **Decision record:** [ADR-0003](../adr/0003-a-shared-check-refuses-company-data.md)
- **Code:** [`actions/company-data/company_data.py`](../../actions/company-data/company_data.py); tests in
  [`tests/test_company_data.py`](../../tests/test_company_data.py)
- **Related:** [security actions](security-actions.md), which finds secrets

## Goal

Company data stays in the data folder, never in a repository. gitleaks finds secrets only; this check finds the exports,
audit files, registers and bank accounts that it passes.

## The list, `.company-data.toml`

Each repository keeps one at its root. It never holds the name of a real company.

```toml
made_up_companies = ["EXAMPLE"] # required; may be empty

[[approved]] # a file that was looked at and may stay
path = "docs/prices.csv"
sha256 = "<the SHA-256 of its content>"
reason = "invented prices"

[[exception]] # a file that has to go, and the issue that ends it
path = "fixtures/old.csv"
sha256 = "<the SHA-256 of its content>"
issue = "owner/repository#1"
```

The SHA-256 is that of the content git holds: `git show :<path> | shasum -a 256`.

## Behaviour

- A repository without company data passes. The check counts the files it read.
  `tests/test_company_data.py::test_a_repository_without_company_data_passes`
- A data file (an export, workbook, document, database or archive, told by its extension) passes only with exactly the
  content on the list.
  `tests/test_company_data.py::test_a_data_file_that_is_not_on_the_list_is_refused`,
  `tests/test_company_data.py::test_a_data_file_passes_with_exactly_the_content_on_the_list`,
  `tests/test_company_data.py::test_a_listed_file_with_other_content_is_refused`
- An audit file (XAF), told by its root element under any name, passes only when it is on the list. Source that mentions
  the tag is not one.
  `tests/test_company_data.py::test_an_audit_file_is_refused_under_any_name`,
  `tests/test_company_data.py::test_an_audit_file_passes_when_it_is_on_the_list`,
  `tests/test_company_data.py::test_source_that_mentions_the_audit_file_tag_passes`
- A Dutch IBAN with a right check number passes only when its file is on the list, also after an escaped line break.
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_valid_iban_after_an_escaped_line_break_is_refused`,
  `tests/test_company_data.py::test_an_iban_with_a_wrong_check_number_passes`,
  `tests/test_company_data.py::test_a_valid_iban_passes_when_the_file_is_on_the_list`
- A temporary exception covers every rule for exactly one content, and every run shows it as a warning with its issue.
  `tests/test_company_data.py::test_an_exception_passes_with_a_warning_that_names_its_issue`,
  `tests/test_company_data.py::test_an_exception_does_not_hold_for_other_content`
- A missing or invalid list fails the check.
  `tests/test_company_data.py::test_a_missing_list_is_refused`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`
- It reads what git's index holds, not the working tree.
  `tests/test_company_data.py::test_what_git_has_staged_is_read_and_not_the_working_tree`
- It fails when git cannot list the files, or lists none.
  `tests/test_company_data.py::test_a_folder_that_is_not_a_repository_is_refused`,
  `tests/test_company_data.py::test_a_repository_with_nothing_tracked_is_refused`
- The output names the file, the line and the rule, never what was found: also not for an invalid list or an unexpected
  error, and a path cannot write a workflow command of its own.
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`,
  `tests/test_company_data.py::test_an_unexpected_error_is_refused_without_its_text`,
  `tests/test_company_data.py::test_a_path_cannot_write_a_workflow_command_of_its_own`

## Not covered

- A company's name in ordinary text, in a comment of a register, or in code that is not a register.
- Images, and what is inside an approved data file or an archive.
- A Dutch IBAN in lower case, and IBANs of other countries.
- Anything before the push: the check runs on the pull request.
````

- [ ] **Step 6: Write `docs/adr/0003-a-shared-check-refuses-company-data.md`:**

````markdown
---
status: Proposed
date: 2027-01-02
decision-makers: Jan-Ru Muller (sole maintainer)
---
# ADR-0003: One shared check refuses company data in a repository

- **Proposed:** 2027-01-02.
- **Applies to:** every repository of `jan-ru` that works with company data.
- **Component:** `actions/company-data` in this repository, and each caller's `.company-data.toml`.

## Context

jan-ru/control-tower's ADR-0029 decides that company data lives in a data store per company, never in a repository.
Nothing enforces it in most repositories. gitleaks finds secrets, and an export, an audit file or a company's register is
not a secret to it. One repository has a check of its own, which does not recognise a register.

## Decision

1. **One composite action, here:** `actions/company-data`, a Python script without dependencies. Callers pin a full commit
   SHA (ADR-0002 part 2) and run it as a step inside a check they already require, so no ruleset changes.
2. **It recognises company data by its form, not by names:** a data file's extension, an audit file's root element, a
   register's structure, an IBAN's check number.
3. **What may stay is on the repository's own list,** `.company-data.toml`: the made-up companies, and each approved file
   by its path, the SHA-256 of its content and a reason. A changed file is looked at again. There are no patterns.
4. **A file that has to go but cannot yet is a temporary exception** that names the issue which ends it. It gives a warning
   on every run, so that it is not forgotten.
5. **Approving a file never approves a register in it.** Only made-up companies, or a temporary exception, let one pass.
6. **The output names the file, the line and the rule, never what was found.** A log can be public.
7. **When in doubt it fails:** a missing or invalid list, or files that cannot be read.

## Considered and not chosen

- **A secret list of real company names.** It finds only the companies on it, and a pull request from a fork or from
  Dependabot cannot read the secret.
- **A copy of the check in each repository.** ADR-0002 gives the reasons against copies.
- **gitleaks rules.** They match text, and cannot tell a register for a made-up company from a real one.

## Consequences

- A new data file needs an entry on the list in the same pull request, with a reason that a reviewer reads.
- Generated data files are listed one by one, and regenerating one means updating its SHA-256.
- A company's name in ordinary text is not found. Review stays needed.
- The check runs after the push. What it finds on a pull request has already left the machine, and is an incident.
````

  and add its row to the table in `docs/adr/README.md`:

```markdown
| ADR-0003 | One shared check refuses company data in a repository | Proposed | [0003-a-shared-check-refuses-company-data.md](0003-a-shared-check-refuses-company-data.md) |
```

- [ ] **Step 7: Add the feature** to `features.toml`, after `security-actions`:

```toml
[[feature]]
id = "company-data"
name = "The shared check that refuses company data (ADR-0003)"
spec = "docs/specs/company-data.md"
code = [
  "actions/company-data/**",
  "tests/test_company_data.py",
]
```

- [ ] **Step 8: Run both checks.** `git add -A` first: the feature check reads git's index. Expected: both pass.

- [ ] **Step 9: Commit:** `feat: a check that refuses data files, audit files and IBANs (#29)`

---

### Task 2: The register rule

**Files:**
- Modify: `actions/company-data/company_data.py`, `tests/test_company_data.py`, `docs/specs/company-data.md`

**Interfaces:**
- Consumes: everything Task 1 produces.
- Produces: `register_lines(numbered: list[tuple[int, str]], companies: set[str]) -> list[int]`.

- [ ] **Step 1: Add the failing tests** at the end of `tests/test_company_data.py`:

````python
REGISTER = '[[policy]]\nid = "p"\nentity = "{0}"\n\n[[risk]]\nid = "r"\nentity = "{0}"\n'
RULE = "a company register that names a company not in made_up_companies"
MADE_UP = 'made_up_companies = ["EXAMPLE"]\n'


@pytest.mark.parametrize("name", ["register.toml", "notes.txt"])
def test_a_register_for_an_unlisted_company_is_refused_under_any_name(run, name):
    result = run({name: REGISTER.format("PLANTED")}, MADE_UP)
    refused(result, f"{name}:3: {RULE}", f"{name}:7: {RULE}", never=("PLANTED",))


def test_a_register_for_made_up_companies_passes(run):
    assert run({"register.toml": REGISTER.format("EXAMPLE")}, MADE_UP).returncode == 0


@pytest.mark.parametrize("entity", ["EXAMPLE PLANTED", "example", ""])
def test_a_company_passes_only_under_exactly_its_listed_name(run, entity):
    refused(run({"r.toml": REGISTER.format(entity)}, MADE_UP), f"r.toml:3: {RULE}", f"r.toml:7: {RULE}")


@pytest.mark.parametrize("escapes", [1, 3])
def test_a_register_inside_a_string_in_code_is_refused(run, escapes):
    escape = "\\" * escapes
    escaped = REGISTER.format("PLANTED").replace('"', escape + '"').replace("\n", escape + "n")
    result = run({"a.ts": f'// made by a script\nexport const R = "{escaped}"\n'}, MADE_UP)
    refused(result, f"a.ts:2: {RULE}", never=("PLANTED",))


def test_the_companies_of_a_register_s_scales_count_too(run):
    text = REGISTER.format("EXAMPLE") + '\n[scale.PLANTED]\n1 = "low"\n\n[scale."EXAMPLE"]\n1 = "low"\n'
    refused(run({"r.toml": text}, MADE_UP), f"r.toml:9: {RULE}", never=("PLANTED",))


def test_one_kind_of_table_or_no_entity_is_not_a_register(run):
    files = {
        "one.toml": '[[risk]]\nentity = "ACME"\n\n[[risk]]\nentity = "ACME"\n',
        "doc.md": "A register has `[[risk]]` and `[[control]]` tables, each with an `entity`.\n",
        "code.py": "for r in doc['risk']:  # [[risk]], [[control]]\n    f(entity=r.entity)\n",
    }
    assert run(files, MADE_UP).returncode == 0


def test_an_approved_file_may_still_not_hold_a_register(run):
    text = REGISTER.format("PLANTED")
    result = run({"r.csv": text}, MADE_UP + approved("r.csv", text))
    refused(result, f"r.csv:3: {RULE}", f"r.csv:7: {RULE}", never=("PLANTED",))


def test_an_exception_covers_a_register(run):
    text = REGISTER.format("PLANTED")
    result = run({"r.toml": text}, MADE_UP + exception("r.toml", text))
    assert result.returncode == 0
    assert "r.toml: a temporary exception, until jan-ru/example#1" in result.stdout
    assert "PLANTED" not in result.stdout
````

- [ ] **Step 2: Run them.** Expected: the tests that expect a refusal fail; the others pass.

- [ ] **Step 3: Add the rule.** The constants, after `IBAN`:

```python
TABLE = re.compile(
    r"\[\[\s*(policy|objective|risk|appetite|control|assessment|acceptance|indicator|procedure)\s*\]\]"
)
ENTITY = re.compile(r"""\bentity["']?\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SCALE = re.compile(r"""^\s*\[\s*scale\s*\.\s*["']?([^"'\]]*?)["']?\s*\]""")
```

  the function, before `findings`:

```python
def register_lines(numbered: list[tuple[int, str]], companies: set[str]) -> list[int]:
    """The lines of a company register that name a company that is not on the list; none when it is not a register."""
    kinds = {kind for _, line in numbered for kind in TABLE.findall(line)}
    named = [(n, a or b) for n, line in numbered for a, b in ENTITY.findall(line)]
    if len(kinds) < 2 or not named:
        return []
    named += [(n, m[1]) for n, line in numbered if (m := SCALE.match(line))]
    return sorted({n for n, name in named if name not in companies})
```

  and in `findings`, before `return found` at its end, outside the `if`, so that an approved file is checked too:

```python
    found += [
        (n, "a company register that names a company not in made_up_companies")
        for n in register_lines(numbered, allowed.companies)
    ]
```

- [ ] **Step 4: Run them again.** Expected: all pass.

- [ ] **Step 5: Add to the spec,** in `docs/specs/company-data.md`, after the statement about IBANs:

````markdown
- A company register passes only when every company in it is in `made_up_companies`, by exactly that name. It is told by
  its structure, under any name: at least two kinds of its tables (policy, objective, risk, appetite, control, assessment,
  acceptance, indicator, procedure) and an `entity` with a quoted value.
  `tests/test_company_data.py::test_a_register_for_an_unlisted_company_is_refused_under_any_name`,
  `tests/test_company_data.py::test_a_register_for_made_up_companies_passes`,
  `tests/test_company_data.py::test_a_company_passes_only_under_exactly_its_listed_name`,
  `tests/test_company_data.py::test_one_kind_of_table_or_no_entity_is_not_a_register`
- A register held as an escaped string in code is one too. Its findings name the line of the string.
  `tests/test_company_data.py::test_a_register_inside_a_string_in_code_is_refused`
- The companies that name a register's `[scale.<company>]` tables count too.
  `tests/test_company_data.py::test_the_companies_of_a_register_s_scales_count_too`
- Approving a file does not approve a register in it; a temporary exception covers one.
  `tests/test_company_data.py::test_an_approved_file_may_still_not_hold_a_register`,
  `tests/test_company_data.py::test_an_exception_covers_a_register`
````

- [ ] **Step 6: Run both checks.** Expected: both pass.

- [ ] **Step 7: Commit:** `feat: the company-data check refuses a register for an unlisted company (#29)`

---

### Task 3: The action, its updates and the README

**Files:**
- Create: `actions/company-data/action.yml`
- Modify: `tests/test_company_data.py`, `tests/test_ci.py`, `.github/dependabot.yml`, `docs/specs/company-data.md`,
  `docs/specs/ci.md`, `README.md`

**Interfaces:**
- Consumes: the script's command line, `company_data.py [ROOT]`; the test helpers of Task 1.
- Produces: the action's only input, `path` (default `.`). Callers use `jan-ru/.github/actions/company-data@<commit>`.

- [ ] **Step 1: Write the failing test** at the end of `tests/test_company_data.py`. Add `import os` and, after `import pytest`,
  `import yaml` to its imports:

````python
ACTION = SCRIPT.parent / "action.yml"


def test_the_action_runs_the_script_on_the_path_input_with_its_own_python(tmp_path):
    """The step as written in action.yml, in a repository that holds a module named like one the script imports."""
    repo = tmp_path / "checked"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / LIST).write_text(EMPTY)
    (repo / "tomllib.py").write_text("raise SystemExit('the repository was imported')\n")
    (repo / "a.csv").write_text("x\n")
    git(repo, "add", "-A")
    action = yaml.safe_load(ACTION.read_text())
    python, step = action["runs"]["steps"]
    assert python["with"] == {"python-version": "3.14", "update-environment": False}
    assert step["env"] == {"PYTHON": "${{ steps.python.outputs.python-path }}", "ROOT": "${{ inputs.path }}"}
    assert action["inputs"]["path"]["default"] == "."
    env = {**os.environ, "PYTHON": sys.executable, "ROOT": "checked", "GITHUB_ACTION_PATH": str(ACTION.parent)}
    result = subprocess.run(["bash", "-c", step["run"]], cwd=tmp_path, env=env, capture_output=True, text=True)
    refused(result, "a.csv: a data file, not on the list")
````

  In `tests/test_ci.py`, in `test_dependabot_updates_the_actions_and_the_test_requirements_weekly`, add to the set:

```python
        ("github-actions", "/actions/company-data", "weekly"),
```

- [ ] **Step 2: Run both.** Expected: both fail.

- [ ] **Step 3: Write `actions/company-data/action.yml`:**

```yaml
# Refuses company data in the checked-out repository (ADR-0003; docs/specs/company-data.md):
#
#     - uses: actions/checkout@<sha> # the repository to check, as the job already does
#     - uses: jan-ru/.github/actions/company-data@<sha> # <tag>
#
# The repository lists what may stay in .company-data.toml. Pin by commit; Dependabot moves the pin.
name: Company data
description: Refuses company data (exports, audit files, registers, bank accounts) in a repository's tracked files (ADR-0003).
inputs:
  path:
    description: The repository to check, relative to the workspace.
    default: "."
runs:
  using: composite
  steps:
    - name: Python
      id: python
      uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
      with:
        python-version: "3.14"
        # the steps after this one keep the Python that the caller's job set up
        update-environment: false
    - name: Check
      id: check
      shell: bash
      env:
        PYTHON: ${{ steps.python.outputs.python-path }}
        ROOT: ${{ inputs.path }}
      # -I: nothing in the checked repository is imported
      run: '"$PYTHON" -I "$GITHUB_ACTION_PATH/company_data.py" "$ROOT"'
```

  and add to `.github/dependabot.yml`, after the first `github-actions` entry:

```yaml
  # `/` covers the workflows only, not the action that an action of ours uses
  - package-ecosystem: github-actions
    directory: /actions/company-data
    schedule:
      interval: weekly
```

- [ ] **Step 4: Run them again.** Expected: both pass.

- [ ] **Step 5: Update the documents.**
  - `docs/specs/company-data.md`: add `[`action.yml`](../../actions/company-data/action.yml)` to **Code**, and as the last
    statement of `## Behaviour`:

````markdown
- The action runs the script on its `path` input (default: the workspace) with a Python 3.14 of its own. The caller's
  later steps keep theirs, and nothing in the checked repository is imported.
  `tests/test_company_data.py::test_the_action_runs_the_script_on_the_path_input_with_its_own_python`
````

  - `docs/specs/ci.md`: wherever it says what Dependabot updates, add the action used by `actions/company-data`.
  - `README.md`, a row in **Contents** after `actions/scorecard/`:

```markdown
| [`actions/company-data/`](actions/company-data/action.yml) | Refuses company data in a repository's tracked files: exports, audit files, registers and bank accounts that are not on its `.company-data.toml` ([ADR-0003](docs/adr/0003-a-shared-check-refuses-company-data.md), [spec](docs/specs/company-data.md)). |
```

    In the `tests/` row, name the company-data check after "the gitleaks action". Under **Using it**, add to the code block
    `uses: jan-ru/.github/actions/company-data@<commit> # <tag>`. Leave **Who uses it** as it is: nothing calls it yet.

- [ ] **Step 6: Run both checks,** and `git diff --check`. Expected: all pass.

- [ ] **Step 7: Commit:** `feat: the company-data check as a shared action (#29)`
