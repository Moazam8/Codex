"""Download and verify the English Whisper Tiny model for optional captions."""

import shutil
import tarfile
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

MODEL = Path(__file__).resolve().parent / ".models"
FILES = ("tiny.en-encoder.int8.onnx", "tiny.en-decoder.int8.onnx", "tiny.en-tokens.txt")
PACKAGE = "sherpa-onnx-whisper-tiny.en"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{PACKAGE}.tar.bz2"
CHECKSUM = "2bd6cf965c8bb3e068ef9fa2191387ee63a9dfa2a4e37582a8109641c20005dd"


def installed():
    return all((MODEL / name).is_file() for name in FILES)


def install():
    MODEL.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=MODEL) as tmp:
        download = Path(tmp) / "whisper.tar.bz2"
        print("Fetching Whisper Tiny English (113 MiB)…")
        with urlopen(URL, timeout=120) as response, download.open("wb") as out:
            shutil.copyfileobj(response, out)
        with download.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != CHECKSUM:
                raise ValueError("Whisper archive checksum mismatch")
        with tarfile.open(download, "r|bz2") as archive:
            for entry in archive:
                for name in FILES:
                    if entry.name == f"{PACKAGE}/{name}" and entry.isfile():
                        with (
                            archive.extractfile(entry) as src,
                            (Path(tmp) / name).open("wb") as dst,
                        ):
                            shutil.copyfileobj(src, dst)
        for name in FILES:
            (Path(tmp) / name).replace(MODEL / name)


if __name__ == "__main__":
    if not installed():
        install()
    print("Caption model ready.")
