#!/usr/bin/env python3
"""A serial read boundary must not become fixture completion evidence."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c_runtime_runner", ROOT / "ports/libc/run-tests.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class LogObservation(unittest.TestCase):
    def test_exit_statistics_wait_for_the_record_terminator(self):
        marker = "[+ 41.9] [EL0 LOG] lp=0 asid=67 ERTS POLL WAKE PASS\n"
        exit_line = ("[+ 41.9] [EL0 LOG] lp=0 asid=67 [c-runtime] exit=0 "
                     "released_blocks=1 remaining_blocks=0 heap_peak=247376 sampled_stack=528\n")
        for length in range(len(exit_line)):
            observed = runner.domain_logs(marker + exit_line[:length], 67)
            self.assertIn("ERTS POLL WAKE PASS", observed)
            self.assertNotIn("[c-runtime] exit=0 ", observed)
        observed = runner.domain_logs(marker + exit_line, 67)
        self.assertIn("[c-runtime] exit=0 ", observed)
        self.assertIn("remaining_blocks=0", observed)

    def test_the_previous_prefix_check_admitted_partial_statistics(self):
        fragment = "[+ 41.9] [EL0 LOG] lp=0 asid=67 [c-runtime] exit=0 "
        # Unsafe control: splitlines() includes the unterminated final fragment.
        previous = "\n".join(fragment.splitlines())
        self.assertIn("[c-runtime] exit=0 ", previous)
        self.assertNotIn("remaining_blocks=0", previous)
        self.assertEqual(runner.domain_logs(fragment, 67), "")

    def test_exact_abort_identity_cannot_match_a_partial_asid(self):
        line = "[+ 42.0] Aborting user address space 670\n"
        partial = line[:-2]
        self.assertIsNotNone(re.search(r"Aborting user address space 67\b", partial))
        self.assertEqual(runner.complete_lines(partial), "")
        self.assertIsNone(re.search(r"Aborting user address space 67\b", runner.complete_lines(line)))
        self.assertIsNotNone(re.search(r"Aborting user address space 670\b", runner.complete_lines(line)))

    def test_complete_adjacent_domains_stay_separate(self):
        text = ("[EL0 LOG] lp=0 asid=6 unrelated\r\n"
                "[EL0 LOG] lp=1 asid=67 retained\r\n"
                "[EL0 LOG] lp=0 asid=67 unfinished")
        self.assertEqual(runner.domain_logs(text, 67), "[EL0 LOG] lp=1 asid=67 retained")


if __name__ == "__main__":
    unittest.main()
