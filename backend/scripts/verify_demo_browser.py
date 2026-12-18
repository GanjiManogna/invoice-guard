"""Run isolated HTTPS API and Edge UI security checks without a provider key."""
import datetime
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[2]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def certificate(directory):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .sign(key, hashes.SHA256()))
    (directory / "key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (directory / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def wait(url, process, https=False):
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError("A local verification service exited.")
        try:
            with urllib.request.urlopen(url, timeout=1, context=ssl._create_unverified_context() if https else None):
                return
        except OSError:
            time.sleep(.2)
    raise RuntimeError("Local verification service did not start.")


def main():
    with tempfile.TemporaryDirectory(prefix="invoiceguard-security-", ignore_cleanup_errors=True) as tmp:
        directory = Path(tmp)
        certificate(directory)
        api_port, web_port = port(), port()
        api, web = f"https://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}"
        env = {**os.environ, "INVOICEGUARD_MODE": "production", "DEMO_ACCESS_CODE": secrets.token_urlsafe(32),
               "DATABASE_URL": f"sqlite:///{(directory / 'demo.sqlite3').as_posix()}",
               "GEMINI_API_KEY": "", "EXTRACTION_BUDGET": "0", "SESSION_EXTRACTION_LIMIT": "0",
               "ALLOWED_ORIGINS": json.dumps([web]), "VITE_API_BASE_URL": api,
               "IG_BROWSER_URL": web, "IG_TEST_DB": str(directory / "demo.sqlite3"),
               "IG_TEST_PYTHON": sys.executable}
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        subprocess.run([sys.executable, "-c", "from app.database import initialize_database; initialize_database()"],
                       cwd=ROOT / "backend", env=env, check=True, **quiet)
        api_process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
            "--port", str(api_port), "--ssl-keyfile", str(directory / "key.pem"), "--ssl-certfile",
            str(directory / "cert.pem"), "--no-access-log", "--log-level", "critical"], cwd=ROOT / "backend", env=env, **quiet)
        web_process = None
        try:
            wait(api + "/health", api_process, True)
            web_process = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                "--port", str(web_port), "--strictPort"], cwd=ROOT / "frontend", env=env, **quiet)
            wait(web, web_process)
            subprocess.run(["node", "scripts/verify-demo-security.mjs"], cwd=ROOT / "frontend", env=env, check=True)
        finally:
            for process in (web_process, api_process):
                if process:
                    process.terminate()
                    process.wait(timeout=15)
            time.sleep(1)


if __name__ == "__main__":
    main()
