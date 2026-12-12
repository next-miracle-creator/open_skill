"""Versioned, self-contained directories for data and policy delivery."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def identifier(value):
    if (not isinstance(value, str) or not value.strip() or value in (".", "..")
            or Path(value).name != value or "\n" in value or "\r" in value):
        raise ValueError(f"invalid identifier: {value!r}")
    return value


def safe_path(root, relative):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"expected a relative data path: {relative}")
    return root / path


def digest(path, algorithm="sha256"):
    with path.open("rb") as file:
        if algorithm == "git-blob-sha1":
            result = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
            for chunk in iter(lambda: file.read(1 << 20), b""):
                result.update(chunk)
            return result.hexdigest()
        return hashlib.file_digest(file, algorithm).hexdigest()


def inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink() or "\n" in relative or "\r" in relative:
            raise ValueError(f"invalid delivery path: {relative}")
        if path.is_file() and relative != "SHA256SUMS":
            files[relative] = digest(path)
    return files


@contextmanager
def release(final):
    if final.exists() or final.is_symlink():
        raise FileExistsError(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".incoming-", dir=final.parent) as temporary:
        stage = Path(temporary) / "snapshot"
        stage.mkdir()
        yield stage
        (stage / "SHA256SUMS").write_text("".join(
            f"{checksum}  {name}\n" for name, checksum in inventory(stage).items()))
        stage.rename(final)


def verify(root, manifest):
    indexed = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        checksum, relative = line.split("  ", 1)
        if relative in indexed:
            raise ValueError(f"duplicate snapshot file: {relative}")
        indexed[relative] = checksum
    if manifest not in indexed or inventory(root) != indexed:
        raise ValueError(f"snapshot contents or checksum mismatch: {root}")
    return json.loads((root / manifest).read_text())
