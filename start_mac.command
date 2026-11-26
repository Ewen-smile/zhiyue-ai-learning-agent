#!/bin/bash
set -e
cd "$(dirname "$0")"
# Prefer an explicit interpreter, then the active environment, then the project venv.
if [[ -n "${PYTHON:-}" ]]; then
  PYTHON_BIN="$PYTHON"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python"
elif [[ -x .venv312/bin/python ]]; then
  PYTHON_BIN="$PWD/.venv312/bin/python"
elif [[ -x .venv/bin/python ]]; then
  PYTHON_BIN="$PWD/.venv/bin/python"
else
  PYTHON_BIN=python3
fi
if [[ -r "$PWD/cacert.pem" ]]; then
  export SSL_CERT_FILE="${SSL_CERT_FILE:-$PWD/cacert.pem}"
  export PIP_CERT="${PIP_CERT:-$PWD/cacert.pem}"
fi
if ! "$PYTHON_BIN" -c 'import fastapi, uvicorn, httpx, pydantic, openai, agents' >/dev/null 2>&1; then
  printf '缺少运行依赖。请先激活正确的虚拟环境，执行：\n  python -m pip install -r requirements.txt\n' >&2
  exit 1
fi
printf '\n知跃 AI 已准备启动。请在浏览器打开 http://127.0.0.1:8000\n\n'
exec "$PYTHON_BIN" app.py
