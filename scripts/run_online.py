"""Build and serve the app through an ngrok or Cloudflare HTTPS tunnel."""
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


class TunnelProvisioningUnavailable(RuntimeError):
    pass


class TunnelRateLimited(TunnelProvisioningUnavailable):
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


def spawn_backend(backend_port, env, backend_log):
    return subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(backend_port),
        ],
        cwd=ROOT,
        env=env,
        stdout=backend_log,
        stderr=subprocess.STDOUT,
    )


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
            raise TunnelRateLimited("Cloudflare tra ve HTTP 429 khi cap link (gioi han yeu cau).")
        provisioning_error = re.search(
            r"quick tunnel provisioning failed with status (5\d{2})\b", line, re.IGNORECASE
        )
        if provisioning_error:
            raise TunnelProvisioningUnavailable(
                f"Cloudflare tra ve HTTP {provisioning_error.group(1)} khi cap link (dich vu tam thoi khong san sang)."
            )
        match = URL_PATTERN.search(line)
        if match:
            return match.group(0)
    raise RuntimeError("Khong nhan duoc link Cloudflare trong 60 giay. Xem runtime/online-cloudflared.log.")


def wait_for_ngrok(process, lines, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            line = lines.get(timeout=0.5)
        except queue.Empty:
            if process.poll() is not None:
                break
            continue
        if line is None:
            break
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("msg") == "started tunnel":
            url = event.get("url", "")
            if isinstance(url, str) and re.fullmatch(r"https://[a-zA-Z0-9.-]+", url):
                return url
        # Full agent output is kept in the log, not echoed with account details.
    raise RuntimeError(
        "Ngrok chua tao duoc link. Xem runtime/online-ngrok.log. "
        "Can tai khoan free va authtoken: https://dashboard.ngrok.com/get-started/your-authtoken. "
        "Luu NGROK_AUTHTOKEN vao .env hoac dung ngrok config add-authtoken."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    parser.add_argument("--provider", choices=("cloudflare", "ngrok"), default="cloudflare")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    backend = tunnel = reader = None
    try:
        executable = "ngrok" if args.provider == "ngrok" else "cloudflared"
        local_exe = ROOT / f"{executable}.exe"
        cloudflared = str(local_exe) if local_exe.is_file() else shutil.which(executable)
        if not cloudflared:
            raise RuntimeError(f"Thieu {executable}.exe. Dat file nay trong thu muc du an hoac cai vao PATH.")
        print("1. Build giao dien hien tai...", flush=True)
        build_frontend()
        runtime = ROOT / "runtime"
        runtime.mkdir(exist_ok=True)
        tunnel_log_path = runtime / f"online-{executable}.log"
        with (runtime / "online-backend.log").open("a", encoding="utf-8") as backend_log, tunnel_log_path.open("w", encoding="utf-8") as tunnel_log:
            backend_log.write(f"\n=== KHOI DONG PHIEN MOI ({time.strftime('%Y-%m-%d %H:%M:%S')}) ===\n")
            backend_log.flush()
            try:
                # Always own a freshly imported backend. Reusing a healthy process
                # can serve a new frontend against old routes (e.g. /check-media 404).
                backend_port = choose_backend_port()
                local_url = f"http://127.0.0.1:{backend_port}"
                print("2. Khoi dong backend, cho /health san sang...", flush=True)
                env = os.environ.copy()
                defaults = {
                    "PYTHONUNBUFFERED": "1",
                    "PYTHONFAULTHANDLER": "1",
                    "KMP_DUPLICATE_LIB_OK": "TRUE",
                    "OMP_NUM_THREADS": "2",
                    "MKL_NUM_THREADS": "2",
                    "OPENBLAS_NUM_THREADS": "2",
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
                backend = spawn_backend(backend_port, env, backend_log)
                wait_for_backend(backend, base_url=local_url)
                print(f"3. Tao link HTTPS ({args.provider})...", flush=True)
                while True:
                    remaining = cooldown_remaining() if args.provider == "cloudflare" else 0
                    if remaining:
                        print(f"[CHO CLOUDFLARE] Thu lai sau {remaining} giay. Khong chuyen sang local. Nhan Ctrl+C de dung.", flush=True)
                        deadline = time.monotonic() + remaining
                        while time.monotonic() < deadline:
                            time.sleep(min(0.5, max(0, deadline - time.monotonic())))
                    if args.provider == "ngrok":
                        command = [cloudflared, "http", local_url, "--log", "stdout", "--log-format", "json"]
                        domain = os.environ.get("NGROK_DOMAIN", "").strip()
                        if domain:
                            command.extend(["--url", domain if domain.startswith("https://") else f"https://{domain}"])
                    else:
                        command = [cloudflared, "tunnel", "--url", local_url, "--protocol", "http2"]
                    tunnel = subprocess.Popen(
                        command,
                        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace",
                    )
                    lines = queue.Queue()
                    reader = threading.Thread(target=pump_output, args=(tunnel, lines, tunnel_log), daemon=True)
                    reader.start()
                    try:
                        url = wait_for_ngrok(tunnel, lines) if args.provider == "ngrok" else wait_for_tunnel(tunnel, lines)
                        break
                    except TunnelProvisioningUnavailable as error:
                        record_rate_limit()
                        stop_process(tunnel)
                        reader.join(timeout=5)
                        tunnel = reader = None
                        print(f"\n[THONG BAO] {error} Se tu dong thu lai, khong mo localhost.", flush=True)
                print(f"\nLink website online: {url}\nGiu cua so nay mo. Nhan Ctrl+C de dung.", flush=True)
                print(f"Ket noi co the can them vai giay. Log: {tunnel_log_path}", flush=True)
                if not args.no_browser:
                    try:
                        webbrowser.open(url)
                    except Exception:
                        pass
                crash_timestamps: list[float] = []
                while True:
                    if backend.poll() is not None:
                        exit_code = backend.returncode
                        now = time.monotonic()
                        crash_timestamps = [t for t in crash_timestamps if now - t < 180]
                        crash_timestamps.append(now)
                        backend_log.write(
                            f"\n[AUTO-RESTART] Backend dung dot ngot (exit_code={exit_code}) luc {time.strftime('%H:%M:%S')}.\n"
                        )
                        backend_log.flush()
                        if len(crash_timestamps) > 3:
                            raise RuntimeError(
                                f"Backend dung lien tuc {len(crash_timestamps)} lan (exit_code={exit_code}). Xem runtime/online-backend.log."
                            )
                        print(
                            f"\n[CANH BAO] Backend vua dung (ma {exit_code}) — dang tu khoi dong lai va GIU NGUYEN link online...",
                            flush=True,
                        )
                        backend = spawn_backend(backend_port, env, backend_log)
                        wait_for_backend(backend, base_url=local_url)
                        print("[OK] Backend da phuc hoi thanh cong!", flush=True)
                    if tunnel.poll() is not None:
                        raise RuntimeError(f"Tunnel da ngat. Xem {tunnel_log_path} va chay lai.")
                    time.sleep(0.5)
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
