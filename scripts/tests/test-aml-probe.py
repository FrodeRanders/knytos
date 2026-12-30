#!/usr/bin/env python3
"""Qualify pinned-source isolation and actual launcher timeout/interruption."""
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("aml_probe", ROOT / "scripts/run-aml-probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class Probe(unittest.TestCase):
    def test_archive_uses_exact_commit_and_rejects_changed_pin(self):
        with tempfile.TemporaryDirectory(prefix="aml-pin-") as temporary:
            root = Path(temporary)
            source = root / "git"
            source.mkdir()
            subprocess.run(["git", "init", "-q", source], check=True)
            (source / "input.c").write_text("reviewed\n")
            subprocess.run(["git", "-C", source, "add", "input.c"], check=True)
            subprocess.run(["git", "-C", source, "-c", "user.name=AML fixture",
                            "-c", "user.email=fixture@localhost", "-c", "commit.gpgsign=false",
                            "-c", "core.hooksPath=/dev/null", "commit", "-qm", "fixture"], check=True)
            revision = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
            archive = subprocess.check_output(["git", "-C", source, "archive", "--format=tar", revision])
            pin = root / "pin"
            pin.mkdir()
            lock = f'revision = "{revision}"\narchive_sha256 = "{hashlib.sha256(archive).hexdigest()}"\n'
            (pin / "source.lock").write_text(lock)
            (source / "input.c").write_text("unreviewed working tree\n")
            (source / "unexpected.c").write_text("untracked\n")
            with patch.object(probe, "PROBE", pin):
                probe.materialize(source, root / "accepted")
                self.assertEqual((root / "accepted/input.c").read_text(), "reviewed\n")
                self.assertFalse((root / "accepted/unexpected.c").exists())
                (pin / "source.lock").write_text(lock.replace(hashlib.sha256(archive).hexdigest(), "0" * 64))
                with self.assertRaises(ValueError):
                    probe.materialize(source, root / "rejected")
                self.assertFalse((root / "rejected").exists())

    def test_supplied_inputs_are_bounded_snapshots_with_original_hashes(self):
        with tempfile.TemporaryDirectory(prefix="aml-input-") as temporary:
            root = Path(temporary)
            source = root / "source.aml"
            source.write_bytes(b"a" * 36)
            output = root / "output"
            output.mkdir()
            snapshots, identities = probe.snapshot_inputs([source], output)
            source.write_bytes(b"b" * 36)
            self.assertEqual(snapshots[0].read_bytes(), b"a" * 36)
            self.assertEqual(identities[snapshots[0].name]["sha256"], hashlib.sha256(b"a" * 36).hexdigest())
            source.write_bytes(b"x" * 65537)
            with self.assertRaises(RuntimeError):
                probe.snapshot_inputs([source], output)
            with self.assertRaises(RuntimeError):
                probe.snapshot_inputs([source] * 257, output)

    def launch(self, *, interrupt):
        children = []
        real_popen = subprocess.Popen

        def start(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            children.append(child)
            if interrupt:
                original_wait = child.wait

                def interrupted_wait(*args, **kwargs):
                    child.wait = original_wait
                    raise KeyboardInterrupt()

                child.wait = interrupted_wait
            return child

        with tempfile.TemporaryDirectory(prefix="aml-worker-") as temporary:
            with patch.object(probe.subprocess, "Popen", start):
                expected = KeyboardInterrupt if interrupt else subprocess.TimeoutExpired
                with self.assertRaises(expected):
                    probe.run([sys.executable, "-c", "import time; time.sleep(30)"],
                              Path(temporary) / "worker.log", timeout=0.1)
            self.assertEqual(len(children), 1)
            self.assertIsNotNone(children[0].returncode)
            self.assertLess(children[0].returncode, 0)
            with self.assertRaises(ChildProcessError):
                os.waitpid(children[0].pid, os.WNOHANG)

    def test_timed_out_child_is_terminated_and_reaped(self):
        self.launch(interrupt=False)

    def test_interruption_retains_child_through_termination_and_reap(self):
        self.launch(interrupt=True)


if __name__ == "__main__":
    unittest.main()
