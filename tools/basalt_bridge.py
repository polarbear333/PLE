"""Local development only. Run in WSL with Basalt on Windows loopback.

The WSL kit gets a temporary credential. Windows Python uses the existing
Basalt key without putting it in the entry, the command line or WSL. Only
the Qwen chat endpoint is forwarded. No task content is logged.
"""
import argparse
import hmac
import ipaddress
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


WINDOWS_CLIENT = r"""
import http.client, json, pathlib, sys
key = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8-sig").strip()
body = sys.stdin.buffer.read()
conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=1800)
conn.request("POST", "/v1/chat/completions", body, {
    "Authorization": "Bearer " + key, "Content-Type": "application/json"})
response = conn.getresponse()
out = sys.stdout.buffer
out.write((str(response.status) + "\n").encode("ascii"))
out.flush()
while data := response.read1(65536):
    out.write(data)
    out.flush()
conn.close()
"""


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.connection.settimeout(1800)
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        auth = self.headers.get("Authorization", "").encode()
        if not hmac.compare_digest(auth, self.server.auth):
            return self.send_error(401)
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 0 < size <= 32 * 1024**2 or self.headers.get("Transfer-Encoding"):
                return self.send_error(413)
            body = self.rfile.read(size)
            req = json.loads(body)
            if len(body) != size or not isinstance(req, dict) or req.get("model") != "qwen4":
                return self.send_error(400)
        except (ValueError, RecursionError):
            return self.send_error(400)
        with subprocess.Popen(["python.exe", "-I", "-u", "-c", WINDOWS_CLIENT,
                               self.server.key_path], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                proc.stdin.write(body)
                proc.stdin.close()
                status = proc.stdout.readline(12).strip()
                if not status.isdigit() or len(status) != 3:
                    return self.send_error(502)
                self.send_response(int(status))
                stream = req.get("stream") and status == b"200"
                self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
                self.send_header("Connection", "close")
                self.end_headers()
                while chunk := proc.stdout.read1(65536):
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass
            finally:
                if proc.poll() is None:
                    proc.terminate()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bind", required=True, type=ipaddress.IPv4Address)
    ap.add_argument("--port", type=int, default=18080)
    ap.add_argument("--windows-key-file", required=True)
    ap.add_argument("--env-file", required=True, type=Path)
    args = ap.parse_args()
    if not args.bind.is_private or args.bind.is_unspecified or args.bind.is_multicast:
        ap.error("Use the private WSL interface address")
    with ThreadingHTTPServer((str(args.bind), args.port), Relay) as server:
        key = secrets.token_urlsafe(32)
        server.auth = ("Bearer " + key).encode()
        server.key_path = args.windows_key_file
        fd = os.open(args.env_file, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w") as f:
                f.write("MODEL_API_KEY=" + key + "\n")
            signal.signal(signal.SIGTERM, lambda *_: exit_signal())
            print(f"Private Qwen endpoint http://{args.bind}:{args.port}/v1", flush=True)
            server.serve_forever()
        finally:
            args.env_file.unlink(missing_ok=True)


def exit_signal():
    raise SystemExit(0)


if __name__ == "__main__":
    main()
