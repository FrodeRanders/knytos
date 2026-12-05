"""Capture bounded application inputs before the native build consumes them."""
import os
import re
import stat
from pathlib import Path

MAX_FILES = 48
MAX_BYTES = 900 * 1024
MAX_APP_BYTES = 64 * 1024
NAME = re.compile(r"[a-z][A-Za-z0-9_]{0,63}\Z")


def capture(directory):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("application directory must be a nonsymlink ebin directory")
    names = sorted(directory.iterdir())
    if not 2 <= len(names) <= MAX_FILES:
        raise ValueError("application requires one .app and 1..47 BEAM files")
    files = {}
    total = 0
    for path in names:
        if path.suffix not in (".app", ".beam") or not NAME.fullmatch(path.stem):
            raise ValueError("unsupported application filename: " + path.name)
        if path.stem.startswith(("knytos_", "erts_", "prim_")):
            raise ValueError("reserved runtime module prefix: " + path.stem)
        # Read each input once through one bounded regular-file descriptor.
        # Later validation, embedding and hashes use only this captured copy.
        flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES - total:
                raise ValueError("application input is not a bounded regular file: " + path.name)
            data = stream.read(MAX_BYTES - total + 1)
        if path.suffix == ".app" and len(data) > MAX_APP_BYTES:
            raise ValueError("application resource exceeds 64 KiB")
        total += len(data)
        if total > MAX_BYTES:
            raise ValueError("application input exceeds 900 KiB")
        files[path.name] = data
    applications = [name for name in files if name.endswith(".app")]
    if len(applications) != 1:
        raise ValueError("application directory requires exactly one .app resource")
    return applications[0][:-4], files
