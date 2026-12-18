"""Run isolated browser verification with a temporary database and local servers."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

root = Path(__file__).resolve().parents[2]
backend = root / "backend"
frontend = root / "frontend"


def wait_for(url, process):
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError(f"Server exited before readiness: {url}")
        try:
            with urlopen(url, timeout=1):
                return
        except (URLError, TimeoutError):
            time.sleep(.2)
    raise RuntimeError(f"Server did not become ready: {url}")


def main():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required")
    api_port, web_port = 18080, 15173
    for port in (api_port, web_port):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix=".browser-run-", dir=backend / "tests") as directory:
        location = Path(directory).resolve()
        if location.parent != (backend / "tests").resolve() or not location.name.startswith(".browser-run-"):
            raise RuntimeError("Unexpected temporary directory location")
        env = {**os.environ, "INVOICEGUARD_BROWSER_DB_DIR": directory,
               "INVOICEGUARD_API_PROXY": f"http://127.0.0.1:{api_port}",
               "INVOICEGUARD_BROWSER_URL": f"http://127.0.0.1:{web_port}"}
        processes = []
        try:
            api = subprocess.Popen([sys.executable, "-m", "uvicorn", "browser_harness:app", "--app-dir",
                                    "tests", "--host", "127.0.0.1", "--port", str(api_port), "--no-access-log"],
                                   cwd=backend, env=env, creationflags=flags)
            processes.append(api)
            wait_for(f"http://127.0.0.1:{api_port}/health", api)
            vite = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--port", str(web_port)], cwd=frontend,
                                    env=env, creationflags=flags)
            processes.append(vite)
            wait_for(f"http://127.0.0.1:{web_port}/", vite)
            script = sys.argv[1] if len(sys.argv) > 1 else "scripts/browser-check.mjs"
            if script not in {"scripts/browser-check.mjs", "scripts/manual-polish-check.mjs", "scripts/extended-check.mjs"}:
                raise ValueError("Unknown browser check script")
            return subprocess.run([node, script], cwd=frontend, env=env).returncode
        finally:
            for process in reversed(processes):
                if os.name == "nt" and process.poll() is None:
                    # The Windows venv launcher can have a Python child holding SQLite open.
                    # Terminate only the process tree created by this runner.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=flags, check=False)
                elif process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if os.name == "nt":
                time.sleep(.5)


if __name__ == "__main__":
    raise SystemExit(main())
