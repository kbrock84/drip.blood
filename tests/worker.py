"""Black-box Linux tests against the real Blood CLI, daemon and two durable stores."""
import json
import os
import shutil
import socket
import sqlite3
import subprocess as sp
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from select import select


DRIP = Path(__file__).resolve().parents[1] / ".blood" / "drip"


class Worker(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / ".drip"
        self.sock = str(self.data / "control.sock")
        self.worker = None
        self.addCleanup(self.stop)
        self.cli("init")

    def cli(self, *args, ok=True):
        r = sp.run([DRIP, *args], cwd=self.root, text=True, capture_output=True, timeout=6)
        self.assertEqual(r.returncode, 0 if ok else 1, (args, r.stdout, r.stderr))
        return json.loads(r.stdout) if r.stdout else None

    def launch(self, fault=""):
        self.worker = sp.Popen([DRIP, "serve"], cwd=self.root, stderr=sp.PIPE, bufsize=0,
                               env={**os.environ, "DRIP_TEST_FAULT": fault})
        for _ in range(200):
            if self.worker.poll() is not None:
                self.fail(self.worker.stderr.read())
            if os.path.exists(self.sock):
                try:
                    if self.cli("ping")["ok"]:
                        return
                except AssertionError:
                    pass  # stale socket between SIGKILL and the new listener
            time.sleep(0.01)
        self.fail("worker did not start")

    def stop(self, kill=False):
        p = self.worker
        if p is None:
            return
        if kill:
            p.kill()
        else:
            p.terminate()
        try:
            rc = p.wait(timeout=4)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        finally:
            p.stderr.close()
            self.worker = None
        self.assertEqual(rc, -9 if kill else 0)

    def crash(self, fault):
        self.launch(fault)
        self.trigger_crash(fault)

    def trigger_crash(self, fault):
        # Disconnect before the reply, as a client might after sending a start.
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(self.sock)
            s.sendall(b'{"v":"task/v1","op":"start","id":"a","input":"hello"}\n')
        deadline = time.monotonic() + 4
        while True:
            self.assertTrue(select([self.worker.stderr], [], [], max(0, deadline - time.monotonic()))[0])
            line = self.worker.stderr.readline()
            self.assertTrue(line, "unexpected worker exit")
            if line.strip() == f"paused {fault}".encode():
                break
        self.stop(kill=True)

    def status(self, key="a"):
        return self.cli("status", key)["task"]

    def check_bills(self, expected):
        self.stop()
        for name in ("worker", "provider"):
            with closing(sqlite3.connect(f"file:{self.data}/{name}.db?mode=ro", uri=True)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                if name == "provider":
                    self.assertEqual(db.execute("SELECT id FROM bill ORDER BY serial").fetchall(),
                                     [(key,) for key in expected])

    def test_kill_after_acceptance(self):
        self.crash("accepted")
        self.launch()
        result = self.status()
        self.assertEqual((result["state"], result["receipt"], result["result"]), ("done", "sim-1", 5))
        self.assertEqual(self.cli("start", "a", "hello")["task"], result)
        self.assertEqual(self.cli("start", "a", "changed", ok=False)["error"], "conflict")
        self.assertEqual(self.cli("cancel", "a", ok=False)["error"], "too_late")
        self.stop()
        self.launch()
        events = self.cli("events", "a")["events"]
        self.assertEqual([e["state"] for e in events], ["queued", "pending", "done"])
        self.assertEqual(self.cli("events", "a", "1")["events"], events[1:])
        self.check_bills(["a"])

    def test_mismatched_receipt_refuses_startup(self):
        self.crash("accepted")
        # Keep the serial, ID, delay and byte count identical to the real bill.
        with closing(sqlite3.connect(self.data / "provider.db")) as db:
            with db:
                changed = db.execute("UPDATE bill SET input='other' WHERE serial=1 AND id='a'")
                self.assertEqual(changed.rowcount, 1)
        self.cli("serve", ok=False)
        with closing(sqlite3.connect(self.data / "worker.db")) as db:
            self.assertEqual(db.execute("SELECT state FROM task WHERE id='a'").fetchone(), ("pending",))
        self.check_bills(["a"])

    def test_lost_start_reply(self):
        self.crash("queued")
        self.launch()
        self.assertEqual(self.cli("start", "a", "hello")["task"]["state"], "done")
        self.check_bills(["a"])

    def test_uncertain_intent_pauses(self):
        self.crash("intent")
        self.launch()
        self.assertEqual(self.status()["state"], "unknown")
        self.assertEqual(self.cli("start", "b", "world", ok=False)["error"], "paused")
        self.check_bills([])

    def test_lookup_returns_later(self):
        self.crash("accepted")
        self.launch("unavailable")
        self.assertEqual(self.status()["state"], "unknown")
        self.stop()
        self.launch()
        self.assertEqual(self.status()["state"], "done")
        self.check_bills(["a"])

    def test_duplicate_clients(self):
        self.launch()
        with ThreadPoolExecutor(max_workers=8) as clients:
            replies = list(clients.map(lambda _: self.cli("start", "a", "Å"), range(16)))
        self.assertTrue(all(reply["ok"] for reply in replies))
        self.assertEqual(self.status()["result"], 2)
        self.check_bills(["a"])

    def test_delayed_start_and_cancel_survive_restart(self):
        self.launch()
        self.cli("start", "a", "skip", "60000")
        self.assertEqual(self.cli("cancel", "a")["task"]["state"], "cancelled")
        self.cli("start", "b", "later", "600")
        self.stop(kill=True)
        self.launch()
        time.sleep(0.8)
        self.assertEqual(self.status()["state"], "cancelled")
        self.assertEqual(self.status("b")["state"], "done")
        self.check_bills(["b"])

    def test_single_owner_and_missing_volume(self):
        self.launch()
        self.cli("serve", ok=False)
        self.cli("init", ok=False)
        self.assertTrue(self.cli("ping")["ok"])
        self.stop()
        (self.data / "worker.db").rename(self.root / "saved.db")
        self.cli("serve", ok=False)
        self.assertFalse((self.data / "worker.db").exists())

    def test_restore_before_start_fails_closed(self):
        backup = self.root / "old.db"
        shutil.copyfile(self.data / "worker.db", backup)
        self.launch()
        self.cli("start", "a", "bill me once")
        self.assertEqual(self.status()["state"], "done")
        self.stop()
        shutil.copyfile(backup, self.data / "worker.db")
        (self.data / "confirmed").write_text("0")  # only provider can detect this rollback
        self.cli("serve", ok=False)
        self.check_bills(["a"])

    def test_restore_before_cancel_fails_closed(self):
        self.launch()
        self.cli("start", "a", "cancel me", "60000")
        self.stop()
        backup = self.root / "queued.db"
        shutil.copyfile(self.data / "worker.db", backup)
        self.launch()
        self.cli("cancel", "a")
        self.stop()
        shutil.copyfile(backup, self.data / "worker.db")
        self.cli("serve", ok=False)
        self.check_bills([])

    def test_paused_queue_with_prior_receipt(self):
        self.launch()
        self.cli("start", "first", "already billed")
        self.assertEqual(self.status("first")["receipt"], "sim-1")
        self.cli("start", "later", "queued", "2500")
        self.stop()
        self.launch("accepted")
        self.trigger_crash("accepted")
        self.launch("unavailable")
        self.assertFalse(self.cli("ping")["dispatch"])
        time.sleep(2.6)
        self.assertEqual(self.status("later")["state"], "queued")
        self.stop()
        self.launch()
        self.assertEqual(self.status()["receipt"], "sim-2")
        self.assertEqual(self.status("later")["receipt"], "sim-3")
        self.check_bills(["first", "a", "later"])

    def test_socket_boundary(self):
        self.launch()
        self.assertEqual(os.stat(self.sock).st_mode & 0o777, 0o600)
        with socket.socket(socket.AF_UNIX) as slow:
            slow.connect(self.sock)
            slow.sendall(b'{')
            self.assertTrue(self.cli("ping")["ok"])
        for message in [b"garbage", b"x" * 8192, b'{"v":"task/v2","op":"ping"}']:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(2)
                s.connect(self.sock)
                s.sendall(message + b"\n")
                self.assertFalse(json.loads(s.recv(4096))["ok"])
        self.check_bills([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
