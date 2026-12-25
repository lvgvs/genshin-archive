"""CI check of the real updater on a built desktop app.

    python desktop/ci_update_test.py --app dist/<built app> --mode good|broken

Serves a fake "latest release" (99.0.0) from localhost and starts the built app headless against it.
good:   the release file is the same build; the old process must hand over and exit 0.
broken: the release file can't start; the app must roll back (original file back, version remembered
        as failed) and carry on.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from genshin_archive.desktop.update import asset_name


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zip_bundle(bundle: Path, out: Path) -> None:
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(bundle), str(out)], check=True)


def broken_asset(out: Path, work: Path) -> None:
    if sys.platform == "win32":
        out.write_bytes(os.urandom(4096))  # not a program: starting it fails
        return
    script = "#!/bin/sh\nexit 3\n"
    if sys.platform == "darwin":
        bundle = work / "broken" / "Genshin Archive.app"
        exe = bundle / "Contents" / "MacOS" / "genshin-archive-desktop"
        exe.parent.mkdir(parents=True)
        exe.write_text(script)
        exe.chmod(0o755)
        zip_bundle(bundle, out)
    else:
        out.write_text(script)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # the Windows console is cp1252
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--mode", choices=("good", "broken"), required=True)
    args = parser.parse_args()

    work = Path(tempfile.mkdtemp(prefix="ga-update-test-"))
    www = work / "www"
    www.mkdir()
    name = asset_name()
    assert name, "no desktop build for this platform"
    if args.app.is_dir():  # macOS .app
        target = work / args.app.name
        shutil.copytree(args.app, target, symlinks=True)
        run = target / "Contents" / "MacOS" / "genshin-archive-desktop"
        watched = run
    else:
        target = work / args.app.name
        shutil.copy2(args.app, target)
        run = watched = target
    before = sha256(watched)

    asset = www / name
    if args.mode == "good":
        zip_bundle(target, asset) if target.is_dir() else shutil.copy2(target, asset)
    else:
        broken_asset(asset, work)

    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(www)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    (www / "release.json").write_text(json.dumps({
        "tag_name": "v99.0.0", "html_url": f"{base}/notes",
        "assets": [{"name": name, "browser_download_url": f"{base}/{name}", "size": asset.stat().st_size,
                    "digest": f"sha256:{sha256(asset)}"}],
    }))

    data = work / "data"
    env = {**os.environ, "GA_UPDATE_URL": f"{base}/release.json", "GA_HEADLESS": "1", "GA_HEADLESS_SECONDS": "8",
           "GA_DESKTOP_DATA": str(data), "APPIMAGE_EXTRACT_AND_RUN": "1"}
    start = time.monotonic()
    code = subprocess.run([str(run)], env=env, timeout=300).returncode
    print(f"old process exited with {code} after {time.monotonic() - start:.0f}s")
    time.sleep(15)  # the new version (good mode) lingers 8 s headless, then exits
    logs = "".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(data.glob("desktop*.log")))
    print(logs[-4000:])
    state = json.loads((data / "desktop.json").read_text()) if (data / "desktop.json").exists() else {}

    ok = code == 0
    if args.mode == "good":
        ok &= "updated to 99.0.0" in logs and logs.count("starting (") >= 2
    else:
        ok &= "rolling back" in logs and "[notice] Update rolled back" in logs
        ok &= sha256(watched) == before and state.get("failed_version") == "99.0.0"
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
