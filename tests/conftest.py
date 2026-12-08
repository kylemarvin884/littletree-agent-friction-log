"""Shared pytest fixtures."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cli():
    """Invoke the real CLI as a subprocess from the repository root."""

    def invoke(*args, timeout: float = 60, env=None):
        return subprocess.run(
            [sys.executable, "-m", "friction", *(str(arg) for arg in args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )

    return invoke
