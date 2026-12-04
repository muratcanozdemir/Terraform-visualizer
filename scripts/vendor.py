"""Download D3 and Pyodide into the site, refusing anything that does not match its hash."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

OUT = Path(__file__).parent.parent / "src/tfviz/site/vendor"

# name -> (url, sha256). Update both together when upgrading.
FILES = {
    "d3.min.js": (
        "https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js",
        "f2094bbf6141b359722c4fe454eb6c4b0f0e42cc10cc7af921fc158fceb86539",
    ),
    "pyodide.js": (
        "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/pyodide.js",
        "24a458425dcb4ea9836eb5ce26701d18cb769374e2b79247602ba605bf093278",
    ),
    "pyodide.asm.js": (
        "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/pyodide.asm.js",
        "b22e5831eade9ff10e6fe2c811c68688cd91f10154377b4f80debcf5bafa1e56",
    ),
    "pyodide.asm.wasm": (
        "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/pyodide.asm.wasm",
        "5effb6a1a6cc4a1a85bec4622701aa797c031e1de923cbbaf2ad47abdc4ab325",
    ),
    "python_stdlib.zip": (
        "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/python_stdlib.zip",
        "71fee17f88a6260ec8c9c7c063533ee59c021fdc88a1ce76247378d3c4a35f4c",
    ),
    "pyodide-lock.json": (
        "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/pyodide-lock.json",
        "f6e6f42f451f42affbbcddb00e8c9a3278dcbf399f57aab9f3f568839a7ff4a6",
    ),
}


def fetch(out: Path = OUT, files: dict = FILES) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in files.items():
        target = out / name
        if target.exists() and _digest(target.read_bytes()) == expected:
            continue
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if _digest(data) != expected:
            raise SystemExit(f"{name}: the download does not match the pinned SHA-256")
        target.write_bytes(data)
        print(f"fetched {name}")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    fetch()
