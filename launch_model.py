"""Run IssueDesk with a local Qwen model on Windows x64 and Python 3.10+."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener, urlopen
import webbrowser
import zipfile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "runtime" / "model"
LOCAL_CACHE = ROOT.parent / "tmp" / "issue-model"
MODEL = "qwen3-1.7b"
BASE = "http://127.0.0.1:18888/v1"
FILES = {
    "qwen.gguf": (
        "https://modelscope.cn/models/Qwen/Qwen3-1.7B-GGUF/resolve/master/Qwen3-1.7B-Q8_0.gguf",
        "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a",
    ),
    "llama.zip": (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13002/llama-b13002-bin-win-cpu-x64.zip",
        "1828900b9eb96130717f720291b344f5936c8c233ed94523dd680af0d8140f23",
    ),
}


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            result.update(block)
    return result.hexdigest()


def download(name):
    url, expected = FILES[name]
    target = CACHE / name
    print(f"Downloading {url}")
    with tempfile.TemporaryDirectory(dir=CACHE) as folder:
        part = Path(folder) / name
        with urlopen(url, timeout=90) as response, part.open("wb") as out:
            for block in iter(lambda: response.read(4 << 20), b""):
                out.write(block)
                print(f"\r{name}  {out.tell() / 1e6:.0f} MB", end="", flush=True)
        print()
        if digest(part) != expected:
            raise RuntimeError(f"SHA-256 mismatch for {name}. Check the download and retry.")
        part.replace(target)
    return target


def assets():
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = {}
    print("Checking local model and runtime files...")
    for name, (_, expected) in FILES.items():
        for folder in (CACHE, LOCAL_CACHE):
            path = folder / name
            if path.is_file() and digest(path) == expected:
                paths[name] = path
                break
    missing = [name for name in FILES if name not in paths]
    if missing:
        print("Missing or invalid files:", ", ".join(missing))
        answer = input("Download from ModelScope and GitHub (up to 1.86 GB)? [y/N] ")
        if answer.strip().lower() not in {"y", "yes"}:
            raise SystemExit("Download cancelled. Run start.bat for local rule mode.")
        for name in missing:
            paths[name] = download(name)

    # Reuse matching binaries or restore them from the verified release archive.
    binaries = CACHE / "llama"
    binaries.mkdir(exist_ok=True)
    with zipfile.ZipFile(paths["llama.zip"]) as archive:
        for name in archive.namelist():
            if name != "llama-server.exe" and not name.endswith(".dll"):
                continue
            dest = binaries / name
            content = archive.read(name)
            if not dest.is_file() or dest.read_bytes() != content:
                dest.write_bytes(content)
    return binaries / "llama-server.exe", paths["qwen.gguf"]


def local_json(url):
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=2) as response:
            value = json.load(response)
            return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def ready():
    return any(item.get("id") == MODEL for item in local_json(BASE + "/models").get("data", []))


def occupied(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def app_port():
    from support import log_config_id

    free = []
    for port in (8775, 8776):
        if not occupied(port):
            free.append(port)
            continue
        config = local_json(f"http://127.0.0.1:{port}/api/support/config")
        agent = config.get("model", {})
        if (config.get("followup") and config.get("log") == log_config_id()
                and agent.get("available") and agent.get("model") == MODEL):
            return port, True
    if not free:
        raise RuntimeError("Ports 8775 and 8776 are busy. Close the previous IssueDesk window and retry.")
    return free[0], False


def start_model():
    if occupied(18888):
        raise RuntimeError("Port 18888 is busy. Check the local model service and retry.")
    executable, weights = assets()
    args = [
        str(executable), "-m", str(weights), "-a", MODEL, "--host", "127.0.0.1", "--port", "18888",
        "-c", "16384", "-np", "1", "-t", "8", "--jinja", "--reasoning-budget", "0", "--no-ui",
        "--chat-template-kwargs", '{"enable_thinking":false}',
    ]
    with (CACHE / "llama.log").open("wb") as log:
        return subprocess.Popen(args, cwd=executable.parent, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    os.environ.update(ISSUEDESK_BASE_URL=BASE, ISSUEDESK_MODEL=MODEL)
    os.environ.pop("ISSUEDESK_API_KEY", None)
    port, existing = app_port()
    process = None
    try:
        if not ready():
            process = start_model()
            print(f"Loading {MODEL} (PID {process.pid})...")
            deadline = time.monotonic() + 120
            while not ready():
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Model failed to start. See {CACHE / 'llama.log'}")
                time.sleep(1)
        print(f"Local model ready at {BASE}. Select model mode in the workbench.")
        if existing:
            webbrowser.open(f"http://127.0.0.1:{port}/")
            if process:
                print("Keep this window open for inference. Press Ctrl+C to stop the model.")
                process.wait()
        else:
            import server
            sys.argv = ["server.py", "--open", "--port", str(port)]
            server.main()
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile) as exc:
        sys.exit(f"Launch failed. {exc}")
