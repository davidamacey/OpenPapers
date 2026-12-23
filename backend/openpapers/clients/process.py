"""Run another program with a time limit and, when asked, a memory limit.

The program runs in its own session, so a timeout kills it and whatever it started. ``prlimit``
(util-linux) sets ``RLIMIT_AS`` before the program starts
(https://man7.org/linux/man-pages/man1/prlimit.1.html). Its standard error is thrown away: it may
name files, and nothing of it is logged.
"""

from __future__ import annotations

import asyncio
import os
import signal
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

_MIB = 1024 * 1024


@dataclass(frozen=True)
class Finished:
    """How a program ended: ``returncode`` below zero is the signal that killed it."""

    returncode: int
    stdout: bytes
    timed_out: bool = False


async def _run(argv: Sequence[str], timeout_s: float, env: Mapping[str, str] | None) -> Finished:
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
        env=None if env is None else {**os.environ, **env},
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout_s)
    except TimeoutError:
        os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
        return Finished(returncode=-signal.SIGKILL, stdout=b"", timed_out=True)
    except BaseException:
        # A worker being stopped must not leave the program running.
        os.killpg(process.pid, signal.SIGKILL)
        raise
    return Finished(returncode=process.returncode or 0, stdout=stdout)


def run_bounded(
    argv: Sequence[str],
    *,
    timeout_s: float,
    memory_mb: int | None = None,
    env: Mapping[str, str] | None = None,
) -> Finished:
    """Run ``argv`` (never through a shell) and wait for it. ``env`` adds to the environment."""
    if memory_mb is not None:
        argv = ["prlimit", f"--as={memory_mb * _MIB}", "--", *argv]
    return asyncio.run(_run(argv, timeout_s, env))
