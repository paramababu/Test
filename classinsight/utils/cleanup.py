"""Private temporary workspaces that are always removed, including on failure."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def temp_workspace(base_dir: str | None = None) -> Iterator[str]:
    """Create a 0700 temp directory and delete it (with everything inside) on exit."""
    path = tempfile.mkdtemp(prefix="classinsight_", dir=base_dir)
    os.chmod(path, 0o700)
    try:
        yield path
    finally:
        remove_tree(path)


def remove_tree(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
