#!/usr/bin/env python3
"""Require ordered, complete native guard evidence and fail negative controls."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("guard", Path(__file__).resolve().parents[1] / "run-boot-guard-test.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
BANNER = b"KNYTOS_BOOT_GUARD public-fixture\n"
VERIFIED = b"KNYTOS_BOOT_SENTINEL snapshot verified\n"
RETIRED = b"KNYTOS_BOOT_GUARD snapshot retired\n"
RETURNED = b"KNYTOS_BOOT_SENTINEL returned\n"
SELECTED = b"KNYTOS_BOOT_GUARD selected policy=7\n"
ENTERED = b"KNYTOS_BOOT_SENTINEL entered\n"


class Results(unittest.TestCase):
    def test_complete_ordered_positive(self):
        success = BANNER + SELECTED + VERIFIED + ENTERED
        for length in range(len(success)):
            self.assertFalse(guard.observed_result(success[:length], "success"))
        self.assertTrue(guard.observed_result(success, "success"))
        self.assertTrue(guard.observed_result(success.replace(b"\n", b"\r\n"), "success"))
        for invalid in (SELECTED + ENTERED, BANNER + ENTERED, BANNER + ENTERED + SELECTED, success + b"PANIC"):
            with self.assertRaises(RuntimeError):
                guard.observed_result(invalid, "success")

    def test_no_result_from_silence_or_unrelated_failure(self):
        for expected in guard.GUARD_CASES.values():
            self.assertFalse(guard.observed_result(b"", expected))
            self.assertFalse(guard.observed_result(b"QEMU failed\n", expected))
            with self.assertRaises(RuntimeError):
                guard.observed_result(b"PANIC unrelated error\n", expected)

    def test_rejection_requires_entry_exact_reason_and_terminal_marker(self):
        for expected in set(guard.GUARD_CASES.values()) - {"success", "firmware", "kernel-entry"}:
            reason = expected
            rejected = b"KNYTOS_BOOT_GUARD rejected " + reason.encode() + b"\n"
            stopped = b"KNYTOS_BOOT_GUARD stopped " + reason.encode() + b"\n"
            prefix = BANNER
            if expected.startswith("Load("):
                prefix += SELECTED + RETIRED
            elif expected == "Returned":
                prefix += SELECTED + VERIFIED + RETURNED + RETIRED
            evidence = prefix + rejected + stopped
            for length in range(len(evidence)):
                self.assertFalse(guard.observed_result(evidence[:length], expected))
            self.assertTrue(guard.observed_result(evidence, expected))
            with self.assertRaises(RuntimeError):
                guard.observed_result(evidence + ENTERED, expected)
            with self.assertRaises(RuntimeError):
                guard.observed_result(rejected + stopped, expected)
            with self.assertRaises(RuntimeError):
                guard.observed_result(BANNER + b"KNYTOS_BOOT_GUARD rejected Size\n", expected)
            if not (expected.startswith("Load(") or expected == "Returned"):
                with self.assertRaises(RuntimeError):
                    guard.observed_result(BANNER + SELECTED + rejected + stopped, expected)

    def test_kernel_entry_is_only_an_ordered_compatibility_result(self):
        entered = b"KNYTOS_BOOT_MODE=minimal\n"
        self.assertTrue(guard.observed_result(BANNER + SELECTED + entered, "kernel-entry"))
        self.assertFalse(guard.observed_result(BANNER + SELECTED, "kernel-entry"))
        for invalid in (entered, BANNER + entered + SELECTED, BANNER + SELECTED + entered + b"Kernel panic: unrelated\n"):
            with self.assertRaises(RuntimeError):
                guard.observed_result(invalid, "kernel-entry")

    def test_old_sentinel_does_not_qualify_snapshot_consumption(self):
        with self.assertRaises(RuntimeError):
            guard.observed_result(BANNER + SELECTED + ENTERED, "success")
        with self.assertRaises(RuntimeError):
            guard.observed_result(BANNER + SELECTED + b"KNYTOS_BOOT_SENTINEL rejected ACCESS_DENIED\n", "success")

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

    def test_direct_child_requires_its_own_exact_origin_rejection(self):
        evidence = b"KNYTOS_BOOT_SENTINEL rejected SECURITY_VIOLATION\n"
        for length in range(len(evidence)):
            self.assertFalse(guard.observed_result(evidence[:length], "direct-child-rejected"))
        self.assertTrue(guard.observed_result(evidence, "direct-child-rejected"))
        self.assertFalse(guard.observed_result(b"BdsDxe: Security Violation\n", "direct-child-rejected"))
        for extra in (BANNER, SELECTED, ENTERED, VERIFIED, b"Kernel panic:"):
            with self.assertRaises(RuntimeError):
                guard.observed_result(extra + evidence, "direct-child-rejected")

    def test_fenced_success_requires_complete_ordered_observations(self):
        held = b"KNYTOS_BOOT_GUARD fence acquired\n"
        pcr = b"KNYTOS_BOOT_GUARD pcr4=" + b"01" * 32 + b" pcr7=" + b"02" * 32 + b" update=17\n"
        good = BANNER + held + pcr + SELECTED + VERIFIED + ENTERED
        for length in range(len(good)):
            self.assertFalse(guard.observed_result(good[:length], "fence-held|success"))
        self.assertTrue(guard.observed_result(good, "fence-held|success"))
        for invalid in (BANNER + SELECTED + VERIFIED + ENTERED, BANNER + pcr + held + SELECTED + VERIFIED + ENTERED, good.replace(b"update=17", b"update=bad")):
            with self.assertRaises(RuntimeError):
                guard.observed_result(invalid, "fence-held|success")

    def test_acquisition_failure_requires_attempt_count_and_never_held_state(self):
        rejected = b"KNYTOS_BOOT_GUARD rejected State(TpmResponse(2466))\nKNYTOS_BOOT_GUARD stopped State(TpmResponse(2466))\n"
        prefix = BANNER + b"KNYTOS_BOOT_GUARD fence rejected attempted=1\n"
        expected = "fence-rejected-1|State(TpmResponse(2466))"
        self.assertTrue(guard.observed_result(prefix + rejected, expected))
        self.assertFalse(guard.observed_result(BANNER + rejected, expected))
        self.assertFalse(guard.observed_result(prefix.replace(b"attempted=1", b"attempted=0") + rejected, expected))
        with self.assertRaises(RuntimeError):
            guard.observed_result(prefix + b"KNYTOS_BOOT_GUARD fence acquired\n" + rejected, expected)


if __name__ == "__main__":
    unittest.main()
