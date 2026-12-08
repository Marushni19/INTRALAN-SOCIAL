"""Unified launcher for IntraSocial REST API and Streamlit LAN interface."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

from intrasocial.config import API_HOST, API_PORT, UI_HOST, UI_PORT, get_lan_ip


def wait_for_api(url: str, timeout_seconds: float = 20.0) -> bool:
    """Poll the FastAPI /health endpoint until ready or timeout."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{url}/health", timeout=1.5)
            if resp.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.35)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Run IntraSocial LAN Platform")
    parser.add_argument("--api-port", type=int, default=API_PORT, help="FastAPI REST port")
    parser.add_argument("--ui-port", type=int, default=UI_PORT, help="Streamlit web UI port")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent
    ui_script = root_dir / "intrasocial" / "ui" / "app.py"
    local_api_url = f"http://127.0.0.1:{args.api_port}"

    env = os.environ.copy()
    env["INTRASOCIAL_API_PORT"] = str(args.api_port)
    env["INTRASOCIAL_UI_PORT"] = str(args.ui_port)
    env["INTRASOCIAL_API_URL"] = local_api_url
    env["PYTHONPATH"] = str(root_dir)

    api_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "intrasocial.api.main:app",
        "--host",
        API_HOST,
        "--port",
        str(args.api_port),
        "--log-level",
        "warning",
    ]
    ui_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(ui_script),
        "--server.address",
        UI_HOST,
        "--server.port",
        str(args.ui_port),
        "--server.headless",
        "true",
        "--server.runOnSave",
        "true",
    ]

    api_proc = subprocess.Popen(api_cmd, cwd=str(root_dir), env=env)
    if not wait_for_api(local_api_url):
        print("[ERROR] IntraSocial REST API failed to start within timeout.")
        api_proc.terminate()
        return 1

    # Isolate Streamlit onboarding credentials inside project data/ so first-run never stalls.
    st_home = root_dir / "data" / ".st_home"
    st_creds_dir = st_home / ".streamlit"
    st_creds_dir.mkdir(parents=True, exist_ok=True)
    creds_file = st_creds_dir / "credentials.toml"
    if not creds_file.exists():
        creds_file.write_text('[general]\nemail = ""\n', encoding="utf-8")

    ui_env = env.copy()
    ui_env["USERPROFILE"] = str(st_home)
    ui_env["HOME"] = str(st_home)

    ui_proc = subprocess.Popen(ui_cmd, cwd=str(root_dir), env=ui_env, stdin=subprocess.DEVNULL)
    lan_ip = get_lan_ip()

    print("=" * 64)
    print("IntraSocial LAN Platform Running")
    print(f"  Local Web UI       : http://localhost:{args.ui_port}")
    print(f"  LAN / Mobile URL   : http://{lan_ip}:{args.ui_port}")
    print(f"  REST API & Swagger : http://{lan_ip}:{args.api_port}/docs")
    print("  Press Ctrl+C to stop both services.")
    print("=" * 64)

    def _shutdown(*_args: object) -> None:
        for proc in (ui_proc, api_proc):
            if proc.poll() is None:
                proc.terminate()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while True:
            if api_proc.poll() is not None:
                print("[ERROR] REST API process exited unexpectedly.")
                _shutdown()
                return api_proc.returncode or 1
            if ui_proc.poll() is not None:
                _shutdown()
                return ui_proc.returncode or 0
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nShutting down IntraSocial...")
        _shutdown()
        api_proc.wait(timeout=5)
        ui_proc.wait(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
