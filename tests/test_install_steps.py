"""The install steps of actions/gitleaks and actions/scorecard, run as written in action.yml.

tests/fake_curl/curl comes first on PATH and "downloads" a tarball the test builds, holding a stand-in binary. With the
SHA-256 pinned in action.yml the tarball cannot match, so the step must refuse it; with the tarball's own hash the
same step installs it, so the refusal is the hash and nothing else.
"""

import hashlib
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FAKE = ROOT / "tests" / "fake_curl"


def install_step(action: str) -> dict:
    steps = yaml.safe_load((ROOT / "actions" / action / "action.yml").read_text())["runs"]["steps"]
    return next(s for s in steps if s["name"].startswith("Install"))


def tarball(path: Path, binary: str) -> str:
    data = b"#!/bin/sh\necho stand-in\n"
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo(binary)
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Install:
    def __init__(self, tmp_path: Path, action: str, binary: str, sha_key: str, sha: str | None = None):
        step = install_step(action)
        tmp_path.mkdir()
        self.temp = tmp_path / "runner_temp"
        self.temp.mkdir()
        self.github_path = tmp_path / "github_path"
        self.github_path.write_text("")
        self.log = tmp_path / "curl.log"
        body = tmp_path / "download.tar.gz"
        own_sha = tarball(body, binary)
        env = {
            **os.environ,
            **{k: str(v) for k, v in step["env"].items()},
            "PATH": f"{FAKE}{os.pathsep}{os.environ['PATH']}",
            # relative, run from tmp_path: tar takes a drive letter (C:) for a remote host
            "RUNNER_TEMP": self.temp.name,
            "GITHUB_PATH": str(self.github_path),
            "FAKE_CURL_LOG": str(self.log),
            "FAKE_CURL_BODY": str(body),
        }
        if sha == "own":
            env[sha_key] = own_sha
        self.proc = subprocess.run(
            ["bash", "-c", step["run"]], cwd=tmp_path, env=env, capture_output=True, text=True
        )

    @property
    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []


def refuses_a_mismatch(tmp_path: Path, action: str, binary: str, sha_key: str) -> None:
    refused = Install(tmp_path / "pinned", action, binary, sha_key)
    assert len(refused.calls) == 1
    assert refused.proc.returncode != 0
    assert "FAILED" in refused.proc.stdout + refused.proc.stderr
    assert not (refused.temp / f"{binary}-bin" / binary).exists()
    assert refused.github_path.read_text() == ""

    installed = Install(tmp_path / "own", action, binary, sha_key, sha="own")
    assert installed.proc.returncode == 0, installed.proc.stderr
    assert (installed.temp / f"{binary}-bin" / binary).exists()


def test_gitleaks_install_refuses_a_download_whose_sha256_does_not_match(tmp_path):
    refuses_a_mismatch(tmp_path, "gitleaks", "gitleaks", "GITLEAKS_SHA256")


def test_scorecard_install_refuses_a_download_whose_sha256_does_not_match(tmp_path):
    refuses_a_mismatch(tmp_path, "scorecard", "scorecard", "SCORECARD_SHA256")
