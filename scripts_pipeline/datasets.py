"""Fetch, verify and package the AEGIS training datasets.

The datasets are not stored in git. datasets/registry.json lists each raw
dataset (where it came from, its licence, and optionally a mirror archive), and
datasets/manifests/<id>.csv.gz lists every file with its size and SHA-256.
Derived folders (bloodstain_dataset, ballistics_ready, ballistics_split) are
rebuilt by the pipeline scripts and are never hosted.

    python scripts_pipeline/datasets.py status                 # what is present locally
    python scripts_pipeline/datasets.py verify --hash damage   # check files against the manifest
    python scripts_pipeline/datasets.py fetch damage toolmarks # download a mirror archive, verify, extract
    python scripts_pipeline/datasets.py fetch --from-git       # restore from git history (Git LFS)
    python scripts_pipeline/datasets.py package --out dist/    # build archives to upload to a mirror

Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REGISTRY = os.path.join(REPO, "datasets", "registry.json")
LFS_PREFIX = b"version https://git-lfs"
CHUNK = 1 << 20


class DatasetError(Exception):
    pass


# ── registry & manifests ──────────────────────────────────────────

def load_registry(path=DEFAULT_REGISTRY):
    with open(path) as f:
        reg = json.load(f)
    reg["_path"] = os.path.abspath(path)
    reg["_dir"] = os.path.dirname(reg["_path"])
    return reg


def save_registry(reg):
    clean = {k: v for k, v in reg.items() if not k.startswith("_")}
    with open(reg["_path"], "w") as f:
        json.dump(clean, f, indent=2)
        f.write("\n")


def select(reg, ids):
    known = {d["id"]: d for d in reg["datasets"]}
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise DatasetError(f"unknown dataset(s): {', '.join(unknown)}. Known: {', '.join(known)}")
    return [known[i] for i in ids] if ids else list(reg["datasets"])


def manifest_path(reg, ds):
    return os.path.join(reg["_dir"], "manifests", f"{ds['id']}.csv.gz")


def read_manifest(reg, ds):
    with gzip.open(manifest_path(reg, ds), "rt", newline="") as f:
        return [(r["path"], int(r["size"]), r["sha256"]) for r in csv.DictReader(f)]


def write_manifest(reg, ds, rows):
    os.makedirs(os.path.dirname(manifest_path(reg, ds)), exist_ok=True)
    # mtime=0 keeps the .gz byte-identical when the content is unchanged
    with open(manifest_path(reg, ds), "wb") as raw, \
         gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, \
         io.TextIOWrapper(gz, newline="") as f:
        f.write("path,size,sha256\n")
        for p, s, h in sorted(rows):
            f.write(f"{p},{s},{h}\n")


# ── local checks ──────────────────────────────────────────────────

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def is_lfs_pointer(path, size):
    if size > 1024:
        return False
    with open(path, "rb") as f:
        return f.read(len(LFS_PREFIX)) == LFS_PREFIX


def check_dataset(reg, ds, root, full_hash=False):
    """Compare files on disk with the manifest. Returns a dict of problem lists."""
    expected = read_manifest(reg, ds)
    report = {"expected": len(expected), "ok": 0, "missing": [], "lfs_pointer": [],
              "size_mismatch": [], "hash_mismatch": [], "extra": []}
    for rel, size, digest in expected:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            report["missing"].append(rel)
            continue
        actual = os.path.getsize(path)
        if actual != size:
            (report["lfs_pointer"] if is_lfs_pointer(path, actual) else report["size_mismatch"]).append(rel)
            continue
        if full_hash and sha256_file(path) != digest:
            report["hash_mismatch"].append(rel)
            continue
        report["ok"] += 1
    listed = {rel for rel, _, _ in expected}
    base = os.path.join(root, ds["path"])
    for dirpath, _, files in os.walk(base):
        for name in files:
            rel = os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/")
            if rel not in listed:
                report["extra"].append(rel)
    return report


def problems(report):
    return sum(len(report[k]) for k in ("missing", "lfs_pointer", "size_mismatch", "hash_mismatch"))


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


# ── archives ──────────────────────────────────────────────────────

def package(reg, ds, root, out_dir, url_prefix=None):
    """Write <id>.tar.gz of exactly the manifest's files and record it as the mirror."""
    rows = read_manifest(reg, ds)
    report = check_dataset(reg, ds, root, full_hash=True)
    if problems(report):
        raise DatasetError(f"{ds['id']}: local copy does not match its manifest "
                           f"({len(report['missing'])} missing, {len(report['lfs_pointer'])} LFS pointers, "
                           f"{len(report['size_mismatch']) + len(report['hash_mismatch'])} changed). "
                           "Run `git lfs pull` or fetch it first.")
    os.makedirs(out_dir, exist_ok=True)
    name = f"{ds['id']}.tar.gz"
    out = os.path.join(out_dir, name)
    # Reproducible: sorted members, fixed metadata.
    with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as gz, \
         tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for rel, size, _ in sorted(rows):
            info = tarfile.TarInfo(rel)
            info.size, info.mtime, info.mode = size, 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            with open(os.path.join(root, rel), "rb") as f:
                tar.addfile(info, f)
    digest = sha256_file(out)
    prev = ds.get("mirror") or {}
    if url_prefix:
        url = url_prefix.rstrip("/") + "/" + name
    else:  # keep an existing URL only if it still points at an identical archive
        url = prev.get("url") if prev.get("sha256") == digest else None
    ds["mirror"] = {"url": url, "archive": name, "sha256": digest, "bytes": os.path.getsize(out)}
    return out


def safe_extract(archive, ds, root, expected_paths):
    """Extract only regular files inside the dataset's own folder that the manifest lists."""
    prefix = ds["path"].rstrip("/") + "/"
    root_real = os.path.realpath(root)
    written = 0
    with tarfile.open(archive, "r:*") as tar:
        for m in tar:
            name = m.name
            if m.isdir():
                continue
            if not m.isfile():
                raise DatasetError(f"refusing non-regular archive member: {name}")
            if name.startswith("/") or ".." in name.split("/") or not name.startswith(prefix):
                raise DatasetError(f"refusing archive member outside {prefix}: {name}")
            if name not in expected_paths:
                raise DatasetError(f"archive member not in the manifest: {name}")
            dest = os.path.realpath(os.path.join(root, name))
            if not dest.startswith(root_real + os.sep):
                raise DatasetError(f"refusing archive member outside the data root: {name}")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = tar.extractfile(m)
            with open(dest + ".part", "wb") as f:
                shutil.copyfileobj(src, f, CHUNK)
            os.replace(dest + ".part", dest)
            written += 1
    return written


def download(url, dest, expected_bytes=None):
    """Stream url to dest, resuming a previous partial download."""
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    req = urllib.request.Request(url, headers={"User-Agent": "aegis-datasets/1"})
    # Private mirrors: send AEGIS_DATA_TOKEN only to the host it is meant for, and
    # never on to wherever that host redirects (unredirected header).
    token = os.environ.get("AEGIS_DATA_TOKEN")
    token_host = os.environ.get("AEGIS_DATA_TOKEN_HOST", "huggingface.co")
    if token and urllib.parse.urlsplit(url).hostname == token_host:
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    if have:
        req.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(req, timeout=60) as resp:
        if have and resp.status != 206:
            have = 0  # server ignored the range; start over
        mode = "ab" if have else "wb"
        total = expected_bytes or (have + int(resp.headers.get("Content-Length") or 0)) or None
        done = have
        with open(part, mode) as f:
            for chunk in iter(lambda: resp.read(CHUNK), b""):
                f.write(chunk)
                done += len(chunk)
                if total and sys.stderr.isatty():
                    print(f"\r  {human(done)} / {human(total)}", end="", file=sys.stderr)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    os.replace(part, dest)


def fetch_mirror(reg, ds, root, cache_dir):
    mirror = ds.get("mirror") or {}
    if not mirror.get("url") or not mirror.get("sha256"):
        raise DatasetError(f"{ds['id']}: no mirror configured")
    os.makedirs(cache_dir, exist_ok=True)
    archive = os.path.join(cache_dir, mirror.get("archive") or f"{ds['id']}.tar.gz")
    if not (os.path.exists(archive) and sha256_file(archive) == mirror["sha256"]):
        print(f"  downloading {mirror['url']}")
        download(mirror["url"], archive, mirror.get("bytes"))
    digest = sha256_file(archive)
    if digest != mirror["sha256"]:
        os.remove(archive)
        raise DatasetError(f"{ds['id']}: archive SHA-256 {digest} does not match the registry "
                           f"({mirror['sha256']}). Deleted it; nothing was extracted.")
    expected = {rel for rel, _, _ in read_manifest(reg, ds)}
    n = safe_extract(archive, ds, root, expected)
    print(f"  extracted {n} files")


def fetch_from_git(reg, ds, root, repo, remote="origin"):
    """Restore a dataset from the git_fallback commit without touching the git index.

    Ordinary files come from `git restore --worktree`; Git LFS files are copied
    straight from the local LFS object store after `git lfs fetch`, so this works
    even where LFS smudging is disabled.
    """
    commit = reg["git_fallback"]["commit"]
    path = f"{reg['root']}/{ds['path']}"
    try:
        subprocess.run(["git", "lfs", "fetch", remote, commit, "--include", f"{path}/**"], cwd=repo, check=False)
    except FileNotFoundError:
        raise DatasetError("git is not installed")
    subprocess.run(["git", "restore", f"--source={commit}", "--worktree", "--", path], cwd=repo, check=True)
    git_dir = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=repo, check=True,
                             capture_output=True, text=True).stdout.strip()
    copied = materialize_lfs(reg, ds, root, os.path.join(repo, git_dir, "lfs", "objects"))
    if copied:
        print(f"  copied {copied} files from the local LFS store")


def materialize_lfs(reg, ds, root, store):
    """Replace missing files and LFS pointer files with their content from an LFS object store."""
    copied = 0
    for rel, size, digest in read_manifest(reg, ds):
        dest = os.path.join(root, rel)
        if os.path.isfile(dest) and os.path.getsize(dest) == size:
            continue
        obj = os.path.join(store, digest[:2], digest[2:4], digest)
        if os.path.isfile(obj) and os.path.getsize(obj) == size:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(obj, dest + ".part")
            os.replace(dest + ".part", dest)
            copied += 1
    return copied


# ── CLI ───────────────────────────────────────────────────────────

def cmd_status(reg, args):
    root = args.root
    print(f"{'dataset':<12} {'files':>14} {'size':>9}  state")
    for ds in select(reg, args.ids):
        rows = read_manifest(reg, ds)
        r = check_dataset(reg, ds, root)
        size = sum(s for _, s, _ in rows)
        if r["ok"] == r["expected"]:
            state = "present"
        elif r["lfs_pointer"] and not r["missing"]:
            state = f"{len(r['lfs_pointer'])} files are Git LFS pointers — run `git lfs pull` or fetch"
        elif r["ok"] == 0:
            state = "absent" + (" — mirror available" if (ds.get("mirror") or {}).get("url") else "")
        else:
            state = f"partial: {len(r['missing'])} missing, {len(r['lfs_pointer'])} pointers, {len(r['size_mismatch'])} changed"
        print(f"{ds['id']:<12} {r['ok']:>6}/{r['expected']:<7} {human(size):>9}  {state}")
    for d in reg.get("derived", []):
        present = os.path.isdir(os.path.join(root, d["path"]))
        print(f"{'(derived)':<12} {d['path']:<24} {'built' if present else 'not built'} — {d['built_by']}")
    return 0


def cmd_verify(reg, args):
    bad = 0
    for ds in select(reg, args.ids):
        r = check_dataset(reg, ds, args.root, full_hash=args.hash)
        n = problems(r)
        bad += n
        mode = "size+SHA-256" if args.hash else "size"
        print(f"{ds['id']}: {r['ok']}/{r['expected']} OK ({mode})"
              + (f", {len(r['extra'])} extra files" if r["extra"] else ""))
        for key in ("missing", "lfs_pointer", "size_mismatch", "hash_mismatch"):
            for rel in r[key][:5]:
                print(f"  {key}: {rel}")
            if len(r[key]) > 5:
                print(f"  … and {len(r[key]) - 5} more {key}")
    return 1 if bad else 0


def cmd_fetch(reg, args):
    failed = []
    for ds in select(reg, args.ids):
        if not args.force and check_dataset(reg, ds, args.root)["ok"] == len(read_manifest(reg, ds)):
            print(f"{ds['id']}: already present")
            continue
        print(f"{ds['id']}:")
        try:
            if args.from_git:
                fetch_from_git(reg, ds, args.root, REPO, args.remote)
            elif (ds.get("mirror") or {}).get("url"):
                fetch_mirror(reg, ds, args.root, args.cache)
            else:
                src = ds.get("source") or {}
                print(f"  no mirror configured. Get it from the original source and place it under "
                      f"{reg['root']}/{ds['path']}/:\n    {src.get('url') or 'origin unknown'}"
                      + (f"\n    kaggle datasets download -d {src['kaggle']}" if src.get("kaggle") else "")
                      + "\n  or restore it from git history with --from-git.")
                failed.append(ds["id"])
                continue
            r = check_dataset(reg, ds, args.root, full_hash=True)
            if problems(r):
                failed.append(ds["id"])
                print(f"  verification failed: {problems(r)} problem(s); run `verify --hash {ds['id']}`")
            else:
                print(f"  verified {r['ok']} files (SHA-256)")
        except (DatasetError, subprocess.CalledProcessError, OSError) as e:
            failed.append(ds["id"])
            print(f"  failed: {e}")
    return 1 if failed else 0


def cmd_package(reg, args):
    for ds in select(reg, args.ids):
        print(f"{ds['id']}: packaging…")
        out = package(reg, ds, args.root, args.out, args.url_prefix)
        print(f"  {out}  {human(ds['mirror']['bytes'])}  sha256 {ds['mirror']['sha256']}")
    save_registry(reg)
    print(f"\nUpdated {os.path.relpath(reg['_path'])}. Upload the archives, then set each mirror.url "
          "(or re-run with --url-prefix) and commit the registry.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--registry", default=DEFAULT_REGISTRY)
    ap.add_argument("--root", default=None, help="data folder (default: <repo>/aegis_data)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("status", help="show which datasets are present")
    p.add_argument("ids", nargs="*")
    p = sub.add_parser("verify", help="check local files against the manifests")
    p.add_argument("ids", nargs="*")
    p.add_argument("--hash", action="store_true", help="also check SHA-256 (slow), not just sizes")
    p = sub.add_parser("fetch", help="download and verify datasets")
    p.add_argument("ids", nargs="*")
    p.add_argument("--from-git", action="store_true", help="restore from the git_fallback commit via Git LFS")
    p.add_argument("--remote", default="origin", help="git remote to fetch LFS objects from (with --from-git)")
    p.add_argument("--cache", default=None, help="where to keep downloaded archives")
    p.add_argument("--force", action="store_true", help="fetch even if already present")
    p = sub.add_parser("package", help="build mirror archives from a verified local copy")
    p.add_argument("ids", nargs="*")
    p.add_argument("--out", required=True)
    p.add_argument("--url-prefix", default=None, help="base URL the archives will be uploaded to")

    args = ap.parse_args(argv)
    reg = load_registry(args.registry)
    args.root = os.path.abspath(args.root or os.path.join(REPO, reg["root"]))
    if getattr(args, "cache", None) is None and args.cmd == "fetch":
        args.cache = os.path.join(args.root, ".downloads")
    try:
        return {"status": cmd_status, "verify": cmd_verify, "fetch": cmd_fetch, "package": cmd_package}[args.cmd](reg, args)
    except DatasetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
