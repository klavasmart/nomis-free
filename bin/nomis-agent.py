#!/usr/bin/env python3
import datetime
import json
import socket
import subprocess
import threading

HOST = "127.0.0.1"
PORT = 7031
LOG_FILE = "agent.log"
TRUSTED_HOSTS = {"127.0.0.1"}


def log(message):
    timestamp = datetime.datetime.now().isoformat()
    with open(LOG_FILE, "a") as f:
        f.write(f"[{timestamp}] {message}\n")


def handle_client(conn, addr):
    with conn:
        try:
            data = conn.recv(4096)
            req = json.loads(data.decode())

            if isinstance(req, str):
                req = json.loads(req)

            cmd = req.get("cmd")
            cwd = req.get("cwd", ".")

            log(f"Received command from {addr}: {cmd} in cwd={cwd}")
            if not cmd:
                raise ValueError("Missing 'cmd'")
            if addr[0] not in TRUSTED_HOSTS:
                raise PermissionError("Untrusted host")

            result = subprocess.run(
                cmd, shell=True, capture_output=True, text=True, cwd=cwd)
            response = {
                "ok": True,
                "code": result.returncode,
                "out": result.stdout.strip(),
                "err": result.stderr.strip(),
            }
            log(f"Executed command with code {result.returncode}")
        except Exception as e:
            response = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            log(f"Error: {type(e).__name__}: {e}")

        try:
            conn.sendall((json.dumps(response) + "\n").encode())
        except Exception as send_err:
            log(f"Send failed: {send_err}")


def start_server():
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_REUSEADDR"):
                server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception as sockopt_err:
            log(f"SO_REUSEADDR not set: {sockopt_err}")

        try:
            server.bind((HOST, PORT))
            try:
                server.listen(5)
            except Exception as listen_err:
                log(f"Listen failed: {listen_err}")
                return
        except Exception as bind_err:
            log(f"Bind failed: {bind_err}")
            return

        ready_msg = json.dumps({"ready": True})
        print(ready_msg, flush=True)
        log("Agent started")

        while True:
            try:
                conn, addr = server.accept()
                thread = threading.Thread(
                    target=handle_client, args=(conn, addr), daemon=True)
                thread.start()
            except Exception as outer:
                log(f"Connection handling failed: {type(outer).__name__}: {outer}")
    except OSError as os_err:
        log(f"Fatal socket error: {type(os_err).__name__}: {os_err}")


if __name__ == "__main__":
    start_server()
