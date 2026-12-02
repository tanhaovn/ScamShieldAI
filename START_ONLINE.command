#!/bin/zsh
# Start the current React frontend, FastAPI backend, and a temporary HTTPS tunnel on macOS.
set -u
cd -- "${0:A:h}" || exit 1

if [[ -x .venv/bin/python ]]; then
    python_executable=.venv/bin/python
elif [[ -x venv/bin/python ]]; then
    python_executable=venv/bin/python
else
    print -u2 '[LỖI] Chưa có môi trường Python. Chạy: python3.12 -m venv venv && venv/bin/python -m pip install -r requirements.txt'
    exit 1
fi

if ! "$python_executable" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'; then
    print -u2 "[LỖI] Môi trường $python_executable không dùng Python 3.12. Hãy tạo lại bằng python3.12 rồi cài requirements.txt."
    exit 1
fi

if ! command -v cloudflared >/dev/null 2>&1; then
    print -u2 '[LỖI] Chưa cài cloudflared. Chạy: brew install cloudflared'
    exit 1
fi

exec "$python_executable" -u scripts/run_online.py "$@"
