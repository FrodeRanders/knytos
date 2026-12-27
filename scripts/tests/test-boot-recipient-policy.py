#!/usr/bin/env python3
"""Preserve complete selection and distinguish TPM rejection from tool failure."""
import importlib.util
from pathlib import Path
import subprocess
import unittest

spec = importlib.util.spec_from_file_location("worker", Path(__file__).resolve().parents[1] / "boot-recipient-test-worker.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class Policy(unittest.TestCase):
    def test_complete_record_coverage_with_bounded_operands(self):
        record = bytes(range(256)) * 2
        operands = worker.record_operands(record)
        self.assertEqual(len(operands), 16)
        self.assertEqual(b"".join(value for _, value in operands), record)
        covered = [offset + index for offset, value in operands for index in range(len(value))]
        self.assertEqual(covered, list(range(8, 520)))
        self.assertTrue(all(len(value) == 32 for _, value in operands))
        for size in (0, 31, 32, 511, 513, 552, 4096):
            with self.assertRaises(ValueError):
                worker.record_operands(bytes(size))

    def test_exact_tpm_error_required(self):
        diagnostic = b"Received TPM Error\nEsys Finish ErrorCode (0x000009a2)\n"
        worker.require_tpm_rejection(subprocess.CompletedProcess([], 1, stderr=diagnostic), "9a2")
        for status, text in ((0, diagnostic), (-11, b""), (1, b"file unavailable"), (1, b"Received TPM Error (0x00000148)"), (1, b"unrelated error (0x9a2)")):
            with self.assertRaises(RuntimeError):
                worker.require_tpm_rejection(subprocess.CompletedProcess([], status, stderr=text), "9a2")


if __name__ == "__main__":
    unittest.main()
