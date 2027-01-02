"""actions/company-data: the script, run as a caller runs it, on small git repositories with made-up data.

Every company, hash and IBAN here is invented. An IBAN is built at run time, from a bank code that does not exist, so
that no valid one stands in this file. Each refusal is also checked for what it may not do: repeat what it found.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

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

    def _run(
        files: dict[str, str | bytes], listed: str | None = EMPTY, timeout: float | None = None
    ) -> subprocess.CompletedProcess[str]:
        repo = tmp_path / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        if listed is not None:
            files = {LIST: listed, **files}
        for name, content in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_bytes(content.encode() if isinstance(content, str) else content)
        git(repo, "add", "-A")
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(repo)], capture_output=True, text=True, timeout=timeout
        )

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


@pytest.mark.parametrize(
    "name",
    [
        "a.csv", "b/Book.XLSX", "c.pdf", "d.duckdb", "e.tar.gz", "f.beancount", "g.docx", "h.rar", "i.pptx",
        "j.bz2", "k.xz", "l.zst", "m.xltx", "n.xltm", "o.ppt",
        "p.odt", "q.rtf", "r.docm", "s.pptm", "t.numbers",
    ],
)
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


def test_an_audit_file_behind_a_doctype_with_an_internal_subset_is_refused(run):
    text = (
        '<?xml version="1.0"?>\n<!DOCTYPE auditfile [ <!ENTITY a "b"> ]>\n'
        '<auditfile xmlns="x"><name>Planted BV</name></auditfile>\n'
    )
    refused(run({"notes.txt": text}), "notes.txt: an audit file (XAF), not on the list", never=("Planted",))


def test_an_audit_file_with_a_prefixed_root_is_refused(run):
    text = '<x-af:auditfile xmlns:x-af="x"><name>Planted BV</name></x-af:auditfile>\n'
    refused(run({"notes.txt": text}), "notes.txt: an audit file (XAF), not on the list", never=("Planted",))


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


def groups(text: str, separator: str) -> str:
    return separator.join(text[i : i + 4] for i in range(0, len(text), 4))


WRITTEN = {
    "escaped tab in a string": lambda p: f'x = "a\\t{p}"\n',
    "after an underscore": lambda p: f"acct_{p}\n",
    "after the word IBAN": lambda p: f"IBAN{p}\n",
    "before an underscore": lambda p: f"{p}_x\n",
    "before EUR": lambda p: f"{p}EUR\n",
    "groups of four with no-break spaces": lambda p: groups(p, "\u00a0") + "\n",
    "groups of four with two spaces": lambda p: groups(p, "  ") + "\n",
    "groups of four with three spaces": lambda p: groups(p, "   ") + "\n",
    "groups of four with a tab": lambda p: groups(p, "\t") + "\n",
    "a space after NL": lambda p: "NL " + p[2:] + "\n",
}


@pytest.mark.parametrize("form", list(WRITTEN))
def test_an_iban_with_up_to_three_spaces_tabs_or_no_break_spaces_is_refused(run, form):
    planted = iban()
    text = WRITTEN[form](planted)
    refused(run({"a.md": text}), "a.md:1: a valid IBAN, not on the list", never=(planted, text.strip()))


def test_an_iban_with_one_digit_more_passes(run):
    assert run({"a.md": f"{iban()}0\n"}).returncode == 0


def test_a_valid_iban_after_an_escaped_line_break_is_refused(run):
    planted = iban()
    refused(run({"a.ts": f'x = "one\\n{planted}"\n'}), "a.ts:1: a valid IBAN, not on the list", never=(planted,))


def test_an_iban_with_a_wrong_check_number_passes(run):
    assert run({"a.md": "NL00TEST0123456789\n"}).returncode == 0


def test_a_valid_iban_passes_when_the_file_is_on_the_list(run):
    text = f"{iban()}\n"
    assert run({"a.md": text}, EMPTY + approved("a.md", text)).returncode == 0


@pytest.mark.parametrize(
    ("path", "content", "secret"),
    [
        ("a.csv", "Planted BV\n", "Planted"),
        ("notes.txt", AUDIT, "Planted"),
        ("a.md", f"{iban()}\n", iban()),
    ],
    ids=["data-file", "audit-file", "iban"],
)
def test_an_exception_passes_with_a_warning_that_names_its_issue(run, path, content, secret):
    result = run({path: content}, EMPTY + exception(path, content))
    assert result.returncode == 0
    assert f"::warning file={path}::{path}: a temporary exception, until jan-ru/example#1\n" in result.stdout
    assert secret not in result.stdout


def test_an_exception_does_not_hold_for_other_content(run):
    result = run({"a.csv": "Planted BV\n"}, EMPTY + exception("a.csv", "x\n"))
    refused(result, "a.csv: a data file, not the content that is on the list", never=("Planted",))


def test_a_listed_audit_file_with_other_content_is_refused(run):
    result = run({"notes.txt": AUDIT.replace("Planted", "Other")}, EMPTY + approved("notes.txt", AUDIT))
    refused(result, "notes.txt: an audit file (XAF), not the content that is on the list", never=("Other",))


def test_a_listed_iban_file_with_other_content_is_refused(run):
    planted = iban("1111111111")
    result = run({"a.md": f"{planted}\n"}, EMPTY + approved("a.md", f"{iban()}\n"))
    refused(result, "a.md:1: a valid IBAN, not the content that is on the list", never=(planted,))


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


def test_a_backslash_run_does_not_make_the_check_quadratic(run):
    files = {"a.txt": "\\" * 200_000 + "x\n", "b.txt": "\\" * 200_000 + '"\n'}
    assert run(files, timeout=20).returncode == 0


def test_a_run_of_unclosed_comment_openings_is_checked_in_linear_time(run):
    assert run({"a.txt": "<!-- >" * 50_000}, timeout=20).returncode == 0


def test_a_subfolder_is_refused_as_the_root(tmp_path):
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "a.csv").write_text("x\n")
    (repo / "sub" / LIST).write_text(EMPTY)
    (repo / "sub" / "b.md").write_text("x\n")
    git(repo, "add", "-A")
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(repo / "sub")], capture_output=True, text=True
    )
    refused(result, "the folder to check is not the top of a git repository")


def test_a_tracked_file_that_git_cannot_read_in_full_is_refused(tmp_path):
    planted = iban()
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / LIST).write_text(EMPTY)
    (repo / "a.md").write_text("one\n")
    (repo / "zz.md").write_text(f"text\n{planted}\n")
    git(repo, "add", "-A")
    oid = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", ":zz.md"], capture_output=True, text=True, check=True
    ).stdout.strip()
    loose = repo / ".git" / "objects" / oid[:2] / oid[2:]
    data = loose.read_bytes()
    loose.chmod(0o644)
    loose.write_bytes(data[: len(data) // 2])
    result = subprocess.run([sys.executable, "-I", str(SCRIPT), str(repo)], capture_output=True, text=True)
    refused(result, "git could not read a tracked file", never=(planted,))


def test_a_git_that_fails_after_it_read_a_file_is_refused(tmp_path, run, monkeypatch):
    real = shutil.which("git")
    stub = tmp_path / "bin"
    stub.mkdir()
    script = stub / "git"
    script.write_text(f'#!/bin/sh\n"{real}" "$@" || exit $?\ncase " $* " in *" cat-file "*) exit 1 ;; esac\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stub}{os.pathsep}{os.environ['PATH']}")
    refused(run({"a.md": "x\n"}), "git could not read a tracked file")


REGISTER = '[[policy]]\nid = "p"\nentity = "{0}"\n\n[[risk]]\nid = "r"\nentity = "{0}"\n'
RULE = "a company register that names a company not in made_up_companies"
UNENDED = "a company register with a company name that does not end on its line: write it on one line"
MADE_UP = 'made_up_companies = ["EXAMPLE"]\n'


@pytest.mark.parametrize("name", ["register.toml", "notes.txt"])
def test_a_register_for_an_unlisted_company_is_refused_under_any_name(run, name):
    result = run({name: REGISTER.format("PLANTED")}, MADE_UP)
    refused(result, f"{name}:3: {RULE}", f"{name}:7: {RULE}", never=("PLANTED",))


def test_a_register_for_made_up_companies_passes(run):
    assert run({"register.toml": REGISTER.format("EXAMPLE")}, MADE_UP).returncode == 0


@pytest.mark.parametrize("entity", ["EXAMPLE PLANTED", "example"])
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


def test_an_empty_entity_in_a_register_is_refused_once_without_a_line(run):
    refused(run({"r.toml": REGISTER.format("")}, MADE_UP), f"r.toml: {RULE}")


@pytest.mark.parametrize(
    "text",
    [
        '[["policy"]]\nentity = "PLANTED"\n\n[["risk"]]\nentity = "PLANTED"\n',
        'policy = [{entity = "PLANTED"}]\nrisk = [{entity = "PLANTED"}]\n',
        'policy = [{entity = "PLANTED\\tBV"}]\nrisk = [{entity = "PLANTED\\tBV"}]\n',
        'policy = [{entity = "EXAMPLE\\"PLANTED"}]\nrisk = [{entity = "EXAMPLE\\"PLANTED"}]\n',
        'policy = [{entity = """PLANTED"""}]\nrisk = [{entity = """PLANTED"""}]\n',
        "policy = [{entity = 1}]\nrisk = [{entity = 1}]\n",
    ],
    ids=["quoted-tables", "inline-arrays", "escaped-tab", "escaped-quote", "multi-line-string", "integer"],
)
def test_a_toml_register_the_patterns_do_not_see_is_refused_without_a_line(run, text):
    refused(run({"r.toml": text}, MADE_UP), f"r.toml: {RULE}", never=("PLANTED",))


@pytest.mark.parametrize(
    "header",
    ['[scale."Planted\'Up BV"]', '[scale."PLANTED".impact]', '["scale".PLANTED]'],
)
def test_an_unlisted_company_that_only_a_scale_names_is_refused_with_its_line(run, header):
    text = REGISTER.format("EXAMPLE") + "\n" + header + '\n1 = "low"\n'
    refused(run({"r.toml": text}, MADE_UP), f"r.toml:9: {RULE}", never=("PLANTED", "Planted"))


def test_a_listed_company_in_a_scale_passes(run):
    text = REGISTER.format("EXAMPLE") + '\n[scale.EXAMPLE.impact]\n1 = "low"\n'
    assert run({"r.toml": text}, MADE_UP).returncode == 0


def test_a_register_in_code_with_quotes_written_as_unicode_escapes_is_refused(run):
    escaped = REGISTER.format("PLANTED").replace('"', "\\u0022").replace("\n", "\\n")
    result = run({"a.ts": f'// made by a script\nexport const R = "{escaped}"\n'}, MADE_UP)
    refused(result, f"a.ts:2: {RULE}", never=("PLANTED",))


def test_a_register_in_code_whose_string_starts_with_a_scale_header_is_refused(run):
    text = 'x = "[scale.PLANTED]\\n[[policy]]\\nentity = \\"EXAMPLE\\"\\n[[risk]]\\nentity = \\"EXAMPLE\\"\\n"\n'
    refused(run({"a.ts": text}, MADE_UP), f"a.ts:1: {RULE}", never=("PLANTED",))


def test_a_register_in_code_with_an_escaped_tab_in_an_entity_is_refused(run):
    entity = '\\"PLANTED\\\\tBV\\"'
    text = f'// made by a script\nexport const R = "[[policy]]\\nentity = {entity}\\n[[risk]]\\nentity = {entity}\\n"\n'
    refused(run({"a.ts": text}, MADE_UP), f"a.ts:2: {UNENDED}", never=("PLANTED",))


def test_a_scale_header_with_twenty_thousand_spaces_is_checked_in_linear_time(run):
    text = '[[policy]]\nentity = "EXAMPLE"\n\n[[risk]]\nentity = "EXAMPLE"\n\n[scale.' + " " * 20_000 + "\n"
    assert run({"r.toml": text}, MADE_UP, timeout=20).returncode == 0



@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.ts", '// made by a script\nexport const R = "[[policy]]\\nentity = \\"EXAMPLE\\\\tPLANTED\\"\\n'
                 '[[risk]]\\nentity = \\"EXAMPLE\\"\\n"\n'),
        ("a.ts", '// made by a script\nexport const R = "[[policy]]\\nentity = \\"EXAMPLE\\\\nPLANTED\\"\\n'
                 '[[risk]]\\nentity = \\"EXAMPLE\\"\\n"\n'),
        ("a.ts", '// made by a script\nexport const R = "[[policy]]\\nentity = \\"EXAMPLE\\"\\n'
                 '[[risk]]\\nentity = \\"EXAMPLE\\"\\n[scale.\\"PLANTED\\\\tBV\\"]\\n"\n'),
        (
            "a.py",
            "R = load('''[[policy]]\nentity = \"\"\"\nPLANTED\"\"\"\n[[risk]]\n''')\n",
        ),
        (
            "a.py",
            "R = load('''[[policy]]\nentity = \"\"\"\nPLANTED\"\"\"\n[[risk]]\nentity = \"EXAMPLE\"\n''')\n",
        ),
    ],
    ids=[
        "escaped-tab-in-name",
        "escaped-line-break-in-name",
        "scale-name-escaped-tab",
        "triple-quote-next-line",
        "triple-quote-next-line-beside-example",
    ],
)
def test_a_name_in_code_that_does_not_end_on_its_line_is_refused_with_its_line(run, name, text):
    refused(run({name: text}, MADE_UP), f"{name}:2: {UNENDED}", never=("PLANTED", "BV"))


def test_a_toml_name_on_the_line_after_the_quotes_is_refused_with_its_line(run):
    text = '[[policy]]\nentity = """\nEXAMPLE"""\n[[risk]]\nentity = "EXAMPLE"\n'
    refused(run({"r.toml": text}, MADE_UP), f"r.toml:2: {UNENDED}")


@pytest.mark.parametrize("escape", ["\\'", "\\u0027"], ids=["backslash-quote", "unicode-escape"])
def test_a_register_in_code_with_single_quotes_written_as_escapes_is_refused(run, escape):
    escaped = REGISTER.format("PLANTED").replace('"', escape).replace("\n", "\\n")
    result = run({"a.ts": f'// made by a script\nexport const R = "{escaped}"\n'}, MADE_UP)
    refused(result, f"a.ts:2: {RULE}", never=("PLANTED",))


def test_a_scale_key_inside_a_risk_is_not_a_company_scale(run):
    text = '[[policy]]\nentity = "EXAMPLE"\n\n[[risk]]\nid = "r"\nentity = "EXAMPLE"\nscale = {min = 1, max = 5}\n'
    assert run({"r.toml": text}, MADE_UP).returncode == 0


def test_code_that_reads_a_register_for_a_listed_company_passes(run):
    text = '"""Reads a register such as:\n\n[[policy]]\n[[risk]]\nentity = "EXAMPLE"\nentity = ""\n"""\n'
    text += "rows[scale.entity]\nd = [scale.domain]\n"
    assert run({"reader.py": text}, MADE_UP).returncode == 0


def test_a_file_nested_too_deeply_is_refused_and_the_other_files_are_checked(run):
    result = run({"a.txt": "x = " + "[" * 100_000, "b.csv": "x\n"}, MADE_UP)
    refused(result, "a.txt: nested too deeply to check", "b.csv: a data file, not on the list")


def test_a_line_with_an_unlisted_name_and_an_unended_one_gives_only_the_first_rule(run):
    text = 'x = "[[policy]]\\nentity = \\"PLANTED\\"\\n[[risk]]\\nentity = \\"EXAMPLE\\\\tBV\\"\\n"\n'
    refused(run({"a.ts": text}, MADE_UP), f"a.ts:1: {RULE}", never=("PLANTED",))


def test_a_scale_name_without_quotes_counts_only_before_a_dot_or_a_bracket(run):
    text = 'R = """\n[[policy]]\nentity = "EXAMPLE"\n[[risk]]\n"""\nd = [\n    [scale.domain, 1],\n]\n'
    assert run({"a.py": text}, MADE_UP).returncode == 0


def test_code_that_writes_a_name_with_json_dumps_passes(run):
    text = 'HEAD = """\n[[policy]]\n[[risk]]\nentity = "EXAMPLE"\n"""\nrow = f\'entity = {json.dumps(name)}\'\n'
    assert run({"writer.py": text}, MADE_UP).returncode == 0


@pytest.mark.parametrize("line", ["if line.startswith('entity = \"'):", "row = 'entity = ' + json.dumps(name)"])
def test_code_with_a_quote_directly_after_entity_is_refused_with_the_second_rule(run, line):
    refused(run({"a.py": f"# [[policy]] and [[risk]]\n{line}\n"}, MADE_UP), f"a.py:2: {UNENDED}")


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (REGISTER.format("EXAMPLE") + '# entity = "PLANTED"\n', 8),
        ('[[policy]]\nentity = "EXAMPLE"\n# [[risk]]\n# entity = "PLANTED"\n', 4),
    ],
    ids=["entity", "table-and-entity"],
)
def test_a_commented_out_entry_in_a_toml_register_is_refused_with_its_line(run, text, line):
    refused(run({"r.toml": text}, MADE_UP), f"r.toml:{line}: {RULE}", never=("PLANTED",))


def test_the_closing_text_says_where_the_data_goes_and_how_made_up_data_is_listed(run):
    result = run({"a.csv": "x\n"})
    assert result.stdout.splitlines()[-3:] == [
        "Company data does not belong in a repository: keep it in the data folder.",
        "If it was already pushed, that is an incident: tell the owner, and do not repeat the content.",
        "Made-up data can be listed in .company-data.toml: a company by its name, a file with a reason and the "
        "SHA-256 that `git show :<path> | shasum -a 256` gives.",
    ]


@pytest.mark.parametrize(
    ("listed", "warnings", "end"),
    [
        (EMPTY + exception("a.csv", "x\n"), 1, ", apart from the exceptions above"),
        (EMPTY + exception("a.md", "old\n"), 1, ""),
        (EMPTY + exception("gone.csv", "x\n"), 1, ""),
        (EMPTY + approved("a.csv", "x\n"), 0, ""),
    ],
    ids=["active", "other-content", "file-gone", "none"],
)
def test_the_last_line_says_when_an_active_exception_was_left_out(run, listed, warnings, end):
    files = {"a.md": "x\n"}
    if '"a.csv"' in listed:
        files["a.csv"] = "x\n"
    result = run(files, listed)
    assert result.returncode == 0
    assert result.stdout.count("::warning") == warnings
    assert result.stdout.splitlines()[-1] == f"No company data found in {len(files) + 1} tracked files{end}"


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
    env["PYTHONPATH"] = str(repo)  # without -I the repository's tomllib.py would be imported
    result = subprocess.run(["bash", "-c", step["run"]], cwd=tmp_path, env=env, capture_output=True, text=True)
    refused(result, "a.csv: a data file, not on the list")
