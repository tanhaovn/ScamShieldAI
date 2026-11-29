"""Build and serve the app through a temporary Cloudflare HTTPS tunnel."""
import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
LOCAL_URL = "http://127.0.0.1:8000"
URL_PATTERN = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        # The Windows venv launcher has a child Python process. Terminating
        # only the launcher leaves uvicorn running and occupying port 8000.
        result = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if result.returncode == 0:
            process.wait(timeout=8)
            return
    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def health_ready():
    # Local health checks must not be sent through a system HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{LOCAL_URL}/health", timeout=2) as response:
            data = json.load(response)
        return isinstance(data, dict) and "app_version" in data
    except (OSError, ValueError):
        return False


def wait_for_backend(process, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Backend da dung. Xem runtime/online-backend.log.")
        if health_ready():
            return
        time.sleep(0.5)
    raise RuntimeError("Backend chua san sang sau 90 giay. Xem runtime/online-backend.log.")


def build_frontend():
    frontend = ROOT / "frontend-react"
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Khong tim thay npm. Cai Node.js va chay SETUP_PROJECT.bat.")
    if not (frontend / "node_modules").is_dir():
        raise RuntimeError("Thieu thu vien frontend. Chay SETUP_PROJECT.bat truoc.")
    # Rebuild each time so online mode serves the current source code.
    result = subprocess.run([npm, "run", "build"], cwd=frontend)
    if result.returncode or not (frontend / "dist" / "index.html").is_file():
        raise RuntimeError("Build frontend that bai. Xem loi npm o tren.")


def pump_output(process, lines, log):
    try:
        for line in process.stdout:
            log.write(line)
            log.flush()
            lines.put(line)
    finally:
        lines.put(None)


def wait_for_tunnel(process, lines, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            line = lines.get(timeout=min(0.5, max(0.01, deadline - time.monotonic())))
        except queue.Empty:
            if process.poll() is not None:
                raise RuntimeError("Cloudflare da dung. Xem runtime/online-cloudflared.log.")
            continue
        if line is None:
            raise RuntimeError("Cloudflare da dung. Xem runtime/online-cloudflared.log.")
        print(line.rstrip(), flush=True)
        match = URL_PATTERN.search(line)
        if match:
            return match.group(0)
    raise RuntimeError("Khong nhan duoc link Cloudflare trong 60 giay. Xem runtime/online-cloudflared.log.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    backend = tunnel = reader = None
    try:
        local_exe = ROOT / "cloudflared.exe"
        cloudflared = str(local_exe) if local_exe.is_file() else shutil.which("cloudflared")
        if not cloudflared:
            raise RuntimeError("Thieu cloudflared.exe. Dat file nay trong thu muc du an hoac cai vao PATH.")
        print("1. Build giao dien hien tai...", flush=True)
        build_frontend()
        runtime = ROOT / "runtime"
        runtime.mkdir(exist_ok=True)
        with (runtime / "online-backend.log").open("w", encoding="utf-8") as backend_log, (runtime / "online-cloudflared.log").open("w", encoding="utf-8") as tunnel_log:
            try:
                if health_ready():
                    print("2. Dung backend dang chay tai cong 8000.", flush=True)
                else:
                    print("2. Khoi dong backend, cho /health san sang...", flush=True)
                    env = os.environ.copy()
                    defaults = {
                        "USE_VLM_ANALYZER": "true",
                        "VLM_MODEL_ID": "HuggingFaceTB/SmolVLM-500M-Instruct",
                        "VLM_DEVICE": "auto",
                        "VLM_LOCAL_FILES_ONLY": "true",
                        "VLM_MAX_NEW_TOKENS": "140",
                        "HF_HUB_OFFLINE": "1",
                        "TRANSFORMERS_OFFLINE": "1",
                    }
                    for key, value in defaults.items():
                        env.setdefault(key, value)
                    backend = subprocess.Popen(
                        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"],
                        cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT,
                    )
                    wait_for_backend(backend)
                print("3. Tao link Cloudflare HTTPS...", flush=True)
                tunnel = subprocess.Popen(
                    [cloudflared, "tunnel", "--url", LOCAL_URL, "--protocol", "http2"],
                    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                )
                lines = queue.Queue()
                reader = threading.Thread(target=pump_output, args=(tunnel, lines, tunnel_log), daemon=True)
                reader.start()
                url = wait_for_tunnel(tunnel, lines)
                print(f"\nLink website: {url}\nGiu cua so nay mo. Nhan Ctrl+C de dung.", flush=True)
                print("Cloudflare co the can them vai giay de ket noi. Log: runtime/online-cloudflared.log", flush=True)
                if not args.no_browser:
                    try:
                        webbrowser.open(url)
                    except Exception:
                        pass
                while tunnel.poll() is None:
                    if backend is not None and backend.poll() is not None:
                        raise RuntimeError("Backend da dung. Xem runtime/online-backend.log.")
                    time.sleep(0.5)
                raise RuntimeError("Tunnel da ngat. Xem runtime/online-cloudflared.log va chay lai.")
            finally:
                stop_process(tunnel)
                stop_process(backend)
                if reader is not None:
                    reader.join(timeout=5)
        return 0
    except KeyboardInterrupt:
        print("\nDa dung che do online.", flush=True)
        return 0
    except (OSError, RuntimeError) as error:
        print(f"\n[LOI] {error}", flush=True)
        print("Neu log co 'lookup api.trycloudflare.com: no such host': kiem tra Internet/DNS, VPN hoac firewall.", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
