"""Launcher for My Private Notes web application."""

from __future__ import annotations

import argparse
import socket

import uvicorn

from app.config import HOST, PORT


def _lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run My Private Notes")
    parser.add_argument("--host", default=HOST, help="Bind address (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=PORT, help="HTTP port (default 8080)")
    args = parser.parse_args()

    lan_ip = _lan_ip()
    print("=" * 60)
    print("My Private Notes - Secure Personal Notes Manager")
    print(f"  Local URL   : http://localhost:{args.port}")
    print(f"  Network URL : http://{lan_ip}:{args.port}")
    print(f"  API Docs    : http://localhost:{args.port}/docs")
    print("=" * 60)

    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
