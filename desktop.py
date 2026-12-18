"""Launch the Windows edition from its extracted folder."""

import hashlib
import http.client
import importlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from setup_model import install, installed

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
PACKAGES = RUNTIME / "packages"
FFMPEG = RUNTIME / "ffmpeg"
HOST = "127.0.0.1"


def download(url, digest, destination):
    with (
        urllib.request.urlopen(url, timeout=150) as response,
        destination.open("wb") as out,
    ):
        shutil.copyfileobj(response, out)
    with destination.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {destination.name}")


def prepare():
    """The small GitHub download installs the same tools as the portable ZIP."""
    if (
        not (PACKAGES / "nodejs_wheel" / "node.exe").is_file()
        or not (PACKAGES / ".ready").is_file()
    ):
        print("Installing the video studio libraries into this folder...")
        with TemporaryDirectory(dir=RUNTIME) as tmp:
            wheel = Path(tmp) / "uv.zip"
            download(
                "https://files.pythonhosted.org/packages/f2/a8/e8761c8414a880d70223723946576069e042765475f73b4436d78b865dba/uv-0.9.30-py3-none-win_amd64.whl",
                "88a2190810684830a1ba4bb1cf8fb06b0308988a1589559404259d295260891c",
                wheel,
            )
            with zipfile.ZipFile(wheel) as z:
                tool = z.extract(
                    next(n for n in z.namelist() if n.endswith("/uv.exe")), tmp
                )
            subprocess.run(
                [
                    tool,
                    "pip",
                    "install",
                    "--python",
                    sys.executable,
                    "--target",
                    str(PACKAGES),
                    "--only-binary",
                    ":all:",
                    "-r",
                    "requirements.txt",
                    "nodejs-wheel-binaries==24.19.0",
                ],
                check=True,
            )
            (PACKAGES / ".ready").touch()
            importlib.invalidate_caches()
    if not all((FFMPEG / name).exists() for name in ("ffmpeg.exe", "ffprobe.exe")):
        print("Downloading FFmpeg and FFprobe...")
        FFMPEG.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=RUNTIME) as tmp:
            archive = Path(tmp) / "ffmpeg.zip"
            download(
                "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip",
                "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
                archive,
            )
            with zipfile.ZipFile(archive) as z:
                for filename in (
                    "bin/ffmpeg.exe",
                    "bin/ffprobe.exe",
                    "LICENSE",
                    "README.txt",
                ):
                    member = z.extract("ffmpeg-9.1-essentials_build/" + filename, tmp)
                    Path(member).replace(FFMPEG / Path(member).name)
    if not installed():
        install()


def shortcut():
    # Ask Windows for the real Desktop path, including redirected OneDrive folders.
    script = r"""
    $ErrorActionPreference = 'Stop'
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $file = Join-Path $desktop 'Local Video Studio.lnk'
    $target = Join-Path $PWD 'Start Video Studio.cmd'
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
    if ((Test-Path -LiteralPath $file) -and ($link.TargetPath -ne $target)) {
        Write-Warning 'Another Local Video Studio shortcut already exists.'
        exit 0
    }
    $link.TargetPath = $target
    $link.WorkingDirectory = $PWD.Path
    $link.IconLocation = "$env:SystemRoot\System32\shell32.dll,116"
    $link.Save()
    """
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        print(
            "Could not create the shortcut. You can still use Start Video Studio.cmd."
        )


def running(port):
    connection = http.client.HTTPConnection(HOST, port, timeout=0.5)
    try:
        connection.request("GET", "/new")
        response = connection.getresponse()
        return (
            response.status == 200
            and b"Local video studio</title>" in response.read(4096)
        )
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def open_browser(port):
    url = f"http://{HOST}:{port}/new?_stsgnoredir=1"
    print(f"Video Studio is ready at {url}", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)


def wait_until_ready(port):
    for _ in range(100):
        if running(port):
            open_browser(port)
            return
        time.sleep(0.1)


def launch():
    import uvicorn

    from app import app

    for port in range(3000, 3011):
        if running(port):
            open_browser(port)
            return
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
        print(
            "Keep this window open while editing. Press Ctrl+C to stop the server.",
            flush=True,
        )
        threading.Thread(target=wait_until_ready, args=(port,), daemon=True).start()
        uvicorn.run(app, host=HOST, port=port, access_log=False)
        return
    raise RuntimeError("Ports 3000 through 3010 are busy.")


if __name__ == "__main__":
    os.chdir(ROOT)
    if sys.platform == "win32":
        prepare()
        os.environ["PATH"] = os.pathsep.join(
            (str(FFMPEG), str(PACKAGES / "nodejs_wheel"), os.environ["PATH"])
        )
        if "--no-browser" not in sys.argv:
            shortcut()
    launch()
