#!/usr/bin/env python3
"""Require ordered, complete native guard evidence and fail negative controls."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("guard", Path(__file__).resolve().parents[1] / "run-boot-guard-test.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
BANNER = b"KNYTOS_BOOT_GUARD public-fixture\n"
SELECTED = b"KNYTOS_BOOT_GUARD selected policy=7\n"
ENTERED = b"KNYTOS_BOOT_SENTINEL entered\n"


class Results(unittest.TestCase):
    def test_complete_ordered_positive(self):
        success = BANNER + SELECTED + ENTERED
        for length in range(len(success)):
            self.assertFalse(guard.observed_result(success[:length], "success"))
        self.assertTrue(guard.observed_result(success, "success"))
        self.assertTrue(guard.observed_result(success.replace(b"\n", b"\r\n"), "success"))
        for invalid in (SELECTED + ENTERED, BANNER + ENTERED, BANNER + ENTERED + SELECTED, success + b"PANIC"):
            with self.assertRaises(RuntimeError):
                guard.observed_result(invalid, "success")

    def test_no_result_from_silence_or_unrelated_failure(self):
        for expected in guard.CASES.values():
            self.assertFalse(guard.observed_result(b"", expected))
            self.assertFalse(guard.observed_result(b"QEMU failed\n", expected))
            with self.assertRaises(RuntimeError):
                guard.observed_result(b"PANIC unrelated error\n", expected)

    def test_rejection_requires_entry_exact_reason_and_terminal_marker(self):
        for expected in set(guard.CASES.values()) - {"success", "firmware"}:
            reason = expected
            rejected = b"KNYTOS_BOOT_GUARD rejected " + reason.encode() + b"\n"
            stopped = b"KNYTOS_BOOT_GUARD stopped " + reason.encode() + b"\n"
            evidence = BANNER + rejected + stopped
            for length in range(len(evidence)):
                self.assertFalse(guard.observed_result(evidence[:length], expected))
            self.assertTrue(guard.observed_result(evidence, expected))
            with self.assertRaises(RuntimeError):
                guard.observed_result(evidence + ENTERED, expected)
            with self.assertRaises(RuntimeError):
                guard.observed_result(rejected + stopped, expected)
            with self.assertRaises(RuntimeError):
                guard.observed_result(BANNER + b"KNYTOS_BOOT_GUARD rejected Size\n", expected)
            if not expected.startswith("Load("):
                with self.assertRaises(RuntimeError):
                    guard.observed_result(BANNER + SELECTED + rejected + stopped, expected)

    def test_wrong_tpm_error_does_not_qualify_the_requested_control(self):
        evidence = BANNER + b"KNYTOS_BOOT_GUARD rejected State(TpmResponse(2466))\nKNYTOS_BOOT_GUARD stopped State(TpmResponse(2466))\n"
        with self.assertRaises(RuntimeError):
            guard.observed_result(evidence, guard.CASES["missing-index"])

    def test_firmware_rejection_cannot_execute_guard(self):
        evidence = b'BdsDxe: failed to load Boot0001 "UEFI QEMU USB HARDDRIVE": Security Violation\n'
        self.assertTrue(guard.observed_result(evidence, "firmware"))
        self.assertFalse(guard.observed_result(b"Security Violation\n", "firmware"))
        with self.assertRaises(RuntimeError):
            guard.observed_result(evidence + BANNER, "firmware")


if __name__ == "__main__":
    unittest.main()
