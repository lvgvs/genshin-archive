# PyInstaller build of Genshin Archive Desktop.  Run from the repository root:
#   pyinstaller desktop/genshin-archive.spec
# Windows: one .exe.  macOS: "Genshin Archive.app".  Linux: a folder that build_appimage.sh turns into an AppImage.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

HERE = Path(SPECPATH)  # noqa: F821 (set by PyInstaller)
sys.path.insert(0, str(HERE.parent / "src"))
from genshin_archive import __version__  # noqa: E402

datas, binaries, hidden = [], [], []
for package in ("genshin_archive", "genshin"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h
hidden += collect_submodules("uvicorn")
# Our license and the bundled packages' licenses (desktop/notices.py writes the second one first).
notices = HERE.parent / "build" / "THIRD-PARTY-NOTICES.txt"
if not notices.exists():
    raise SystemExit(f"{notices} is missing; run: python desktop/notices.py {notices}")
datas += [(str(HERE.parent / "LICENSE"), "."), (str(notices), ".")]

# Tk is only the Linux status window; the other platforms use pywebview. Pillow is only for the build (icon).
excludes = ["PIL"] + ([] if sys.platform.startswith("linux") else ["tkinter", "_tkinter"])

a = Analysis([str(HERE / "launch.py")], binaries=binaries, datas=datas, hiddenimports=hidden, excludes=excludes)
pyz = PYZ(a.pure)
icon = str(HERE.parent / "src" / "genshin_archive" / "desktop" / "icon.png")
name = "genshin-archive-desktop"

if sys.platform == "win32":
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name=name, console=False, icon=icon, upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False, icon=icon, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
    if sys.platform == "darwin":
        app = BUNDLE(coll, name="Genshin Archive.app", icon=icon, version=__version__,
                     bundle_identifier="io.github.lvgvs.genshin-archive",
                     info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0",
                                 "CFBundleShortVersionString": __version__})
