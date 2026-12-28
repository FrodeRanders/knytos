#!/usr/bin/env python3
"""Require exact native release phase, use, retirement and rejection evidence."""
import importlib.util
from pathlib import Path
import unittest
spec = importlib.util.spec_from_file_location('verdict', Path(__file__).resolve().parents[1] / 'boot-release-results.py')
verdict = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verdict)
PREFIX = b'KNYTOS_BOOT_GUARD public-fixture\nKNYTOS_BOOT_GUARD fence acquired\nKNYTOS_BOOT_GUARD pcr4=' + b'01' * 32 + b' pcr7=' + b'02' * 32 + b' update=124\nKNYTOS_BOOT_GUARD selected policy=7\n'
ENROLL = b'KNYTOS_BOOT_GUARD recipient enrollment verified\n'
USED = b'KNYTOS_BOOT_GUARD recipient management authenticated\n'
RETIRED = b'KNYTOS_BOOT_GUARD recipient owners retired\n'
CHILD = b'KNYTOS_BOOT_SENTINEL snapshot verified\nKNYTOS_BOOT_SENTINEL entered\n'

class Results(unittest.TestCase):

    def test_complete_ordered_use_and_retirement(self):
        good = PREFIX + ENROLL + USED + RETIRED + CHILD
        for n in range(len(good)):
            self.assertFalse(verdict.observed(good[:n], 'success'))
        self.assertTrue(verdict.observed(good, 'success'))
        self.assertTrue(verdict.observed(good.replace(b'\n', b'\r\n'), 'success'))
        for bad in (PREFIX + ENROLL + USED + CHILD, PREFIX + USED + ENROLL + RETIRED + CHILD, ENROLL + USED + RETIRED + CHILD):
            with self.assertRaises(RuntimeError):
                verdict.observed(bad, 'success')

    def test_rejection_requires_exact_command_and_no_released_use(self):
        for expected, code in ((verdict.CASES['release-other-guard'], b'17f'), (verdict.CASES['release-missing-object'], b'173'), (verdict.CASES['release-management-change'], b'15e')):
            tail = b'KNYTOS_BOOT_GUARD rejected ' + expected.encode() + b'\nKNYTOS_BOOT_GUARD stopped ' + expected.encode() + b'\n'
            good = PREFIX + ENROLL + b'KNYTOS_BOOT_GUARD recipient rejected command=0x' + code + b'\n' + tail
            for n in range(len(good)):
                self.assertFalse(verdict.observed(good[:n], expected))
            self.assertTrue(verdict.observed(good, expected))
            for bad in (PREFIX + ENROLL + tail, good.replace(b'command=0x' + code, b'command=0x123'), good + USED, good + RETIRED, good + CHILD):
                with self.assertRaises(RuntimeError):
                    verdict.observed(bad, expected)

    def test_capture_is_not_a_release_and_wrong_errors_never_pass(self):
        expected = 'Files(NOT_FOUND)'
        evidence = PREFIX + b'KNYTOS_BOOT_GUARD rejected Files(NOT_FOUND)\nKNYTOS_BOOT_GUARD stopped Files(NOT_FOUND)\n'
        self.assertTrue(verdict.observed(evidence, expected))
        with self.assertRaises(RuntimeError):
            verdict.observed(evidence, 'success')
        with self.assertRaises(RuntimeError):
            verdict.observed(evidence, verdict.CASES['release-other-guard'])
        for expected in verdict.CASES.values():
            self.assertFalse(verdict.observed(b'', expected))
            with self.assertRaises(RuntimeError):
                verdict.observed(b'PANIC unrelated', expected)
if __name__ == '__main__':
    unittest.main()
