"""Verify the captured response in Edge without making any provider requests."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile

from scripts.phase10a_live import ROOT, OUTPUT, API, WEB, close_process, wait_ready


def main():
    if not (OUTPUT / "result-SYN-007.json").exists() or (OUTPUT / "browser-replay-report.json").exists():
        raise SystemExit("A captured response and a fresh replay report path are required.")
    for port in (18081, 15174):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    with ExitStack() as stack:
        temp = stack.enter_context(tempfile.TemporaryDirectory(prefix="invoiceguard-replay-", ignore_cleanup_errors=True))
        env = {**os.environ, "PHASE10A_OUTPUT": str(OUTPUT), "PHASE10A_DB_DIR": temp,
               "PHASE10A_REVIEW_ONLY": "1", "INVOICEGUARD_API_PROXY": API}
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "scripts.phase10a_replay_server:app",
                                   "--host", "127.0.0.1", "--port", "18081", "--no-access-log",
                                   "--log-level", "critical"], cwd=ROOT / "backend", env=env, **quiet)
        stack.callback(close_process, server)
        wait_ready(API + "/health", server)
        vite = subprocess.Popen([shutil.which("node"), "node_modules/vite/bin/vite.js", "--port", "15174"],
                                cwd=ROOT / "frontend", env=env, **quiet)
        stack.callback(close_process, vite)
        wait_ready(WEB, vite)
        result = subprocess.run([shutil.which("node"), "scripts/phase10a-live-browser.mjs"],
                                cwd=ROOT / "frontend", env=env, timeout=180, **quiet)
        print("Offline captured-response browser replay exit code:", result.returncode)
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
