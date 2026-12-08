
"""Secure repository paths, GitHub URLs and ZIP extraction."""

from __future__ import annotations

import re
import stat
import zipfile
from pathlib import Path


class SecurityError(Exception):
    """Raised when an input violates a security rule."""


_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *{f"COM{i}" for i in range(1, 10)},
    *{f"LPT{i}" for i in range(1, 10)},
}


def _validate_relative(relative: str) -> str:

    if not relative or "\x00" in relative:
        raise SecurityError("invalid path")

    normalized = relative.replace("\\", "/")

    if normalized.startswith("/"):
        raise SecurityError("absolute paths are not allowed")

    for part in normalized.split("/"):

        if part in ("", ".", ".."):
            raise SecurityError("unsafe path component")

        if any(c in part for c in ':<>"|?*'):
            raise SecurityError("invalid path characters")

        if any(ord(c) < 32 for c in part):
            raise SecurityError("control characters in path")

        if part.endswith((" ", ".")):
            raise SecurityError("unsafe Windows path")

        if part.split(".")[0].rstrip().upper() in _WINDOWS_RESERVED:
            raise SecurityError("reserved Windows filename")

    return normalized


def safe_join(root: str | Path, relative: str) -> Path:

    root_p = Path(root).resolve()

    relative = _validate_relative(relative)

    target = root_p / relative

    current = root_p

    for part in relative.split("/"):

        current = current / part

        if current.is_symlink():
            raise SecurityError("symlink paths are not allowed")

    target = target.resolve()

    if root_p not in target.parents:
        raise SecurityError("path escapes repository root")

    return target


_GH_URL = re.compile(
    r"https://github\.com/"
    r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/"
    r"([A-Za-z0-9_.-]+?)(?:\.git)?/?"
)


def validate_github_url(url: str) -> tuple[str, str]:

    match = _GH_URL.fullmatch(url.strip())

    if not match:
        raise SecurityError(
            "only https://github.com/<owner>/<repo> URLs are allowed"
        )

    owner, repo = match.groups()

    if repo in (".", "..") or len(repo) > 100:
        raise SecurityError("invalid repository name")

    return owner, repo


IGNORED_DIRS = {
    "node_modules", ".git", ".venv", "venv",
    "env", "__pycache__", "dist", "build",
    ".idea", ".vscode", ".pytest_cache",
    ".next", "site-packages", "target",
    ".ssh", ".aws", ".gnupg",
}


IGNORED_NAMES = {
    ".env", "id_rsa", "id_ed25519",
    ".npmrc", ".pypirc", "credentials.json",
    "secrets.json", "service-account.json",
    ".netrc", ".git-credentials",
}


IGNORED_SUFFIXES = {
    ".pem", ".key", ".p12", ".pfx",
    ".crt", ".jks", ".keystore",
}


SUPPORTED_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
}


def is_ignored(path: Path) -> bool:

    parts = {part.lower() for part in path.parts}

    if parts & IGNORED_DIRS:
        return True

    name = path.name.lower()

    if name in IGNORED_NAMES:
        return True

    if name.startswith(".env") and name != ".env.example":
        return True

    return path.suffix.lower() in IGNORED_SUFFIXES


def is_binary(path: Path) -> bool:

    try:
        with open(path, "rb") as file:
            return b"\x00" in file.read(2048)

    except OSError:
        return True


def safe_extract_zip(
    zip_path: str | Path,
    dest: str | Path,
    max_total_mb: int = 50,
    max_files: int = 5000,
) -> int:

    dest_p = Path(dest).resolve()
    dest_p.mkdir(parents=True, exist_ok=True)

    limit = max_total_mb * 1024 * 1024

    declared_total = 0
    actual_total = 0
    count = 0

    seen = set()
    entries = []

    with zipfile.ZipFile(zip_path) as archive:

        infos = archive.infolist()

        if len(infos) > max_files:
            raise SecurityError("too many files in archive")

        for info in infos:

            mode = (info.external_attr >> 16) & 0o170000

            if mode not in (
                0,
                stat.S_IFREG,
                stat.S_IFDIR,
            ):
                raise SecurityError(
                    "unsupported archive entry type"
                )

            if info.flag_bits & 1:
                raise SecurityError(
                    "encrypted ZIP entries are not allowed"
                )

            name = info.filename.replace("\\", "/").rstrip("/")

            name = _validate_relative(name)

            target = safe_join(dest_p, name)

            canonical = name.casefold()

            if canonical in seen:
                raise SecurityError(
                    "duplicate archive entry"
                )

            seen.add(canonical)

            declared_total += info.file_size

            if declared_total > limit:
                raise SecurityError(
                    "archive exceeds size limit"
                )

            entries.append((info, name, target))

        for info, name, target in entries:

            if is_ignored(Path(name)):
                continue

            if info.is_dir():

                target.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                continue

            target.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            if target.exists():
                raise SecurityError(
                    "archive would overwrite an existing file"
                )

            with archive.open(info) as source:

                with open(target, "xb") as output:

                    while chunk := source.read(65536):

                        actual_total += len(chunk)

                        if actual_total > limit:
                            raise SecurityError(
                                "archive exceeds extraction limit"
                            )

                        output.write(chunk)

            count += 1

    return count
