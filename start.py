"""Bootstrap a local Python environment, then launch the single-user web app."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    os.chdir(ROOT)
    if sys.version_info < (3, 11):
        sys.exit("Use Python 3.11 or newer. Python 3.12 is recommended.")
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        sys.exit("Install FFmpeg with ffprobe on PATH, then run this command again.")
    python = (
        ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", ".venv"], check=True)
    pip = python.with_name("pip.exe" if os.name == "nt" else "pip")
    if not pip.exists():
        subprocess.run([python, "-m", "ensurepip"], check=True)
    subprocess.run(
        [python, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True
    )
    if "--no-model" not in sys.argv:
        result = subprocess.run([python, "setup_model.py"], check=False)
        if result.returncode:
            print("Model unavailable. Continuing without automatic captions.")
    print("Open http://127.0.0.1:3000/new in your browser.", flush=True)
    os.execv(str(python), [str(python), "app.py"])


if __name__ == "__main__":
    main()
