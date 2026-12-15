"""Build an offline x64 Windows installer on Linux or Windows with Python and NSIS 3."""

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
APP = BUILD / "windows"
VERSION = "3.13.16"
RUNTIME = f"python-{VERSION}-embed-amd64.zip"
RUNTIME_SHA256 = "97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def stage():
    archive = BUILD / RUNTIME
    BUILD.mkdir(exist_ok=True)
    if not archive.exists():
        urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{VERSION}/{RUNTIME}", archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != RUNTIME_SHA256:
        raise SystemExit(f"Python archive checksum mismatch. Remove {archive} and retry.")
    if APP.exists():
        shutil.rmtree(APP)
    with zipfile.ZipFile(archive) as runtime:
        runtime.extractall(APP)
    # Keep isolated mode and explicitly include only the bundled application and dependencies.
    (APP / "python313._pth").write_text("python313.zip\n.\npackages\nimport site\n", encoding="ascii")
    wheels = BUILD / "wheels"
    pip = [sys.executable, "-m", "pip"]
    # proxy_tools publishes a pure-Python source package only.
    run(*pip, "wheel", "--no-deps", "-w", str(wheels), "proxy_tools==0.1.0")
    run(
        *pip,
        "install",
        "--no-compile",
        "--no-deps",
        "--only-binary=:all:",
        "--platform=win_amd64",
        "--python-version=3.13",
        "--implementation=cp",
        "--abi=cp313",
        "--find-links",
        str(wheels),
        "--target",
        str(APP / "packages"),
        "-r",
        "packaging/windows-requirements.txt",
    )
    shutil.rmtree(APP / "packages" / "bin", ignore_errors=True)
    for path in (
        "tracker.py",
        "LICENSE",
        "README.md",
        "scripts/__init__.py",
        "scripts/generate_run_report.py",
    ):
        (APP / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, APP / path)
    # Never package a checkout wholesale. Exclude credentials, databases, generated files and logs.
    for path in (ROOT / "src").rglob("*"):
        if path.suffix not in (".py", ".json", ".html", ".css", ".js", ".ico"):
            continue
        target = APP / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    for required in (
        "pythonw.exe",
        "python313.dll",
        "_sqlite3.pyd",
        "packages/webview/lib/Microsoft.Web.WebView2.Core.dll",
        "packages/webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
        "packages/_cffi_backend.cp313-win_amd64.pyd",
        "src/desktop/ui/index.html",
        "src/desktop/ui/tracker.ico",
    ):
        if not (APP / required).is_file():
            raise SystemExit(f"Missing {required}")
    if os.name == "nt":
        run(
            APP / "python.exe",
            "-c",
            "import webview.platforms.winforms, src.desktop.service, src.pipelines.jobs, croniter",
        )


if __name__ == "__main__":
    stage()
    (ROOT / "dist").mkdir(exist_ok=True)
    run(os.environ.get("MAKENSIS", "makensis"), "packaging/installer.nsi")
