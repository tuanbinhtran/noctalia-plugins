#!/usr/bin/env python3
import ctypes
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import resource
import secrets
import selectors
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
import tty
import unicodedata


class ReceiverError(Exception):
    pass


READY = "register_dnssd: advertised AirPlay service"
MIRROR_START = "raop_rtp_mirror starting mirroring"
MIRROR_ACCEPT = "raop_rtp_mirror accepting client"
DISCONNECT = (
    "raop_rtp_mirror exiting TCP thread", "video_reset: type = RTP_Shutdown",
    "Open connections: 0", "***ERROR lost connection with client",
    "*** ERROR lost connection with client",
)
DEVICE = re.compile(r"connection request from (.+) \(([^()]*)\) with deviceID = .+")
HW_DECODERS = ("vah264dec", "vaapih264dec", "nvh264dec", "nvh264sldec", "v4l2slh264dec", "v4l2h264dec", "vulkanh264dec")
START_TIMEOUT = 10
STOP_TIMEOUT = 2


def emit(event, **data):
    print(json.dumps(dict(event=event, **data), ensure_ascii=True), flush=True)


def unsafe_char(char):
    return unicodedata.category(char).startswith("C") or char in "\u2028\u2029"


def receiver_name(value):
    if not isinstance(value, str) or any(map(unsafe_char, value)):
        raise ReceiverError("name")
    name = value.strip()
    if not name:
        # RAOP prepends 12 hex digits and an '@' to the 63-byte DNS label.
        return socket.gethostname().encode()[:50].decode(errors="ignore")
    if name.startswith("-") or len(name.encode()) > 50:
        raise ReceiverError("name")
    return name


def inspect_element(element):
    try:
        return subprocess.run(["gst-inspect-1.0", "--exists", element], timeout=3,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except FileNotFoundError:
        raise ReceiverError("gst_tools") from None
    except subprocess.TimeoutExpired:
        return False


def receiver_args(config, name):
    fps, resolution, decoding = (config[key] for key in ("max_fps", "resolution", "decoding"))
    if (fps not in ("30", "60") or resolution not in ("1280x720", "1920x1080", "2560x1440")
            or decoding not in ("auto", "hardware", "software")):
        raise ReceiverError("settings")
    # Ignore the user's standalone UxPlay config: it can enable recording, change auth, etc.
    args = ["-rc", "/dev/null", "-n", name, "-nh", "-vs", "waylandsink", "-d", "1",
            "-fps", fps, "-s", f"{resolution}@{fps}", "-nofreeze"]
    for element, error in (("waylandsink", "sink"), ("h264parse", "parser")):
        if not inspect_element(element):
            raise ReceiverError(error)
    if decoding == "software":
        if not inspect_element("avdec_h264"):
            raise ReceiverError("software")
        args.append("-avdec")
    elif decoding == "hardware":
        decoder = next((element for element in HW_DECODERS if inspect_element(element)), None)
        if decoder is None:
            raise ReceiverError("hardware")
        args.extend(("-vd", decoder))
    if config["audio"] is False:
        args.append("-a")
    if config["low_latency"] is True:
        args.extend(("-vsync", "no"))
    return args


def new_pin(previous):
    # UxPlay rejects numeric zero, even when passed as '0000'.
    number = 1 + secrets.randbelow(9998 if previous else 9999)
    if previous and number >= int(previous):
        number += 1
    return f"{number:04d}"


class MirrorLog:
    def __init__(self, name, pin):
        self.name = name
        self.pin = pin
        self.phase = "starting"
        self.error = "startup"
        self.negotiated = False
        self.candidate = None
        self.candidate_at = float("-inf")

    def status(self, phase, **data):
        self.phase = phase
        emit(phase, name=self.name, pin=self.pin, **data)

    def line(self, line):
        if self.phase == "starting":
            if line.startswith(READY):
                self.status("listening")
            elif "kDNSServiceErr_NameConflict" in line:
                self.error = "duplicate"
            elif line.startswith("*** ERROR:") and any(text in line for text in ("DNS-SD", "dnssd_", "DNSServiceRegister")):
                self.error = "discovery"
            return
        if self.pin and self.phase == "listening" and line.startswith((
                "*** ERROR: Client Authentication Failure", "*** ERROR: pair-pin-setup (step 3): client authentication failed")):
            emit("pairing_failed")
            return
        video_error = line.startswith("GStreamer error (video):")
        if video_error and "Output window was closed" not in line:
            raise ReceiverError("video")
        if video_error or line.startswith(DISCONNECT):
            self.candidate = None
            self.candidate_at = float("-inf")
            self.negotiated = False
            if self.phase == "connected":
                self.status("listening")
        elif self.phase != "connected":
            if line.startswith("connection request from ") and (match := DEVICE.fullmatch(line)):
                name, model = ("".join(c for c in value if not unsafe_char(c)).strip()[:80] for value in match.groups())
                candidate = f"{name} ({model})" if name and model else name or model
                now = time.monotonic()
                if now - self.candidate_at <= 10 and self.candidate != candidate:
                    candidate = None
                self.candidate, self.candidate_at = candidate, now
            elif line == MIRROR_START:
                self.negotiated = True
            elif self.negotiated and line == MIRROR_ACCEPT:
                self.status("connected", device=self.candidate if time.monotonic() - self.candidate_at <= 10 else None)


def existing_uxplay(executable):
    for entry in os.scandir("/proc"):
        if not entry.name.isdecimal():
            continue
        try:
            exe = os.readlink(entry.path + "/exe").removesuffix(" (deleted)")
            if exe == executable or os.path.basename(exe) == "uxplay":
                return True
        except OSError:
            continue
    return False


def launch(args, terminal, lock):
    parent = os.getpid()
    prctl = ctypes.CDLL(None).prctl

    def die_with_supervisor():
        # This helper is single-threaded. Cover an abrupt exit as well as host teardown.
        if prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:  # PR_SET_PDEATHSIG
            os._exit(1)

    return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=terminal, stderr=terminal,
                            preexec_fn=die_with_supervisor, pass_fds=(lock,))


def stop_receiver(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def monitor(output, control, log):
    deadline = time.monotonic() + START_TIMEOUT
    buffer = b""
    with selectors.DefaultSelector() as sel:
        sel.register(output, selectors.EVENT_READ, "uxplay")
        sel.register(control, selectors.EVENT_READ, "control")
        # The write end wakes on EPOLLERR when Noctalia closes its read end.
        if stat.S_ISFIFO(os.fstat(sys.stdout.fileno()).st_mode):
            sel.register(sys.stdout, selectors.EVENT_READ, "owner")
        while True:
            timeout = max(0, deadline - time.monotonic()) if log.phase == "starting" else None
            events = sel.select(timeout)
            for key, _ in events:
                if key.data == "owner":
                    return "owner"
                if key.data == "control":
                    data, credentials, _, _ = control.recvmsg(8, socket.CMSG_SPACE(12))
                    if any(level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS
                           and struct.unpack("3i", value)[1] == os.getuid() for level, kind, value in credentials):
                        if data == b"stop" or (data == b"rotate" and log.pin and log.phase != "starting"):
                            return data.decode()
                    continue
                try:
                    chunk = os.read(output, 16384)
                except OSError as error:
                    if error.errno != errno.EIO:  # Linux PTY EOF
                        raise
                    chunk = b""
                if not chunk:
                    raise ReceiverError("exited" if log.phase != "starting" else log.error)
                *lines, buffer = (buffer + chunk).split(b"\n")
                for line in lines:
                    if line.startswith(b"audio progress"):
                        line = line.rsplit(b"\r", 1)[-1]
                    log.line(line.decode(errors="replace"))
                if len(buffer) > 65536:
                    buffer = b""
            if log.phase == "starting" and time.monotonic() >= deadline:
                raise ReceiverError("timeout" if log.error == "startup" else log.error)


def supervise(config):
    executable = shutil.which("uxplay")
    if not executable:
        raise ReceiverError("uxplay")
    path = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    if not path.is_absolute() or not path.is_dir() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise ReceiverError("runtime")
    display = os.environ.get("WAYLAND_DISPLAY")
    if not display or not (path / display).is_socket():
        raise ReceiverError("wayland")
    name = receiver_name(config["receiver_name"])

    try:
        fd = os.open(path / "noctalia-airplay-receiver.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    except OSError:
        raise ReceiverError("runtime") from None
    with os.fdopen(fd, "wb") as lock, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as control:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReceiverError("duplicate") from None
        if existing_uxplay(os.path.realpath(executable)):
            raise ReceiverError("duplicate")
        args = [executable, *receiver_args(config, name)]
        address = "noctalia-airplay-" + secrets.token_hex(16)
        control.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        control.bind("\0" + address)
        emit("control", address=address, name=name)
        emit("starting", name=name)
        pin = None
        auth_flag = "-pw" if config.get("password_compatibility") is True else "-pin"
        while True:
            pin = new_pin(pin) if config["pin_auth"] is not False else None
            master, terminal = pty.openpty()
            try:
                try:
                    tty.setraw(terminal)  # A TTY makes UxPlay line-buffer its logs without stdbuf.
                    # A fresh device ID prevents iOS from reusing trust for an earlier PIN.
                    proc = launch(args + (["-m", auth_flag, pin] if pin else []), terminal, lock.fileno())
                finally:
                    os.close(terminal)
                try:
                    action = monitor(master, control, MirrorLog(name, pin))
                    if action == "rotate":
                        emit("starting", name=name)
                finally:
                    stop_receiver(proc)
            finally:
                os.close(master)
            if action != "rotate":
                return action


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "send" and sys.argv[3] in ("stop", "rotate"):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as control:
                control.settimeout(1)
                control.sendto(sys.argv[3].encode(), "\0" + sys.argv[2])
            return 0
        except OSError:
            return 1
    if len(sys.argv) != 3 or sys.argv[1] != "serve":
        return 2
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    try:
        if supervise(json.loads(sys.argv[2])) == "owner":
            return 0
    except ReceiverError as error:
        emit("ended", error=str(error))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        emit("ended", error="supervisor")
    else:
        emit("ended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
