#!/usr/bin/env python3
import json
import socket
import sys

HOST = "127.0.0.1"
PORT = 7031


def send_command(command_dict):
    with socket.create_connection((HOST, PORT), timeout=10) as sock:
        sock.sendall((json.dumps(command_dict) + "\n").encode())
        response = sock.recv(8192)
        return json.loads(response.decode())


def main():
    if len(sys.argv) != 2:
        print('Usage: nomis-bridge-client.py \'{"cmd": "ls"}\'')
        sys.exit(1)

    try:
        command_json = json.loads(sys.argv[1])
    except json.JSONDecodeError as e:
        print(f"Invalid JSON: {e}")
        sys.exit(1)

    result = send_command(command_json)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
