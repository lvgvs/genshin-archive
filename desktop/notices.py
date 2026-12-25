"""Write THIRD-PARTY-NOTICES.txt: the license of every Python package bundled into the desktop build.

    python desktop/notices.py build/THIRD-PARTY-NOTICES.txt

Run in the build environment, before PyInstaller. Lists genshin-archive's runtime dependencies (and
pywebview's, where installed), following the dependency tree; build tools and dev extras are not included.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOTS = ("genshin-archive", "pywebview")
LICENSE_NAMES = ("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_tree() -> list[metadata.Distribution]:
    seen: dict[str, metadata.Distribution] = {}
    walked: dict[str, set[str]] = {}  # extras already followed per package (uvicorn vs uvicorn[standard])
    todo = [(root, set()) for root in ROOTS]
    while todo:
        name, extras = todo.pop()
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        key = norm(dist.metadata["Name"])
        wanted = {""} | extras
        if key in walked and wanted <= walked[key]:
            continue
        walked[key] = walked.get(key, set()) | wanted
        seen[key] = dist
        for line in dist.requires or []:
            req = Requirement(line)
            if req.marker and not any(req.marker.evaluate({"extra": e}) for e in wanted):
                continue
            todo.append((req.name, set(req.extras)))
    seen.pop("genshin-archive", None)
    return [seen[k] for k in sorted(seen)]


def license_texts(dist: metadata.Distribution) -> list[str]:
    texts = []
    for file in dist.files or []:
        if ".dist-info" in str(file) and Path(str(file)).name.upper().startswith(LICENSE_NAMES):
            try:
                texts.append(Path(dist.locate_file(file)).read_text(encoding="utf-8", errors="replace").strip())
            except OSError:
                pass
    return texts


def main(out: Path) -> None:
    parts = ["Genshin Archive Desktop includes the following software.\n"
             "Python itself is covered by the PSF License: https://docs.python.org/3/license.html\n"
             "The Linux build also includes Tcl/Tk: https://www.tcl-lang.org/software/tcltk/license.html\n"]
    for dist in runtime_tree():
        meta = dist.metadata
        lic = (meta.get("License-Expression") or meta.get("License") or "").strip()
        header = f"{meta['Name']} {dist.version}" + (f" ({lic.splitlines()[0]})" if lic else "")
        urls = [u.split(",", 1)[-1].strip() for u in meta.get_all("Project-URL") or []]
        home = meta.get("Home-page") or (urls[0] if urls else "")
        body = "\n\n".join(license_texts(dist)) or "(no license file in the package; see the project page)"
        parts.append(f"{'=' * 78}\n{header}\n{home}\n{'-' * 78}\n{body}\n")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"{out}: {len(parts) - 1} packages")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
