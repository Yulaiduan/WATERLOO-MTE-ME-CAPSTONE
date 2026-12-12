"""Run python3 serial_reader.py [auto|/dev/...] [baud] on the Linux serial host.

Read one ST-LINK VCP at 460800 or 115200 baud, 8N1, prefix frame lines with @Linux-monotonic-ns and output # status.
No packages required. Explicit device selection is for known ports and PTY tests.
This does not identify the target MCU or prove the peripheral wiring.
"""
import fcntl
import os
from pathlib import Path
import select
import sys
import termios
import time
import tty


def status(message):
    print("# " + message, flush=True)


def discover():
    candidates = []
    for port in Path("/sys/class/tty").glob("ttyACM*"):
        for parent in port.resolve().parents:
            if not (parent / "idVendor").exists():
                continue
            vendor = (parent / "idVendor").read_text().strip()
            product = (parent / "product").read_text().upper().replace("-", "") if (parent / "product").exists() else ""
            if vendor == "0483" and "STLINK" in product:
                candidates.append("/dev/" + port.name)
            break
    if len(candidates) > 1:
        raise RuntimeError("Multiple ST-LINK ports. Select a verified port with --device.")
    if not candidates:
        raise RuntimeError("No ST-LINK serial port on Horizon. Check the data cable at CN1.")
    return candidates[0]


def stream(device, baud):
    fd = os.open(device, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        attrs = termios.tcgetattr(fd)
        tty.setraw(fd, termios.TCSANOW)
        try:
            conf = termios.tcgetattr(fd)
            conf[2] = (conf[2] | termios.CLOCAL | termios.CREAD) & ~(termios.CRTSCTS | termios.HUPCL)
            conf[4] = conf[5] = {460800: termios.B460800, 115200: termios.B115200}[baud]
            termios.tcsetattr(fd, termios.TCSANOW, conf)
            status(f"{device} open at {baud}. Waiting for Q14 frames.")
            pending = b""
            while True:
                if not select.select([fd], [], [], 3)[0]:
                    status(f"{device} open. No serial bytes in 3 seconds.")
                    continue
                data = os.read(fd, 4096)
                if not data:
                    raise OSError("Serial port disconnected")
                *lines, pending = (pending + data).split(b"\n")
                for line in lines:
                    if len(line) <= 180 and line.startswith((b"Q,", b"#")):
                        prefix = f"@{time.monotonic_ns()} " if line.startswith(b"Q,") else ""
                        print(prefix + line.rstrip(b"\r").decode("ascii", "replace"), flush=True)
                if len(pending) > 180:
                    pending = b"!"
        finally:
            try:
                termios.tcsetattr(fd, termios.TCSANOW, attrs)
            except termios.error:
                pass
    finally:
        os.close(fd)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "auto"
    baud = int(sys.argv[2]) if len(sys.argv) > 2 else 460800
    while True:
        try:
            stream(discover() if target == "auto" else target, baud)
        except BrokenPipeError:
            break
        except PermissionError:
            status("Serial access denied. Check permissions for the Jetson login.")
        except BlockingIOError:
            status("Port busy. Close the other serial reader.")
        except (OSError, RuntimeError, termios.error) as exc:
            status(str(exc))
        time.sleep(3)
