"""Generated temporary upload storage with automatic cleanup."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


@contextmanager
def temporary_upload(extension: str) -> Iterator[Path]:
    """Yield a generated upload path and remove its private directory on exit."""
    with TemporaryDirectory(prefix="moshi-intake-") as temp_dir:
        yield Path(temp_dir) / f"upload{extension}"
