#!/usr/bin/env python3
"""Reject rolling fixture launches without the preceding exact-root receipt."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("c_runtime_campaign", Path(__file__).resolve().parents[2] / "ports/libc/run-tests.py")
campaign = importlib.util.module_from_spec(spec)
spec.loader.exec_module(campaign)


class RollingDeployment(unittest.TestCase):
    previous = {"asid": 23, "principal": 0xABC, "generation": 1}
    receipt = "[+     1.000000] [supervisor] deployment retirement completed asid=23 generation=7 principal=0xabc acknowledged=false forced=false\n"
    launch = '[agent] launched "c-runtime-campaign" generation=2 asid=23 principal=0xabc\n'

    def parse(self, text):
        return campaign.rolling_transition(text, "c-runtime-campaign", 2, self.previous)

    def test_exact_receipt_before_reused_asid(self):
        result = self.parse(self.receipt + self.launch)
        self.assertEqual(result["previous_retirement"]["root_generation"], 7)
        self.assertEqual(result["asid"], 23)
        self.assertFalse(result["previous_retirement"]["acknowledged"])

    def test_partial_or_foreign_launch_is_not_completion(self):
        self.assertIsNone(self.parse(self.receipt + self.launch.rstrip("\n")))
        self.assertIsNone(self.parse(self.receipt + self.launch.replace("generation=2", "generation=3")))
        self.assertIsNone(self.parse(self.receipt + self.launch.replace("c-runtime-campaign", "foreign")))

    def test_absence_order_and_duplicate_receipts_reject(self):
        for text in (self.launch, self.launch + self.receipt, self.receipt * 2 + self.launch):
            with self.subTest(text=text), self.assertRaises(AssertionError):
                self.parse(text)

    def test_foreign_or_invalid_root_receipt_rejects(self):
        for receipt in (self.receipt.replace("asid=23", "asid=24"),
                        self.receipt.replace("generation=7", "generation=0"),
                        self.receipt.replace("principal=0xabc", "principal=0xdef")):
            with self.subTest(receipt=receipt), self.assertRaises(AssertionError):
                self.parse(receipt + self.launch)

    def test_changed_principal_and_duplicate_launch_reject(self):
        for launch in (self.launch.replace("principal=0xabc", "principal=0xdef"), self.launch * 2):
            with self.subTest(launch=launch), self.assertRaises(AssertionError):
                self.parse(self.receipt + launch)

    def test_el0_prefixed_text_is_not_a_kernel_receipt(self):
        forged = self.receipt.replace("[supervisor]", "[EL0 LOG] lp=0 asid=23 [supervisor]")
        with self.assertRaises(AssertionError):
            self.parse(forged + self.launch)

    def test_initial_generation_needs_no_retirement(self):
        result = campaign.rolling_transition(self.launch, "c-runtime-campaign", 2)
        self.assertNotIn("previous_retirement", result)


if __name__ == "__main__":
    unittest.main()
