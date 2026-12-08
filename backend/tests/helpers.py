import contextlib
import shutil


@contextlib.contextmanager
def no_docker():
    """Make tests deterministic on machines that DO have Docker: pretend it is missing."""
    old = shutil.which
    shutil.which = lambda *a, **k: None
    try:
        yield
    finally:
        shutil.which = old


class Skip(Exception):
    """Raised when a test cannot run in this environment (used by the fallback runner)."""


def skip(reason: str):
    try:
        import pytest
    except ImportError:
        raise Skip(reason)
    pytest.skip(reason)
