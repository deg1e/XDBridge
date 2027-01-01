#!/usr/bin/env python3
"""XDBridge bootstrap: fetch the project archive WITHOUT git or curl.

Stage 1 only (fetch + verify + extract). It never runs the installer and
never executes downloaded code; stage 2 is the user reviewing and running
`bash install.sh` themselves. Uses only the Python standard library, so a
machine with python3 but no git/curl can still get the project:

    python3 bootstrap.py                 # download latest main archive
    python3 bootstrap.py --version v0.2.1
    python3 bootstrap.py --sha256 <hex>  # verify against a known checksum

Integrity: the archive SHA256 is always printed. With --sha256 it must
match exactly or nothing is extracted. A checksum fetched from the same
origin only detects corruption, not a compromised origin — compare the
printed hash with the GitHub Release notes through a second channel when
that matters. Extraction refuses absolute paths and `..` traversal.
"""
import argparse, hashlib, io, urllib.request, zipfile
from pathlib import Path

REPO = "deg1e/XDBridge"

def archive_url(version: str) -> str:
    if version == "main":
        return f"https://github.com/{REPO}/archive/refs/heads/main.zip"
    return f"https://github.com/{REPO}/archive/refs/tags/{version}.zip"

def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "xdbridge-bootstrap"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def safe_extract(data: bytes, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        for name in names:
            target = (root / name).resolve()
            if target != root and root not in target.parents:
                raise ValueError(f"archive entry escapes destination: {name}")
        z.extractall(root)
    tops = sorted({n.split("/")[0] for n in names if n.strip("/")})
    return root / tops[0] if len(tops) == 1 else root

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Fetch XDBridge without git/curl (stage 1: download+verify+extract only)")
    p.add_argument("--version", default="main", help="release tag (e.g. v0.2.1) or main")
    p.add_argument("--sha256", default=None, help="expected archive SHA256; mismatch aborts before extraction")
    p.add_argument("--dest", default=".", help="directory to extract into (default: current)")
    p.add_argument("--url", default=None, help="override archive URL (mirrors/testing)")
    a = p.parse_args(argv)
    url = a.url or archive_url(a.version)
    print(f"Downloading {url}")
    try:
        data = fetch(url)
    except Exception as e:
        print(f"Download failed: {e}\nCheck network/proxy, or download the ZIP in a browser "
              f"from https://github.com/{REPO} (Code -> Download ZIP, or Releases) and unzip it manually.")
        return 1
    digest = hashlib.sha256(data).hexdigest()
    print(f"Archive SHA256: {digest} ({len(data)} bytes)")
    if a.sha256 and digest.lower() != a.sha256.lower():
        print("SHA256 mismatch: refusing to extract. Re-download or verify the expected hash.")
        return 1
    try:
        out = safe_extract(data, Path(a.dest))
    except (ValueError, zipfile.BadZipFile) as e:
        print(f"Extraction refused: {e}")
        return 1
    print(f"Extracted to {out}")
    print("Stage 1 done. Nothing was executed. Stage 2 (review, then install):")
    print(f"  cd {out} && bash install.sh")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
