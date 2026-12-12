"""Run python test_transport.py horizon to check the SSH reader without a board.

The input is a configured SSH alias for Linux with Python 3. An isolated PTY
produces synthetic Q14 frames, followed by silence. Prints checks, no HTTP or
physical serial access. This test does not time a real UART or validate wiring.
"""
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import viewer

WRITER = """
import os, pty, time, tty
master, slave = pty.openpty()
tty.setraw(slave)
print(os.ttyname(slave), flush=True)
input()
os.write(master, b'Q,1,0,0,0,0,0\\n' + b'x' * 300 + b'\\n')
for i in range(30):
    os.write(master, f'Q,{i},0,0,11585,11585,3\\r\\n'.encode())
    time.sleep(.02)
input()
"""
if __name__ == "__main__":
    host, = sys.argv[1:]
    with subprocess.Popen(["ssh", "-T", "-o", "BatchMode=yes", host,
                           "timeout 25s python3 -u -c '" + WRITER.replace("'", "'\\''") + "'"],
                          stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True) as writer:
        device = writer.stdout.readline().strip()
        assert device.startswith("/dev/pts/"), device
        worker = threading.Thread(target=viewer.serial, args=(SimpleNamespace(ssh=host, device=device, baud=460800),), daemon=True)
        worker.start()
        end = time.monotonic() + 10
        while "open at" not in viewer.snapshot()["status"]:
            assert time.monotonic() < end, viewer.snapshot()
            time.sleep(.05)
        writer.stdin.write("start\n")
        writer.stdin.flush()
        while viewer.snapshot()["samples"] < 30:
            assert time.monotonic() < end, viewer.snapshot()
            time.sleep(.02)
        result = viewer.snapshot()
        assert result["seq"] == 29 and result["samples"] == 30
        assert abs(result["q"][2] - .5 ** .5) < .0001 and result["quality"] == 3
        print("30/30 synthetic frames, +90 deg yaw, host rate", result["hz"], "Hz")
        time.sleep(.65)
        assert viewer.snapshot()["hz"] == 0 and viewer.snapshot()["age"] > .5
        print("Stale detection passed")
        viewer.stop.set()
        writer.stdin.write("done\n")
        writer.stdin.flush()
        worker.join(5)
        assert not worker.is_alive()
