"""The engine client against a program that answers as the CLI contract says."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from openpapers.clients.engine import EngineClient
from openpapers.clients.errors import Permanent, Transient

ANALYZED = {"pages": [{"n": 1, "w_pt": 595.0, "h_pt": 842.0, "has_text": True}], "phash": None}


def _program(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "papers-engine"
    path.write_text(f"#!{sys.executable}\nimport json, os, signal, sys, time\n{body}\n")
    path.chmod(0o755)
    return path


def _client(program: Path, *, timeout_s: float = 30, memory_mb: int = 1024) -> EngineClient:
    return EngineClient(
        program.parent / "store", timeout_s=timeout_s, memory_mb=memory_mb, binary=str(program)
    )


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
        "print(json.dumps({'headers': {}}))",
    )

    with pytest.raises(Permanent, match="engine_limit"):
        _client(program, memory_mb=256).mail("ab" * 32)
    assert _client(program, memory_mb=2048).mail("ab" * 32).headers == {}
