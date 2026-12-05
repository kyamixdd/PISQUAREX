"""Build reproducible wheel and source distributions for PI²: X."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_FALLBACK_EPOCH = 315532800


def _source_epoch() -> int:
    configured = os.environ.get("SOURCE_DATE_EPOCH")
    if configured:
        try:
            epoch = int(configured)
        except ValueError as exc:
            raise ValueError("SOURCE_DATE_EPOCH must be an integer timestamp") from exc
        if epoch < 0:
            raise ValueError("SOURCE_DATE_EPOCH must not be negative")
        return epoch

    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            cwd=_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return int(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return _FALLBACK_EPOCH


def _normalize_source_archive(path: Path, epoch: int) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        with (
            tarfile.open(path, "r:gz") as source,
            temporary.open("wb") as raw_output,
            gzip.GzipFile(
                filename="", mode="wb", fileobj=raw_output,
                compresslevel=9, mtime=epoch,
            ) as compressed_output,
            tarfile.open(
                fileobj=compressed_output, mode="w",
                format=tarfile.PAX_FORMAT,
            ) as normalized,
        ):
            members = sorted(source.getmembers(), key=lambda member: member.name)
            for member in members:
                item = tarfile.TarInfo(member.name)
                item.type = member.type
                item.linkname = member.linkname
                item.size = member.size if member.isfile() else 0
                item.mode = (
                    0o755 if member.isdir()
                    else 0o777 if member.issym()
                    else 0o644
                )
                item.mtime = epoch
                item.uid = item.gid = 0
                item.uname = item.gname = ""
                item.pax_headers = {}
                if member.isfile():
                    payload = source.extractfile(member)
                    if payload is None:
                        raise OSError(f"Could not read archive member: {member.name}")
                    normalized.addfile(item, payload)
                else:
                    normalized.addfile(item)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def build(output_dir: Path) -> list[Path]:
    epoch = _source_epoch()
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = str(epoch)
    output_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "build", "--outdir", str(output_dir)],
        cwd=_ROOT,
        env=environment,
        check=True,
    )
    artifacts = sorted(output_dir.glob("*"))
    archives = [path for path in artifacts if path.name.endswith(".tar.gz")]
    for archive in archives:
        _normalize_source_archive(archive, epoch)
    subprocess.run(
        [sys.executable, "-m", "twine", "check", *map(str, artifacts)],
        cwd=_ROOT,
        check=True,
    )
    return artifacts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=_ROOT / "dist")
    parser.add_argument(
        "--check-reproducible",
        action="store_true",
        help="build twice and compare every distribution by SHA-256",
    )
    args = parser.parse_args()
    try:
        artifacts = build(args.output_dir.resolve())
        if args.check_reproducible:
            with tempfile.TemporaryDirectory(prefix="pi2x-repro-") as temporary:
                comparison = build(Path(temporary))
                hashes = {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in artifacts
                }
                comparison_hashes = {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in comparison
                }
                if hashes != comparison_hashes:
                    raise ValueError(
                        "Two distribution builds produced different artifact hashes."
                    )
            print("Reproducibility check passed.")
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"Build failed: {exc}", file=sys.stderr)
        return 1
    for artifact in artifacts:
        print(artifact)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
