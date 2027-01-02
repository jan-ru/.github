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
    r"\.(xaf|xlsx?|xltx|xltm|xlsm|xlsb|ods|csv|tsv|pdf|docx?|ppt|pptx|odt|rtf|docm|pptm|numbers"
    r"|duckdb|sqlite3?|db|parquet|mdb|accdb|zip|gz|tgz|tar|7z|rar|bz2|xz|zst|mt940|sta|xbrl|beancount)$",
    re.IGNORECASE,
)
PROLOG = re.compile(r"\s*(?:<\?.*?\?>|<!--.*?-->|<!(?!--)[^\[>]*(?:\[.*?\]\s*)?>)", re.DOTALL)
AUDIT_ROOT = re.compile(r"\s*<([\w.-]+:)?auditfile[\s/>]", re.IGNORECASE)
SPACE = r"[^\S\r\n]{0,3}"  # up to three spaces, tabs or no-break spaces between the parts of a written IBAN
IBAN = re.compile(
    rf"NL{SPACE}[0-9]{{2}}{SPACE}(?:[A-Z]{SPACE}){{4}}(?:[0-9]{SPACE}){{9}}[0-9](?![0-9])"
)
KINDS = ("policy", "objective", "risk", "appetite", "control", "assessment", "acceptance", "indicator", "procedure")
TABLE = re.compile(rf"\[\[\s*({'|'.join(KINDS)})\s*\]\]")
ENTITY = re.compile(r"""\bentity["']?\s*=\s*("{3}|'{3}|"|')(.*?)(\1|$)""")
SCALE = re.compile(r"""(?:^|["'`])\s*\[\s*["']?scale["']?\s*\.\s*(?:(["'])(.*?)(\1|$)|([A-Za-z0-9_-]+)(?=\s*[.\]]))""")

SHA256 = re.compile(r"[0-9a-f]{64}")
ISSUE = re.compile(r"[\w.-]+/[\w.-]+#[0-9]+")
UNREADABLE = "git could not read a tracked file"
UNLISTED = "a company register that names a company not in made_up_companies"
UNENDED = "a company register with a company name that does not end on its line: write it on one line"


class Refused(Exception):
    """The check cannot run. Its text is printed, so it never holds anything read from a file."""


@dataclass
class Allowed:
    companies: set[str] = field(default_factory=set)
    approved: dict[str, str] = field(default_factory=dict)  # path -> SHA-256
    exceptions: dict[str, tuple[str, str]] = field(default_factory=dict)  # path -> SHA-256, issue

    def excepted(self, path: str, content: bytes) -> bool:
        """Is an exception active for this file: is its content the content on the list?"""
        return path in self.exceptions and self.exceptions[path][0] == hashlib.sha256(content).hexdigest()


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
    prefix = subprocess.run(["git", "-C", root, "rev-parse", "--show-prefix"], capture_output=True, text=True)
    if prefix.returncode != 0:
        raise Refused("git could not list the tracked files")
    if prefix.stdout.strip():
        raise Refused("the folder to check is not the top of a git repository")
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
                raise Refused(UNREADABLE)
            size = int(header[2])
            content = git.stdout.read(size)
            if len(content) != size or git.stdout.read(1) != b"\n":
                raise Refused(UNREADABLE)
            yield os.fsdecode(path), content
        git.stdin.close()
        if git.wait() != 0:
            raise Refused(UNREADABLE)


def decode(content: bytes) -> str:
    utf16 = content.startswith((b"\xff\xfe", b"\xfe\xff"))
    return content.decode("utf-16" if utf16 else "utf-8-sig", "replace")


def unquote(match: re.Match[str]) -> str:
    return match[1] or ('"' if match[0].endswith("0022") else "'")


def lines(text: str) -> Iterator[tuple[int, str]]:
    """Each line with its number. An escaped line break or tab splits the line, which keeps its number."""
    for number, line in enumerate(text.split("\n"), 1):
        for part in re.split(r"(?<!\\)\\+[nrt]", line):
            yield number, re.sub(r"(?<!\\)\\+(?:([\"'])|u0022|u0027)", unquote, part)


def is_audit_file(text: str) -> bool:
    """Is the root element an audit file's? Source that only mentions the tag is not one."""
    pos = 0
    while prolog := PROLOG.match(text, pos):
        pos = prolog.end()
    return AUDIT_ROOT.match(text, pos) is not None


def is_valid_iban(iban: str) -> bool:
    return int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1


def toml_register(text: str) -> tuple[set[str], list[object], list[object]]:
    """The register tables, entities and scaled companies of a TOML document; none when it is not TOML."""
    kinds: set[str] = set()
    entities: list[object] = []
    scales: list[object] = []
    try:
        doc = tomllib.loads(text)
    except ValueError:
        return kinds, entities, scales
    if isinstance(doc.get("scale"), dict):
        scales = list(doc["scale"])
    todo: list[object] = [doc]
    while todo:
        item = todo.pop()
        if isinstance(item, list):
            todo += item
        elif isinstance(item, dict):
            todo += item.values()
            kinds |= {k for k in KINDS if isinstance(item.get(k), list) and any(isinstance(v, dict) for v in item[k])}
            if "entity" in item:
                entities.append(item["entity"])
    return kinds, entities, scales


def named_in(line: str) -> tuple[list[str | None], list[str | None]]:
    """The entities and the companies with a scale that a line names; None for a name that does not end on the line."""
    entities = [name if end else None for _, name, end in ENTITY.findall(line) if name or not end]
    scales = [bare or (name if end else None) for _, name, end, bare in SCALE.findall(line)]
    return entities, scales


def register_lines(text: str, numbered: list[tuple[int, str]], companies: set[str]) -> list[tuple[int | None, str]]:
    """Where a company register is refused, with the rule; nothing when it is not a register or names only listed ones.

    A TOML document is judged by its parsed content. The patterns find a register inside code, and the line numbers.
    A line with an unlisted name and one that does not end on it gives only the first rule.
    When only the parsed content shows an unlisted company, the one finding has no line.
    """
    kinds = {kind for _, line in numbered for kind in TABLE.findall(line)}
    named = [(n, *named_in(line)) for n, line in numbered]
    found: list[tuple[int | None, str]] = []
    if len(kinds) >= 2 and any(entities for _, entities, _ in named):
        unlisted = {n for n, e, s in named if any(x is not None and x not in companies for x in e + s)}
        unended = {n for n, e, s in named if None in e + s} - unlisted
        found = sorted([(n, UNLISTED) for n in unlisted] + [(n, UNENDED) for n in unended])
    kinds, entities, scales = toml_register(text)
    unlisted_parsed = any(not isinstance(name, str) or name not in companies for name in entities + scales)
    if not found and len(kinds) >= 2 and entities and unlisted_parsed:
        found.append((None, UNLISTED))
    return found


def findings(path: str, content: bytes, allowed: Allowed) -> list[tuple[int | None, str]]:
    """What is refused in one file: the line, when there is one, and the rule."""
    if allowed.excepted(path, content):
        return []
    sha256 = hashlib.sha256(content).hexdigest()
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
        ibans = {n for n, line in numbered for i in IBAN.findall(line) if is_valid_iban(re.sub(r"\s", "", i))}
        found += [(n, f"a valid IBAN, {unless}") for n in sorted(ibans)]
    try:
        found += register_lines(text, numbered, allowed.companies)
    except RecursionError:
        found.append((None, "nested too deeply to check"))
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
        print(
            f"Made-up data can be listed in {LIST}: a company by its name, a file with a reason and the SHA-256 that "
            "`git show :<path> | shasum -a 256` gives."
        )
        return 1
    apart = ", apart from the exceptions above" if any(allowed.excepted(*file) for file in files) else ""
    print(f"No company data found in {len(files)} tracked files{apart}")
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
