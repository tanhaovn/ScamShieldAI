"""Build and serve the app through a temporary Cloudflare HTTPS tunnel."""
import argparse
import json
import os
import queue
import re
import shutil
import socket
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
COOLDOWN_FILE = ROOT / "runtime" / "cloudflare-cooldown.json"
COOLDOWN_SECONDS = 300


class TunnelRateLimited(RuntimeError):
    pass


def cooldown_remaining(path=None, now=None):
    try:
        data = json.loads((path or COOLDOWN_FILE).read_text(encoding="utf-8"))
        return max(0, int(float(data["retry_at"]) - (time.time() if now is None else now)) + 1)
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def record_rate_limit(path=None, now=None):
    target = path or COOLDOWN_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"retry_at": (time.time() if now is None else now) + COOLDOWN_SECONDS}), encoding="utf-8")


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


def choose_backend_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("127.0.0.1", 8000))
        except OSError:
            listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def health_ready(base_url=None):
    # Local health checks must not be sent through a system HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{base_url or LOCAL_URL}/health", timeout=2) as response:
            data = json.load(response)
        return isinstance(data, dict) and "app_version" in data
    except (OSError, ValueError):
        return False


def wait_for_backend(process, timeout=90, base_url=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Backend da dung. Xem runtime/online-backend.log.")
        if health_ready(base_url):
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
        if re.search(r"(?:status|HTTP)\s*[:=]?\s*429\b|\b429\s+Too Many Requests", line, re.IGNORECASE):
            raise TunnelRateLimited("Cloudflare tra ve HTTP 429 khi cap link (gioi han yeu cau). Backend van hoat dong.")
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
                # Always own a freshly imported backend. Reusing a healthy process
                # can serve a new frontend against old routes (e.g. /check-media 404).
                backend_port = choose_backend_port()
                local_url = f"http://127.0.0.1:{backend_port}"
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
                    [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(backend_port)],
                    cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT,
                )
                wait_for_backend(backend, base_url=local_url)
                print("3. Tao link Cloudflare HTTPS...", flush=True)
                public = True
                try:
                    remaining = cooldown_remaining()
                    if remaining:
                        raise TunnelRateLimited(f"Tam ngung xin link Cloudflare sau loi 429; con {remaining} giay truoc lan thu tiep theo.")
                    tunnel = subprocess.Popen(
                        [cloudflared, "tunnel", "--url", local_url, "--protocol", "http2"],
                        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace",
                    )
                    lines = queue.Queue()
                    reader = threading.Thread(target=pump_output, args=(tunnel, lines, tunnel_log), daemon=True)
                    reader.start()
                    url = wait_for_tunnel(tunnel, lines)
                except TunnelRateLimited as error:
                    if tunnel is not None:
                        record_rate_limit()
                        stop_process(tunnel)
                        if reader is not None:
                            reader.join(timeout=5)
                    public = False
                    url = local_url
                    print(f"\n[THONG BAO] {error}", flush=True)
                    print("Chuyen sang LOCAL, khong tat backend. Link duoi day chi dung tren may nay.", flush=True)
                    print("Script tam ngung xin link trong 5 phut; Cloudflare co the can lau hon de go gioi han.", flush=True)
                    print("Sau do co the chay lai START_ONLINE.bat. Khong can bam mo lai lien tuc.", flush=True)
                label = "Link website online" if public else "Link website LOCAL"
                print(f"\n{label}: {url}\nGiu cua so nay mo. Nhan Ctrl+C de dung.", flush=True)
                if public:
                    print("Cloudflare co the can them vai giay de ket noi. Log: runtime/online-cloudflared.log", flush=True)
                if not args.no_browser:
                    try:
                        webbrowser.open(url)
                    except Exception:
                        pass
                while backend.poll() is None:
                    if public and tunnel.poll() is not None:
                        raise RuntimeError("Tunnel da ngat. Xem runtime/online-cloudflared.log va chay lai.")
                    time.sleep(0.5)
                raise RuntimeError("Backend da dung. Xem runtime/online-backend.log.")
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
