"""Capture only Python files referenced by a live stack and inside explicit roots."""

import hashlib
import io
import os
import tokenize
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Source:
    digest: str
    text: str


class SourceStore:
    def __init__(self, roots=()):
        self.roots = tuple(Path(p).resolve(strict=True) for p in roots)
        if any(not p.is_dir() for p in self.roots):
            raise ValueError("Invalid source root")
        self.cache = {}

    def snapshot(self, threads):
        found, keep = {}, {}
        if not self.roots:
            return found
        for name in {f.filename for t in threads.values() for f in t.frames}:
            path = Path(name)
            if (
                path.suffix.lower() not in {".py", ".pyw"}
                or ".." in path.parts
                or name.startswith("//")
                or ":" in name[len(path.drive) :]
                or any(p.lower() in {".venv", "venv", "site-packages", "dist-packages"} for p in path.parts)
            ):
                continue
            for root in self.roots:
                try:
                    candidate = root / path
                    if not candidate.is_relative_to(root):
                        continue
                    file = candidate.resolve(strict=True)
                    if (
                        not file.is_relative_to(root)
                        or not file.is_file()
                        or file.suffix.lower() not in {".py", ".pyw"}
                    ):
                        continue
                    stat = file.stat()
                    key = (file, stat.st_mtime_ns, stat.st_size, stat.st_ino)
                    src = self.cache.get(key)
                    if src is None:
                        with file.open("rb") as stream:
                            if (
                                not os.path.samestat(stat, os.fstat(stream.fileno()))
                                or file.resolve() != file
                            ):
                                continue
                            data = stream.read()
                            after = os.fstat(stream.fileno())
                            if len(data) != stat.st_size or after.st_mtime_ns != stat.st_mtime_ns:
                                continue
                        enc = tokenize.detect_encoding(io.BytesIO(data).readline)[0]
                        src = Source(hashlib.sha256(data).hexdigest(), data.decode(enc))
                    keep[key] = found[name] = src
                    break
                except (OSError, RuntimeError, SyntaxError, UnicodeError, ValueError, LookupError):
                    continue
        self.cache = keep
        return found
