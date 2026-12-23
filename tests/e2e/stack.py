"""Where the throw-away stack of the browser tests is and how to control it (scripts/e2e.sh).

Provenance: the shape of OpenSuite's tests/e2e/stack.py (commit 4752f1a).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from playwright.sync_api import ViewportSize

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = ("docker-compose.yaml", "docker-compose.e2e.yaml", "tests/e2e/compose.yaml")
URL = os.environ.get("OPENPAPERS_E2E_URL", "http://127.0.0.1:5877")
SCREENSHOTS = ROOT / "docs/screenshots"

DESKTOP: ViewportSize = {"width": 1440, "height": 900}
PHONE: ViewportSize = {"width": 430, "height": 932}


def compose(*args: str) -> str:
    """Run ``docker compose`` on the test stack and give its output.

    The environment is the one scripts/e2e.sh exported: its secrets and store folders.
    """
    files = [part for name in COMPOSE_FILES for part in ("-f", name)]
    done = subprocess.run(
        ["docker", "compose", "--env-file", os.devnull, *files, *args],
        cwd=ROOT,
        check=True,
        timeout=120,
        capture_output=True,
        text=True,
    )
    return done.stdout


def model_requests() -> str:
    """Every request the fake model got, as JSON: what Ask really sent out.

    The fake publishes no port, so it is asked from inside its own container.
    """
    url = "http://127.0.0.1:8000/__requests"
    ask = f"import urllib.request as u; print(u.urlopen('{url}', timeout=5).read().decode())"
    return compose("exec", "-T", "fake-anthropic", "python", "-c", ask)
