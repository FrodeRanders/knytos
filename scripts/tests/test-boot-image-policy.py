#!/usr/bin/env python3
"""Reject broad, incomplete and malformed firmware image authorization."""
import copy
import importlib.util
from pathlib import Path
import struct
import unittest
import uuid

spec = importlib.util.spec_from_file_location("policy", Path(__file__).resolve().parents[1] / "boot-image-policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
DIGESTS = ["ab" * 32, "cd" * 32]


def signature_list(digests):
    return policy.SHA256_GUID + struct.pack("<III", 28 + 48 * len(digests), 0, 48) + b"".join(uuid.UUID(policy.OWNER).bytes_le + bytes.fromhex(digest) for digest in digests)


class ImagePolicy(unittest.TestCase):
    def test_digest_requires_one_matching_verified_sha256_identity(self):
        report = b"Message digest algorithm  : SHA256\nCurrent message digest    : " + DIGESTS[0].upper().encode() + b"\nCalculated message digest : " + DIGESTS[0].upper().encode() + b"\n"
        self.assertEqual(policy.verified_image_digest(report), DIGESTS[0])
        for invalid in (b"", report + report, report.replace(b"SHA256", b"SHA1"), report.replace(b"Calculated message digest : AB", b"Calculated message digest : CD")):
            with self.assertRaises(ValueError):
                policy.verified_image_digest(invalid)

    def test_exact_hashes_and_both_valid_list_layouts(self):
        for data in (signature_list(DIGESTS), b"".join(signature_list([digest]) for digest in DIGESTS)):
            self.assertEqual(policy.database_hashes(data), DIGESTS)
            for length in range(len(data)):
                # The first complete list is valid in isolation; all incomplete
                # frames must reject rather than silently ignore trailing data.
                if length == 76:
                    continue
                with self.assertRaises(ValueError):
                    policy.database_hashes(data[:length])

    def test_authority_size_owner_and_uniqueness(self):
        valid = signature_list(DIGESTS)
        invalid = [signature_list([DIGESTS[0], DIGESTS[0]]), signature_list(DIGESTS * 3)]
        for index in (0, 16, 20, 24, 28):
            changed = bytearray(valid)
            changed[index] ^= 1
            invalid.append(changed)
        for value in invalid:
            with self.assertRaises(ValueError):
                policy.database_hashes(value)
        for values in ([], ["x" * 64], ["ab" * 31], DIGESTS * 2):
            with self.assertRaises(ValueError):
                policy.validate_digests(values)

    def test_complete_replacement_preserves_platform_authority(self):
        before = {"variables": [{"name": "db", "guid": policy.DATABASE_GUID, "attr": 39, "data": "cafe"}, {"name": "PK", "guid": "platform", "data": "1234"}, {"name": "SecureBootEnable", "guid": "f0a30bc7-af08-4556-99c4-001009c93a44", "data": "01"}]}
        after = copy.deepcopy(before)
        after["variables"][0]["data"] = signature_list(DIGESTS).hex()
        policy.validate_enrollment(before, after, DIGESTS)
        changes = []
        for name, value in (("data", signature_list([DIGESTS[0]]).hex()), ("attr", 7)):
            changed = copy.deepcopy(after)
            changed["variables"][0][name] = value
            changes.append(changed)
        changed = copy.deepcopy(after)
        changed["variables"][1]["data"] = "5678"
        changes.append(changed)
        changes += [{"variables": after["variables"] + [after["variables"][0]]}, {"variables": after["variables"][1:]}]
        for changed in changes:
            with self.assertRaises(ValueError):
                policy.validate_enrollment(before, changed, DIGESTS)
        disabled = copy.deepcopy(before)
        disabled["variables"][-1]["data"] = "00"
        with self.assertRaises(ValueError):
            policy.validate_enrollment(disabled, after, DIGESTS)


if __name__ == "__main__":
    unittest.main()
