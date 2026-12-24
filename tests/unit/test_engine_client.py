"""The engine client against a program that answers as the CLI contract says."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from openpapers.clients.engine import EngineClient, Limits
from openpapers.clients.errors import Permanent, Transient

PAGE = {"n": 1, "w_pt": 595.0, "h_pt": 842.0, "has_text": True, "chars": 7, "rotation": 0}
ANALYZED = {"pages": [PAGE], "derived": [], "phash": None, "minhash": None}
HEADERS: dict[str, object] = {
    "from": None,
    "to": [],
    "cc": [],
    "subject": None,
    "date": None,
    "message_id": None,
}
MAIL: dict[str, object] = {"headers": HEADERS, "body_html_path": None, "attachments": []}


def _program(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "papers-engine"
    path.write_text(f"#!{sys.executable}\nimport json, os, signal, sys, time\n{body}\n")
    path.chmod(0o755)
    return path


def _client(program: Path, *, timeout_s: float = 30, memory_mb: int = 1024) -> EngineClient:
    limits = Limits(timeout_s=timeout_s, memory_mb=memory_mb, max_pages=3000, max_upload_mb=512)
    return EngineClient(program.parent / "store", limits, binary=str(program))


def test_the_command_line_is_the_contracts_and_the_answer_is_typed(tmp_path: Path) -> None:
    seen = tmp_path / "argv.json"
    program = _program(
        tmp_path,
        f"open({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        f"print({json.dumps(ANALYZED)!r})",
    )

    result = _client(program).analyze("ab" * 32, 1, source_view=True)

    assert (result.pages[0].w_pt, result.pages[0].has_text) == (595.0, True)
    assert json.loads(seen.read_text()) == [
        "analyze",
        "--store",
        str(tmp_path / "store"),
        "--sha256",
        "ab" * 32,
        "--recipe",
        "1",
        "--source",
        "view",
    ]


@pytest.mark.parametrize(
    ("body", "error", "code"),
    [
        ("sys.exit(2)", Permanent, "engine_usage"),
        ("print(json.dumps({'refused': 'encrypted'})); sys.exit(3)", Permanent, "encrypted"),
        ("print('not json'); sys.exit(3)", Permanent, "refused"),
        ("sys.exit(4)", Permanent, "engine_limit"),
        # What a Rust program does when an allocation fails under RLIMIT_AS.
        ("os.abort()", Permanent, "engine_limit"),
        ("os.kill(os.getpid(), signal.SIGKILL)", Permanent, "engine_limit"),
        ("sys.exit(5)", Transient, "engine_internal"),
        ("print('{}')", Permanent, "engine_output"),
    ],
)
def test_each_way_of_ending_is_a_typed_error(
    tmp_path: Path, body: str, error: type[Exception], code: str
) -> None:
    client = _client(_program(tmp_path, body))

    with pytest.raises(error, match=f"^{code}$"):
        client.store(tmp_path / "upload")


def test_a_program_that_is_not_there_is_reported(tmp_path: Path) -> None:
    client = _client(tmp_path / "absent")

    with pytest.raises(Permanent, match="engine_missing"):
        client.mail("ab" * 32)


def test_a_program_that_hangs_is_killed_at_the_time_limit(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    program = _program(
        tmp_path, f"open({str(pid_file)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)"
    )

    with pytest.raises(Permanent, match="engine_timeout"):
        _client(program, timeout_s=2).mail("ab" * 32)

    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)


def test_the_memory_limit_reaches_the_program(tmp_path: Path) -> None:
    program = _program(
        tmp_path,
        "try:\n    bytearray(600 * 1024 * 1024)\nexcept MemoryError:\n    sys.exit(4)\n"
        f"print({json.dumps(MAIL)!r})",
    )

    with pytest.raises(Permanent, match="engine_limit"):
        _client(program, memory_mb=256).mail("ab" * 32)
    assert _client(program, memory_mb=2048).mail("ab" * 32).headers.to == []


def test_the_limits_and_the_pdfium_folder_reach_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PAPERS_PDFIUM_DIR", "/opt/pdfium/lib")
    seen = tmp_path / "env.json"
    names = (
        "OPENPAPERS_MAX_PAGES",
        "OPENPAPERS_MAX_UPLOAD_MB",
        "OPENPAPERS_ENGINE_TIMEOUT_S",
        "OPENPAPERS_ENGINE_MEMORY_MB",
        "PAPERS_PDFIUM_DIR",
    )
    program = _program(
        tmp_path,
        f"open({str(seen)!r}, 'w').write(json.dumps([os.environ.get(n) for n in {names!r}]))\n"
        f"print({json.dumps(MAIL)!r})",
    )
    limits = Limits(timeout_s=30, memory_mb=1500, max_pages=40, max_upload_mb=9)
    client = EngineClient(tmp_path / "store", limits, binary=str(program))

    client.mail("ab" * 32)

    assert json.loads(seen.read_text()) == ["40", "9", "30", "1500", "/opt/pdfium/lib"]


def test_sheet_asks_for_the_grid_of_a_blob(tmp_path: Path) -> None:
    seen = tmp_path / "argv.json"
    program = _program(
        tmp_path,
        f"open({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        "print(json.dumps({'derived': ['derived/x/r2/sheet.json']}))",
    )

    result = _client(program).sheet("ab" * 32, 2)

    assert result.derived == ["derived/x/r2/sheet.json"]
    assert json.loads(seen.read_text())[-4:] == ["--sha256", "ab" * 32, "--recipe", "2"]
    assert json.loads(seen.read_text())[0] == "sheet"


def test_a_scan_names_the_file_types_and_an_empty_list_runs_nothing(tmp_path: Path) -> None:
    seen = tmp_path / "argv.json"
    entry = {"rel_path": "a.pdf", "size": 1, "mtime": 0, "sha256": "ab" * 32, "change": "new"}
    program = _program(
        tmp_path,
        f"open({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\nprint({json.dumps(entry)!r})",
    )
    client = _client(program)

    assert client.scan(tmp_path, tmp_path / "manifest", []) == []
    assert not seen.exists()

    found = client.scan(tmp_path, tmp_path / "manifest", {"pdf", "eml"})

    assert [e.rel_path for e in found] == ["a.pdf"]
    argv = json.loads(seen.read_text())
    assert argv[argv.index("--include") + 1] == "eml,pdf"
