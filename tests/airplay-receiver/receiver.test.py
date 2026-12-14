from contextlib import ExitStack
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest


PLUGIN = Path(__file__).resolve().parents[2] / "airplay-receiver"
RECEIVER = [sys.executable, "-B", str(PLUGIN / "receiver.py")]
ISOLATED = [sys.executable, "-B", "-c", '''
import os, sys
path = sys.argv.pop(1)
sys.path.insert(0, path)
import receiver
receiver.existing_uxplay = lambda _: False
receiver.START_TIMEOUT = float(os.environ.get("TEST_START_TIMEOUT", receiver.START_TIMEOUT))
sys.exit(receiver.main())
''', str(PLUGIN)]
DEFAULTS = dict(receiver_name="", pin_auth=True, max_fps="30", resolution="1920x1080",
                decoding="auto", audio=True, low_latency=False)
READY = "register_dnssd: advertised AirPlay service with \"Features\" code = 0x5\n"
ACCEPT = "raop_rtp_mirror starting mirroring\nraop_rtp_mirror accepting client\n"
FAKE = '''import json, os, signal, socket, sys
with socket.socket(socket.AF_UNIX) as conn:
    conn.connect(os.environ["FAKE_UXPLAY"])
    if os.environ.get("IGNORE_TERM"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    conn.sendall((json.dumps([os.getpid(), sys.argv[1:]]) + "\\n").encode())
    with conn.makefile("rb") as commands:
        for line in commands:
            if line == b"exit\\n":
                sys.exit(1)
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
'''


class ReceiverTest(unittest.TestCase):
    def setUp(self):
        resources = ExitStack()
        self.addCleanup(resources.close)
        self.enter = resources.enter_context
        root = self.enter(tempfile.TemporaryDirectory(prefix="airplay-test-"))
        self.dir = Path(root)
        self.display = self.enter(socket.socket(socket.AF_UNIX))
        self.display.bind(str(self.dir / "wayland-0"))
        self.fake = self.enter(socket.socket(socket.AF_UNIX))
        self.fake.bind(str(self.dir / "test-sender"))
        self.fake.listen()
        self.fake.settimeout(5)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=root, WAYLAND_DISPLAY="wayland-0",
                        PATH=root, FAKE_UXPLAY=str(self.dir / "test-sender"))
        self.command("uxplay", FAKE)
        self.command("gst-inspect-1.0", '''import os, sys
sys.exit(sys.argv[-1] in os.environ.get("MISSING_ELEMENTS", "").split())
''')

    def command(self, name, source):
        path = self.dir / name
        path.write_text(f"#!{sys.executable}\n{source}")
        path.chmod(0o700)

    def start(self, check_external=False, **settings):
        command = RECEIVER if check_external else ISOLATED
        proc = subprocess.Popen(command + ["serve", json.dumps(DEFAULTS | settings)], env=self.env,
                                stdout=subprocess.PIPE, bufsize=0)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(self.reap, proc)
        return proc

    def reap(self, proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)

    def event(self, proc, name):
        self.assertTrue(select.select([proc.stdout], [], [], 5)[0], f"Missing {name} event")
        line = proc.stdout.readline()
        self.assertTrue(line, f"Supervisor ended without {name}")
        value = json.loads(line)
        self.assertEqual(value["event"], name)
        return value

    def child(self):
        conn, _ = self.fake.accept()
        self.enter(conn)
        conn.settimeout(5)
        file = self.enter(conn.makefile("rb"))
        pid, args = json.loads(file.readline())
        return conn, pid, args

    def send(self, address, action):
        subprocess.run(RECEIVER + ["send", address, action], check=True, timeout=5)

    def ready(self, **settings):
        proc = self.start(**settings)
        address = self.event(proc, "control")["address"]
        self.event(proc, "starting")
        conn, pid, args = self.child()
        conn.sendall(READY.encode())
        frame = self.event(proc, "listening")
        return proc, address, conn, pid, args, frame

    def test_activation_negotiation_disconnect_rotation_and_stop(self):
        name = "L'hôte; $(false)"
        proc, addr, conn, pid, args, ready = self.ready(receiver_name=name, max_fps="60", resolution="1280x720",
                                                       decoding="software", audio=False, low_latency=True)
        self.assertEqual(ready["name"], name)
        self.assertEqual(args[args.index("-n") + 1], name)
        self.assertEqual(args[args.index("-rc") + 1], "/dev/null")
        self.assertEqual(args[args.index("-vs") + 1], "waylandsink")
        self.assertEqual(args[args.index("-fps") + 1], "60")
        self.assertEqual(args[args.index("-s") + 1], "1280x720@60")
        self.assertIn("-avdec", args)
        self.assertIn("-a", args)
        self.assertEqual(args[args.index("-vsync") + 1], "no")
        old_pin = args[args.index("-pin") + 1]
        self.assertEqual(args[-3:], ["-m", "-pin", old_pin])
        self.assertRegex(old_pin, r"^(?!0000)\d{4}$")
        self.assertEqual(ready["pin"], old_pin)

        conn.sendall(b"*** ERROR: Client Authentication Failure (client proof not validated)\n")
        self.assertEqual(self.event(proc, "pairing_failed"), {"event": "pairing_failed"})
        conn.sendall(b"connection request from Nina's iPhone (iPhone17,1) with deviceID = private-id\n")
        self.assertFalse(select.select([proc.stdout], [], [], 0.05)[0], "A request alone is not a stream")
        conn.sendall(ACCEPT.encode())
        self.assertEqual(self.event(proc, "connected")["device"], "Nina's iPhone (iPhone17,1)")
        conn.sendall(b"raop_rtp_mirror exiting TCP thread\n" + ACCEPT.encode())
        self.assertNotIn("device", self.event(proc, "listening"))
        self.assertIsNone(self.event(proc, "connected")["device"])

        self.send(addr, "rotate")
        self.assertNotIn("pin", self.event(proc, "starting"))
        second, _, args = self.child()
        self.assertEqual(conn.recv(1), b"")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        second.sendall(READY.encode())
        pin = self.event(proc, "listening")["pin"]
        self.assertEqual(args[-3:], ["-m", "-pin", pin])
        self.assertNotEqual(pin, old_pin)
        self.send(addr, "stop")
        self.assertEqual(self.event(proc, "ended"), {"event": "ended"})
        self.assertEqual(second.recv(1), b"")
        self.assertEqual(proc.wait(timeout=5), 0)

    def test_password_compatibility_rotates_the_digest_password(self):
        proc, addr, _conn, _pid, args, ready = self.ready(password_compatibility=True)
        code = ready["pin"]
        self.assertRegex(code, r"^\d{4}$")
        self.assertEqual(args[-3:], ["-m", "-pw", code])
        self.assertNotIn("-pin", args)

        self.send(addr, "rotate")
        self.assertNotIn("pin", self.event(proc, "starting"))
        conn, _, args = self.child()
        conn.sendall(READY.encode())
        replacement = self.event(proc, "listening")["pin"]
        self.assertEqual(args[-3:], ["-m", "-pw", replacement])
        self.assertNotEqual(replacement, code)
        self.send(addr, "stop")
        self.assertNotIn("error", self.event(proc, "ended"))

    def test_duplicate_and_force_stop_release_lock(self):
        self.env["IGNORE_TERM"] = "1"
        proc, addr, conn, _, args, ready = self.ready(pin_auth=False, password_compatibility=True, decoding="hardware")
        self.assertIsNone(ready["pin"])
        self.assertNotIn("-pin", args)
        self.assertNotIn("-pw", args)
        self.assertNotIn("-m", args)
        self.assertEqual(args[args.index("-vd") + 1], "vah264dec")
        self.assertEqual(self.event(self.start(), "ended")["error"], "duplicate")
        self.send(addr, "stop")
        self.assertNotIn("error", self.event(proc, "ended"))
        self.assertEqual(conn.recv(1), b"")
        self.env.pop("IGNORE_TERM")
        reopened, addr, *_ = self.ready()
        self.send(addr, "stop")
        self.assertNotIn("error", self.event(reopened, "ended"))

    def test_startup_errors_and_recovery_after_unexpected_exit(self):
        (self.dir / "uxplay").unlink()
        self.assertEqual(self.event(self.start(), "ended")["error"], "uxplay")
        self.command("uxplay", FAKE)
        self.assertEqual(self.event(self.start(receiver_name="-d"), "ended")["error"], "name")
        self.assertEqual(self.event(self.start(resolution="1080p; -d"), "ended")["error"], "settings")
        self.env["MISSING_ELEMENTS"] = "waylandsink"
        self.assertEqual(self.event(self.start(), "ended")["error"], "sink")
        self.env.pop("MISSING_ELEMENTS")
        proc = self.start()
        self.event(proc, "control")
        self.event(proc, "starting")
        conn, *_ = self.child()
        conn.sendall(b"*** ERROR: No DNS-SD Server found\nexit\n")
        self.assertEqual(self.event(proc, "ended")["error"], "discovery")
        proc, _, conn, *_ = self.ready()
        conn.sendall(b"exit\n")
        self.assertEqual(self.event(proc, "ended")["error"], "exited")
        proc, addr, *_ = self.ready()
        self.send(addr, "stop")
        self.assertNotIn("error", self.event(proc, "ended"))

    def test_cancel_during_startup_and_readiness_timeout(self):
        proc = self.start()
        addr = self.event(proc, "control")["address"]
        self.event(proc, "starting")
        conn, *_ = self.child()
        self.send(addr, "stop")
        self.assertNotIn("error", self.event(proc, "ended"))
        self.assertEqual(conn.recv(1), b"")

        self.env["TEST_START_TIMEOUT"] = "0.5"
        proc = self.start()
        self.event(proc, "control")
        self.event(proc, "starting")
        conn, *_ = self.child()
        self.assertEqual(self.event(proc, "ended")["error"], "timeout")
        self.assertEqual(conn.recv(1), b"")

    def test_owner_pipe_and_supervisor_loss_do_not_leave_uxplay(self):
        proc, _, conn, pid, *_ = self.ready()
        proc.stdout.close()
        self.assertEqual(proc.wait(timeout=5), 0)
        self.assertEqual(conn.recv(1), b"")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        proc, _, conn, *_ = self.ready()
        proc.send_signal(signal.SIGKILL)
        self.assertEqual(conn.recv(1), b"")

    def test_external_receiver_is_not_adopted_or_killed(self):
        binary = self.dir / "other" / "uxplay"
        binary.parent.mkdir()
        shutil.copyfile(shutil.which("sleep"), binary)
        binary.chmod(0o700)
        external = subprocess.Popen([str(binary), "10"])
        self.addCleanup(self.reap, external)
        self.assertEqual(self.event(self.start(check_external=True), "ended")["error"], "duplicate")
        self.assertIsNone(external.poll())


if __name__ == "__main__":
    unittest.main()
