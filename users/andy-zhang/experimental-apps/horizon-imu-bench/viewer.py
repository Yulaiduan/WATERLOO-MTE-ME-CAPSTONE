"""Run python viewer.py [--ssh horizon | --demo] [--device /dev/ttyACM0].
Serve localhost:8765. Input is Q14 xyzw serial at 460800 or 115200 baud. Output is relative
orientation in degrees, host arrival rate and last status. Bench display only.
"""
import argparse
import sys
import webbrowser
from urllib.request import urlopen
from urllib.error import URLError
import collections
import json
import math
from pathlib import Path
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

READER = Path(__file__).with_name("serial_reader.py").read_bytes()
URL = "http://127.0.0.1:8765/"
PAGE = Path(__file__).with_name("index.html").read_bytes()
lock = threading.Lock()
times = collections.deque(maxlen=401)
remote_times = collections.deque(maxlen=401)
state = dict(remote_hz=0, remote_max_gap_ms=0, q=None, seq=None, quality=None, status="Connecting to serial host", demo=False, samples=0, source="Horizon", jumps=0, errors=0, max_gap_ms=0, last_note="")


def ingest(line):
    if line.startswith("#"):
        with lock:
            message = line[1:].strip()[:140]
            state.update(status=message, last_note=message)
            if "error" in message or "failed" in message or "retrying" in message:
                state["errors"] += 1
        return
    try:
        remote_ns = None
        if line.startswith("@"):
            field, line = line.split(" ", 1)
            remote_ns = int(field[1:])
        tag, *fields = line.strip().split(",")
        if tag != "Q" or len(fields) != 6:
            return
        seq, *q, quality = map(int, fields)
        norm = math.hypot(*q)
        if not (14000 < norm < 18500 and 0 <= seq <= 255 and 0 <= quality <= 3):
            return
        with lock:
            now = time.monotonic()
            if times:
                state["max_gap_ms"] = max(state["max_gap_ms"], round(1000*(now-times[-1]), 2))
                if (state["seq"]+1) % 256 != seq:
                    state["jumps"] += 1
            if times and now - times[-1] >= .5:
                times.clear()
            if remote_ns is not None:
                if remote_times and remote_ns <= remote_times[-1]:
                    remote_times.clear()
                if remote_times:
                    gap = (remote_ns-remote_times[-1])/1e6
                    state["remote_max_gap_ms"] = max(state["remote_max_gap_ms"], round(gap,2))
                    if gap >= 500:
                        remote_times.clear()
                remote_times.append(remote_ns)
                if len(remote_times)>1:
                    state["remote_hz"] = round(1e9*(len(remote_times)-1)/(remote_times[-1]-remote_times[0]),1)
            times.append(now)
            state["samples"] += 1
            state.update(seq=seq, q=[v/norm for v in q], quality=quality, status="Receiving frames")
    except (ValueError, OverflowError):
        return


def snapshot():
    with lock:
        age = time.monotonic() - times[-1] if times else None
        span = times[-1]-times[0] if times else 0
        rate = (len(times)-1)/span if span and age < 0.5 else 0
        result = dict(state, age=age, hz=round(rate, 1))
        if not rate:
            result["remote_hz"] = 0
        if age is not None and age >= .5 and result["status"] == "Receiving frames":
            result["status"] = "Stream paused. Waiting for a fresh orientation frame."
        return result


def simulate():
    i = 0
    while True:
        a = time.monotonic()
        x, y = .28*math.sin(a), .38*math.sin(.7*a)
        z = a*.19
        c, s = math.cos, math.sin
        q = (s(x)*c(y)*c(z)-c(x)*s(y)*s(z), c(x)*s(y)*c(z)+s(x)*c(y)*s(z),
             c(x)*c(y)*s(z)-s(x)*s(y)*c(z), c(x)*c(y)*c(z)+s(x)*s(y)*s(z))
        ingest(f"Q,{i%256}," + ",".join(str(round(v*16384)) for v in q) + ",3")
        i += 1
        time.sleep(.02)


stop = threading.Event()


def serial(args):
    cmd = ["python3", "-u", "-", args.device, str(args.baud)]
    if args.ssh:
        cmd = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
               args.ssh, *cmd]
    while not stop.is_set():
        try:
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
                try:
                    proc.stdin.write(READER)
                    proc.stdin.close()
                    for line in proc.stdout:
                        if stop.is_set():
                            break
                        ingest(line.decode("utf-8", "replace"))
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                error = f"Reader exited ({proc.wait()}). Check SSH and the terminal. Retrying."
        except OSError as exc:
            error = str(exc)
        with lock:
            state.update(status=error)
        stop.wait(5)


class BenchServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR can create two listeners for the same port.
    allow_reuse_address = sys.platform != "win32"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            body, mime = PAGE, "text/html; charset=utf-8"
        elif self.path == "/data":
            body, mime = json.dumps(snapshot()).encode(), "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ssh")
    group.add_argument("--demo", action="store_true")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--baud", type=int, choices=[115200,460800], default=460800)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if args.device != "auto" and not re.fullmatch(r"/dev/(?:ttyACM[0-9]+|pts/[0-9]+|serial/by-id/[\w.:-]+)", args.device):
        parser.error("Expected a Linux ACM, serial/by-id or PTY device")
    if args.ssh and not re.fullmatch(r"[\w][\w.@-]*", args.ssh):
        parser.error("Expected user@host")
    state.update(baud=args.baud, demo=args.demo, source="Simulation" if args.demo else args.ssh or "Local serial")
    try:
        server = BenchServer(("127.0.0.1", 8765), Handler)
    except OSError as exc:
        try:
            with urlopen(URL, timeout=2) as response:
                if response.read(len(PAGE)+1) != PAGE:
                    raise ValueError("Different page")
            with urlopen(URL+"data", timeout=2) as response:
                existing = json.load(response)
                if existing["source"] != state["source"] or existing["device"] != args.device or existing.get("baud") != args.baud:
                    raise ValueError("Another mode is running")
        except (OSError, ValueError, KeyError, URLError):
            sys.exit(f"Cannot start IMU bench on port 8765. Close the other service or mode. {exc}")
        print("Already running at", URL)
        if args.open:
            webbrowser.open(URL)
        sys.exit(0)
    state["device"] = args.device
    with server:
        worker = threading.Thread(target=simulate if args.demo else serial,
                                  args=() if args.demo else (args,), daemon=True)
        worker.start()
        def ready():
            try:
                with urlopen(URL, timeout=4) as response:
                    if response.read() != PAGE:
                        raise ValueError("Unexpected dashboard")
                print("Ready:", URL, "  Ctrl+C stops the viewer.", flush=True)
                if args.open:
                    webbrowser.open(URL)
            except (OSError, ValueError) as exc:
                print("Readiness failed:", exc, flush=True)
                server.shutdown()
        threading.Thread(target=ready, daemon=True).start()
        try:
            server.serve_forever()
            sys.exit(1)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            if not args.demo:
                worker.join(timeout=4)
