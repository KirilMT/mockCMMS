"""Build Portable Windows Distribution for mockCMMS.

This script creates a zero-installation, portable distribution package
that allows non-technical users to run mockCMMS on Windows without Python,
Git, or any technical setup required.

The build itself is **host-OS independent**: it assembles the Windows
distribution by downloading the official Windows Python *embeddable* package
and unpacking the Windows (``win_amd64``) wheels of every dependency into it
via ``pip install --target ... --platform win_amd64 --only-binary=:all:``.
Because pip only *unzips* prebuilt wheels (it never compiles or executes
anything), the produced artifact is byte-for-byte equivalent to one built
natively on Windows, yet the build runs on Linux, macOS, or Windows. This lets
CI build the portable distribution on a Linux self-hosted runner.

Usage:
    python scripts/build_portable.py [--version X.Y.Z]

Output:
    dist/mockCMMS-portable-v{VERSION}.zip

Requirements:
    - Python 3.10+ on the build host (any OS) with a modern pip
    - Internet connection (to fetch the embeddable package + wheels)
    - ~500MB free disk space
"""

import argparse
import http.client
import json
import os
import shutil
import ssl
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

# Configuration
PYTHON_VERSION = "3.12.1"
PYTHON_EMBED_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-embed-amd64.zip"
)

# The distribution always targets 64-bit Windows CPython. These drive pip's
# cross-platform wheel resolution so the build is independent of the host OS.
TARGET_PLATFORM = "win_amd64"
_PY_MAJOR_MINOR = ".".join(PYTHON_VERSION.split(".")[:2])  # e.g. "3.12"
_ABI_TAG = "cp" + _PY_MAJOR_MINOR.replace(".", "")  # e.g. "cp312"

# Directories
REPO_ROOT = Path(__file__).parent.parent
DIST_DIR = REPO_ROOT / "dist"

# Used only when the Release Please manifest cannot be read (e.g. a partial
# checkout). Real builds always resolve the version from the manifest below.
_FALLBACK_VERSION = "0.0.0"


def _detect_version() -> str:
    """Resolve the application version for this build.

    The root package version in ``.release-please-manifest.json`` is the single
    source of truth and is bumped automatically by Release Please on every
    release, so the portable build always matches the published tag without any
    manual edits here. Falls back to a placeholder when the manifest is missing
    or unreadable so local builds in a partial checkout still succeed.
    """
    manifest = REPO_ROOT / ".release-please-manifest.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _FALLBACK_VERSION
    version = data.get(".") if isinstance(data, dict) else None
    if isinstance(version, str) and version:
        return version
    return _FALLBACK_VERSION


APP_VERSION = _detect_version()

BUILD_DIR = DIST_DIR / f"mockCMMS-portable-v{APP_VERSION}"
PYTHON_DIR = BUILD_DIR / "python"
APP_DIR = BUILD_DIR / "app"


def print_step(message: str) -> None:
    """Print a formatted step message."""
    print(f"\n{'='*60}")
    print(f"🔧 {message}")
    print(f"{'='*60}\n")


def _secure_download(url: str, dest: Path) -> None:
    """Download a file over HTTPS only.

    Uses http.client.HTTPSConnection which inherently restricts to HTTPS —
    file://
    and other schemes are impossible (prevents B310).
    Follows up to 5 redirects.
    """
    context = ssl.create_default_context()
    for _ in range(5):
        parsed = urlparse(url)
        if parsed.scheme != "https":
            raise ValueError(f"Only HTTPS URLs are allowed, got: {url}")
        conn = http.client.HTTPSConnection(
            parsed.hostname or "", port=parsed.port, timeout=120, context=context
        )
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        conn.request("GET", path, headers={"User-Agent": "mockCMMS-build/1.0"})
        resp = conn.getresponse()
        if resp.status in (301, 302, 303, 307, 308):
            url = resp.getheader("Location", "")
            conn.close()
            continue
        if resp.status != 200:
            conn.close()
            raise RuntimeError(f"Download failed: HTTP {resp.status} from {url}")
        dest.write_bytes(resp.read())
        conn.close()
        return
    raise RuntimeError(f"Too many redirects downloading {url}")


def download_python_embeddable() -> None:
    """Download Python embeddable package."""
    print_step("Downloading Python Embeddable Package")

    zip_path = DIST_DIR / f"python-{PYTHON_VERSION}-embed-amd64.zip"

    if zip_path.exists():
        print(f"✅ Python embeddable already downloaded: {zip_path}")
        return

    print(f"📥 Downloading from: {PYTHON_EMBED_URL}")
    print(f"   Destination: {zip_path}")

    _secure_download(PYTHON_EMBED_URL, zip_path)
    print(f"✅ Download complete ({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")


def extract_python_embeddable() -> None:
    """Extract Python embeddable package."""
    print_step("Extracting Python Package")

    zip_path = DIST_DIR / f"python-{PYTHON_VERSION}-embed-amd64.zip"
    PYTHON_DIR.mkdir(parents=True, exist_ok=True)

    print(f"📦 Extracting to: {PYTHON_DIR}")
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(PYTHON_DIR)

    print("✅ Python extracted successfully")


def enable_site_packages() -> None:
    """Configure the embeddable interpreter to load bundled dependencies.

    The Windows embeddable distribution ships a ``pythonXYZ._pth`` file that
    fully governs ``sys.path`` and, by default, disables ``site`` and the
    ``Lib\\site-packages`` directory. Rewrite it so the dependencies we unpack
    into ``Lib\\site-packages`` are importable at runtime, exactly as a normal
    Windows install would resolve them.

    The function merges the required entries into whatever the embeddable ships
    (preserving the stdlib zip and ``.``) and is idempotent, so it can never
    duplicate lines or drop the standard library from the path. If the ``._pth``
    file is missing (an unexpected layout), it is recreated from scratch so the
    build still produces a working interpreter.
    """
    print_step("Configuring Embeddable Python Path")

    tag = PYTHON_VERSION.replace(".", "")[:3]  # e.g. "312"
    pth_file = PYTHON_DIR / f"python{tag}._pth"
    if not pth_file.exists():
        # Be robust to future embeddable layouts: use any shipped *._pth.
        candidates = sorted(PYTHON_DIR.glob("python*._pth"))
        if candidates:
            pth_file = candidates[0]

    # The four entries the runtime needs: stdlib zip, the app dir ("."), the
    # bundled dependencies, and site processing (for packages that ship .pth
    # files / namespace packages).
    required = [f"python{tag}.zip", ".", "Lib\\site-packages", "import site"]

    existing: list[str] = []
    if pth_file.exists():
        for line in pth_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            # Drop blanks and comments (including the default "#import site").
            if not stripped or stripped.startswith("#"):
                continue
            existing.append(stripped)
        print(f"✏️  Updating {pth_file.name} to enable site-packages")
    else:
        print(f"⚠️  Warning: ._pth file not found in {PYTHON_DIR}; recreating it")

    merged = list(existing)
    for entry in required:
        if entry not in merged:
            merged.append(entry)

    pth_file.write_text("\n".join(merged) + "\n", encoding="utf-8")
    print("✅ site-packages enabled")


def _verify_site_packages(site_packages: Path) -> None:
    """Fail loudly if no packages landed in the embeddable site-packages.

    Catches the silent-empty-install failure mode (e.g. a requirement with no
    Windows wheel under ``--only-binary``) before a broken artifact is shipped.
    """
    dist_infos = list(site_packages.glob("*.dist-info"))
    if not dist_infos:
        raise RuntimeError(
            f"No packages were installed into {site_packages}. Ensure every "
            f"requirement publishes a {TARGET_PLATFORM} {_ABI_TAG} wheel."
        )
    print(f"✅ {len(dist_infos)} distributions installed into site-packages")


def install_dependencies() -> None:
    """Install all runtime dependencies as Windows wheels into the embeddable.

    Uses the *build host's* pip to resolve and unpack ``win_amd64`` wheels into
    the embeddable's ``Lib\\site-packages`` via ``--target``. With ``--platform``
    + ``--only-binary=:all:`` pip downloads prebuilt wheels and only unzips them
    (no compilation, no code execution), so the result matches a native Windows
    install while remaining host-OS independent. ``pip``/``setuptools``/``wheel``
    are bundled too, mirroring the historical get-pip based build.
    """
    print_step(f"Installing Dependencies ({TARGET_PLATFORM} wheels)")

    requirements_file = REPO_ROOT / "requirements.txt"
    site_packages = PYTHON_DIR / "Lib" / "site-packages"
    site_packages.mkdir(parents=True, exist_ok=True)

    print(f"📦 Source: {requirements_file} (production only)")
    print(f"🎯 Target: {site_packages}")
    print(f"🧩 Wheels: platform={TARGET_PLATFORM}, abi={_ABI_TAG}")
    print("📥 Downloading and unpacking wheels (this may take 1-2 minutes)...")

    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--no-cache-dir",
        "--target",
        str(site_packages),
        "--platform",
        TARGET_PLATFORM,
        "--python-version",
        _PY_MAJOR_MINOR,
        "--implementation",
        "cp",
        "--abi",
        _ABI_TAG,
        "--only-binary=:all:",
        # Windows compiles its own .pyc on first run; skip host compilation to
        # avoid any cross-version bytecode mismatch.
        "--no-compile",
        "--upgrade",
        # Bundle the packaging trio for parity with the old get-pip build; some
        # libraries still import pkg_resources at runtime. These are pure-Python
        # (none-any) wheels and install cleanly under the Windows target.
        "pip",
        "setuptools",
        "wheel",
        "-r",
        str(requirements_file),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(result.stdout)
        if result.stderr:
            print(f"⚠️  Errors:\n{result.stderr}")
        raise RuntimeError(
            "Failed to install Windows dependencies. Ensure every pinned "
            f"requirement publishes a {TARGET_PLATFORM} {_ABI_TAG} wheel."
        )

    _verify_site_packages(site_packages)
    print("✅ Dependencies installed successfully")


def copy_application() -> None:
    """Copy the application code and resources."""
    print_step("Copying Application Files")

    APP_DIR.mkdir(parents=True, exist_ok=True)

    # Directories to copy
    dirs_to_copy = [
        "src",
        "apps",
        "test_data",
        "config",
        "static",
        "templates",
    ]

    for dir_name in dirs_to_copy:
        src = REPO_ROOT / dir_name
        dst = APP_DIR / dir_name
        if src.exists():
            print(f"📂 Copying: {dir_name}/")
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(
                src,
                dst,
                ignore=shutil.ignore_patterns(
                    "__pycache__",
                    "*.pyc",
                    ".pytest_cache",
                    ".venv",
                    "node_modules",
                    "*.db",
                    "*.db-journal",
                ),
            )

    # Copy essential files
    files_to_copy = [
        "run.py",
        ".env.example",
        "LICENSE",
    ]

    for file_name in files_to_copy:
        src = REPO_ROOT / file_name
        dst = APP_DIR / file_name
        if src.exists():
            print(f"📄 Copying: {file_name}")
            shutil.copy2(src, dst)

    print("✅ Application files copied successfully")


def create_env_file() -> None:
    """Create a pre-configured .env file."""
    print_step("Creating Environment Configuration")

    env_content = f"""# mockCMMS Portable Distribution v{APP_VERSION}
# Auto-generated configuration

FLASK_APP=run.py
FLASK_ENV=production
SECRET_KEY=portable-demo-key-change-in-production

# Portable Distribution Flag (disables setup checks)
PORTABLE_DISTRIBUTION=true

# Database
DATABASE_URI=sqlite:///instance/mockcmms.db

# Modular Apps
PLANNING_ENABLED=True
REPORTING_ENABLED=True

# Data Source
DATA_SOURCE=api

# Seeding
AUTO_SEED_DATABASE=True

# Server
HOST=127.0.0.1
PORT=5000
"""

    env_path = APP_DIR / ".env"
    env_path.write_text(env_content, encoding="utf-8")
    print(f"✅ Created: {env_path.name}")


def seed_databases() -> None:
    """Pre-seed all databases with test data."""
    print_step("Seeding Databases")

    python_exe = PYTHON_DIR / "python.exe"
    seed_script = APP_DIR / "src" / "services" / "db_seeding.py"

    if not seed_script.exists():
        print(f"⚠️  Seed script not found: {seed_script}")
        print("   Databases will be seeded on first run")
        return

    print("🌱 Running seed script...")

    # Set PYTHONPATH to include app directory
    env = os.environ.copy()
    env["PYTHONPATH"] = str(APP_DIR)

    try:
        subprocess.run(
            [str(python_exe), str(seed_script)], cwd=APP_DIR, env=env, check=True
        )
        print("✅ Databases seeded successfully")
    except subprocess.CalledProcessError:
        print("⚠️  Seeding failed - databases will be created on first run")


def create_launcher_scripts() -> None:
    """Create batch launcher scripts.

    The launcher is UTF-8 (no BOM) with ``chcp 65001`` so the emoji render
    correctly, and it is written with **explicit CRLF** line endings.

    Root cause of the historical "garbled batch" bug: cmd.exe parses a ``.bat``
    file by seeking through it using byte offsets, and on a **LF-only** file that
    contains multibyte UTF-8 characters that pointer desyncs, so cmd resumes
    mid-line on later commands and drops their leading characters (``echo`` ->
    ``ho``, ``PYTHONPATH`` -> ``THONPATH``). The same emoji worked for years
    while builds ran on Windows because ``Path.write_text`` translated newlines
    to CRLF there; moving the build to a Linux CI runner started emitting bare
    LF and triggered the bug. Forcing CRLF here makes the output correct
    regardless of the build host OS. A UTF-8 BOM is intentionally NOT written
    because it would corrupt the first command line (``@echo off``).
    """
    print_step("Creating Launcher Scripts")

    # START script
    start_script = BUILD_DIR / "START_mockCMMS.bat"
    start_content = f"""@echo off
chcp 65001 > nul
REM mockCMMS Portable Distribution v{APP_VERSION}
REM Auto-generated launcher script
title mockCMMS - Maintenance Management System

echo ========================================================
echo 🧰 mockCMMS - Maintenance Management System
echo 📦 Version {APP_VERSION}
echo ========================================================
echo.
echo 🔑 Login credentials:
echo    Username: admin
echo    Password: admin123
echo ========================================================
echo.

cd /d "%~dp0\\app"
set PYTHONPATH=%~dp0\\app
set PORTABLE_DISTRIBUTION=true
"%~dp0\\python\\python.exe" run.py

echo.
echo ⏹️  Server terminated.
echo 🚪 Press any key to close this window.
pause > nul
"""
    # Force CRLF and UTF-8 (no BOM) regardless of the build host OS so cmd.exe
    # parses the multibyte (emoji) lines without desyncing its file pointer.
    # Normalise to LF first so the result is exact CRLF even if this source file
    # is ever checked out with CRLF endings (git autocrlf), never "\r\r\n".
    crlf_content = start_content.replace("\r\n", "\n").replace("\n", "\r\n")
    start_script.write_bytes(crlf_content.encode("utf-8"))
    print(f"✅ Created: {start_script.name}")


def create_readme() -> None:
    """Create user-facing README."""
    print_step("Creating User Documentation")

    readme_content = f"""
mockCMMS Portable Distribution v{APP_VERSION}
===========================================

QUICK START (30 seconds):
--------------------------
1. Extract this ZIP file to any location (Desktop, USB drive, etc.)
2. Double-click "START_mockCMMS.bat"
3. Your browser will open automatically to the login page
4. Login with:
   - Username: admin
   - Password: admin123

STOPPING THE APPLICATION:
--------------------------
- Press Ctrl+C in the command window, or
- Simply close the command window

SYSTEM REQUIREMENTS:
--------------------
- Windows 10 or Windows 11
- 500MB free disk space
- No Python, Git, or technical tools required
- No administrator rights required
- Works offline (no internet needed)

FEATURES:
---------
* Asset Management
* Maintenance Orders (MO)
* User & Technician Management
* Planning Module (Task Assignment)
* Reporting Module (PDF Reports)
* Simulation Tools

TROUBLESHOOTING:
----------------
Problem: Browser doesn't open automatically
Solution: Manually open browser to http://localhost:5000

Problem: Port 5000 already in use
Solution: Close other applications using port 5000, or edit
          app/.env and change PORT=5000 to PORT=5001

Problem: Application won't start
Solution: Check that you extracted the ENTIRE folder, not just
          the .bat file. All files must be in the same directory.

SUPPORT:
--------
For questions or issues, contact your IT administrator or
visit: https://github.com/yourusername/mockCMMS

VERSION: {APP_VERSION}
DATE: {__import__('datetime').datetime.now().strftime('%Y-%m-%d')}
"""

    readme_path = BUILD_DIR / "README.txt"
    readme_path.write_text(readme_content, encoding="utf-8")
    print(f"✅ Created: {readme_path.name}")


def create_zip_package() -> Path:
    """Create final ZIP distribution package."""
    print_step("Creating ZIP Package")

    zip_path = DIST_DIR / f"mockCMMS-portable-v{APP_VERSION}.zip"

    if zip_path.exists():
        print(f"🗑️  Removing existing package: {zip_path.name}")
        zip_path.unlink()

    print(f"📦 Creating: {zip_path.name}")
    print(f"   Source: {BUILD_DIR}")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for file_path in BUILD_DIR.rglob("*"):
            if file_path.is_file():
                arcname = file_path.relative_to(BUILD_DIR.parent)
                zipf.write(file_path, arcname)
                # Show progress every 100 files inline
                if len(zipf.namelist()) % 100 == 0:
                    msg = f"\r   📦 Packing... {len(zipf.namelist())} files added"
                    print(msg, end="", flush=True)

    print()  # newline after the progress indicator
    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"✅ Package created: {zip_path.name} ({size_mb:.1f} MB)")

    return zip_path


def cleanup_build_directory() -> None:
    """Remove temporary build directory."""
    print_step("Cleanup")

    print(f"🗑️  Removing build directory: {BUILD_DIR}")
    shutil.rmtree(BUILD_DIR)
    print("✅ Cleanup complete")


def _force_utf8_output() -> None:
    """Force stdout/stderr to UTF-8 so emoji output never crashes the build.

    On Windows CI runners the console defaults to a legacy code page (cp1252)
    that cannot encode the emoji used in progress messages, which would raise
    ``UnicodeEncodeError`` on the first print. Reconfiguring to UTF-8 (with
    ``errors="replace"`` as a safety net) makes the builder robust regardless of
    the host console encoding. Streams without ``reconfigure`` (e.g. pytest
    captures) are left untouched.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def main(version: Optional[str] = None):
    """Run the full portable build.

    Args:
        version: Optional explicit version that overrides the manifest-derived
            value. The release workflow passes the published version here so the
            artifact name always matches the GitHub release tag.
    """
    global APP_VERSION, BUILD_DIR, PYTHON_DIR, APP_DIR
    _force_utf8_output()
    if version:
        APP_VERSION = version
        BUILD_DIR = DIST_DIR / f"mockCMMS-portable-v{APP_VERSION}"
        PYTHON_DIR = BUILD_DIR / "python"
        APP_DIR = BUILD_DIR / "app"

    print("\n" + "=" * 60)
    print("🏗️  mockCMMS Portable Distribution Builder")
    print("=" * 60)
    print(f"Version: {APP_VERSION}")
    print(f"Python: {PYTHON_VERSION}")
    print(f"Output: dist/mockCMMS-portable-v{APP_VERSION}.zip")
    print("=" * 60)

    try:
        # Create dist directory
        DIST_DIR.mkdir(exist_ok=True)

        # Build steps
        download_python_embeddable()
        extract_python_embeddable()
        enable_site_packages()
        install_dependencies()
        copy_application()
        create_env_file()
        create_launcher_scripts()
        create_readme()
        # seed_databases()  # Optional - can seed on first run instead
        zip_path = create_zip_package()
        cleanup_build_directory()

        # Remove embeddable Python ZIP artifact
        embeddable_zip = DIST_DIR / f"python-{PYTHON_VERSION}-embed-amd64.zip"
        if embeddable_zip.exists():
            print(f"🗑️  Removing build artifact: {embeddable_zip.name}")
            embeddable_zip.unlink()
            print("✅ Embeddable Python ZIP removed.")

        # Success message
        print("\n" + "=" * 60)
        print("✅ BUILD SUCCESSFUL!")
        print("=" * 60)
        print("\n📦 Distribution package created:")
        print(f"   {zip_path}")
        print(f"\n📊 Package size: {zip_path.stat().st_size / 1024 / 1024:.1f} MB")
        print("\n📤 Distribution methods:")
        print("   • Upload to OneDrive/Google Drive and share link")
        print("   • Email to stakeholders (if < 25MB)")
        print("   • Copy to USB drive for offline distribution")
        print("\n👤 End-user instructions:")
        print("   1. Extract ZIP file")
        print("   2. Double-click START_mockCMMS.bat")
        print("   3. Login: admin / admin123")
        print("\n" + "=" * 60 + "\n")

    except Exception as e:
        print(f"\n❌ BUILD FAILED: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)


def _parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    """Parse command-line arguments for the builder."""
    parser = argparse.ArgumentParser(
        description="Build the mockCMMS portable Windows distribution."
    )
    parser.add_argument(
        "--version",
        dest="version",
        default=None,
        help=(
            "Override the app version. Defaults to the root version in "
            ".release-please-manifest.json."
        ),
    )
    return parser.parse_args(argv)


if __name__ == "__main__":  # pragma: no cover
    main(_parse_args().version)
