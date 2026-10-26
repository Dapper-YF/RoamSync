"""Retire historical RoamSync copies into one content-addressed local archive.

Default is inventory only. Explicit --retire verifies recoverability before
removing each exact source directory. Official source/backups are never targets.
Git-known files are recovered from one verified bundle; unique bytes are gzipped
once. Secrets remain local and are never printed or added to Git.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

OFFICIAL = Path(__file__).resolve().parents[1]
PARENT = OFFICIAL.parent
ARCHIVE = PARENT / "RoamSync-archive"
EXCLUDED_ROOTS = {OFFICIAL.name.casefold(), ARCHIVE.name.casefold(), "roamsync-deployment-backups"}
REBUILDABLE = {"node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
               ".ruff_cache", ".pnpm-store", ".next", "dist", ".git", "build", ".gradle"}
TEXT = {".py", ".tsx", ".ts", ".css", ".md", ".json", ".yaml", ".yml", ".txt", ".toml", ".ps1", ".sql"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(OFFICIAL), *args], stderr=subprocess.PIPE)


def validate_target(path):
    absolute = path.resolve(strict=True)
    if (absolute.parent != PARENT.resolve() or not absolute.name.startswith("RoamSync-")
            or absolute.name.casefold() in EXCLUDED_ROOTS or path.is_symlink()
            or (path / ".git").exists()):
        raise RuntimeError(f"Refusing non-retired/registered target: {path.name}")
    return absolute


def files(root):
    for directory, names, names_files in os.walk(root, followlinks=False):
        names[:] = sorted(n for n in names if n not in REBUILDABLE)
        for name in sorted(names_files):
            path = Path(directory) / name
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise RuntimeError(f"Refusing external file link in {root.name}")
            yield path


def digest(path):
    sha, blob = hashlib.sha256(), hashlib.sha1()
    size = path.stat().st_size
    blob.update(f"blob {size}\0".encode())
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
            blob.update(chunk)
    return sha.hexdigest(), blob.hexdigest(), size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retire", action="store_true")
    args = parser.parse_args()
    if OFFICIAL.resolve() != Path("E:/Study/RoamSync").resolve():
        raise RuntimeError("Must run from the official source")
    roots = [validate_target(p) for p in sorted(PARENT.glob("RoamSync-*"))
             if p.is_dir() and p.name.casefold() not in EXCLUDED_ROOTS]
    known = {line.split(b" ", 1)[0].decode() for line in git("rev-list", "--objects", "--all").splitlines()}
    if args.retire:
        ARCHIVE.mkdir(exist_ok=True)
        (ARCHIVE / "objects").mkdir(exist_ok=True)
        (ARCHIVE / "manifests").mkdir(exist_ok=True)
        bundle = ARCHIVE / "history.bundle"
        if not bundle.exists():
            git("bundle", "create", str(bundle), "--all")
        git("bundle", "verify", str(bundle))
        # Recovery must cover every object used below, including refs added since
        # a previous retirement. Refuse an old bundle rather than silently drop data.
        bundle_refs = {line.split()[0].decode() for line in git("bundle", "list-heads", str(bundle)).splitlines()}
        old_known = {line.split(b" ", 1)[0].decode() for line in
                     git("rev-list", "--objects", *sorted(bundle_refs)).splitlines()}
        known &= old_known
    totals = {"directories": len(roots), "files": 0, "bytes": 0, "unique_files": 0, "retired": []}
    for root in roots:
        manifest = {"root": str(root), "git_bundle": "../history.bundle", "files": {},
                    "excluded_rebuildable_directories": sorted(REBUILDABLE), "retired": False}
        for path in files(root):
            sha, blob, size = digest(path)
            normalized = False
            if blob not in known and size < 8 * 1024 * 1024 and path.suffix.lower() in TEXT:
                raw = path.read_bytes().replace(b"\r\n", b"\n")
                candidate = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
                if candidate in known:
                    blob, normalized = candidate, True
            item = {"sha256": sha, "size": size}
            if blob in known:
                item.update(git_blob=blob, normalized_lf=normalized)
            else:
                totals["unique_files"] += 1
                item["object"] = f"objects/{sha}.gz"
                if args.retire:
                    target = ARCHIVE / item["object"]
                    if not target.exists():
                        temporary = target.with_suffix(".tmp")
                        with path.open("rb") as source, gzip.open(temporary, "wb", compresslevel=6) as output:
                            shutil.copyfileobj(source, output)
                        temporary.replace(target)
                    check = hashlib.sha256()
                    with gzip.open(target, "rb") as source:
                        for chunk in iter(lambda: source.read(1024 * 1024), b""):
                            check.update(chunk)
                    if check.hexdigest() != sha:
                        raise RuntimeError("Archive object verification failed")
            manifest["files"][path.relative_to(root).as_posix()] = item
            totals["files"] += 1
            totals["bytes"] += size
        print(json.dumps({"directory": root.name, "files": len(manifest["files"]), "retire": args.retire}), flush=True)
        if args.retire:
            destination = ARCHIVE / "manifests" / (root.name + ".json")
            destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            # No recursive removal before absolute path and unchanged file set
            # have both been checked. Cache contents are explicitly disposable.
            current = {p.relative_to(root).as_posix(): digest(p)[0] for p in files(root)}
            if current != {name: item["sha256"] for name, item in manifest["files"].items()}:
                raise RuntimeError("Source changed during archival; nothing removed")
            shutil.rmtree(validate_target(root))
            manifest["retired"] = True
            destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            totals["retired"].append(root.name)
    print(json.dumps(totals, ensure_ascii=False), flush=True)
    if args.retire:
        (ARCHIVE / "retirement.json").write_text(json.dumps(totals, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
