#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('handoff',Path(__file__).resolve().parents[1]/'run-boot-guard-test.py')
handoff=importlib.util.module_from_spec(spec); spec.loader.exec_module(handoff)
GUARD=b'KNYTOS_BOOT_GUARD selected policy=7\n'
LOCKED=b'[boot handoff fixture] TPM locked snapshot counter=2 PCR-update=126\n'
AUTHORITY=b'[boot trust] artifact authority selected before platform services\n'
IDENTITY=b'[boot handoff fixture] installation identity controls passed\n'
PUBLISHED=b'[boot trust] admission policy published: revision=7\n'
class Results(unittest.TestCase):
 def test_positive_requires_complete_ordered_kernel_publication_and_profile_transfer(self):
  for presence in ['true','false']:
   selected=f'[boot handoff fixture] selected installed revision=1 policy=7 management={presence}\n'.encode()
   consumed=f'[boot handoff fixture] management resource consumed: present={presence}\n'.encode()
   retained=b'[boot handoff fixture] profile publication rejection retained owner\n' if presence=='true' else b''
   success=GUARD+LOCKED+selected+AUTHORITY+retained+consumed+PUBLISHED+IDENTITY
   expected='handoff-success-'+presence
   for n in range(len(success)): self.assertFalse(handoff.observed_result(success[:n],expected))
   self.assertTrue(handoff.observed_result(success,expected))
   self.assertTrue(handoff.observed_result(success.replace(b'\n',b'\r\n'),expected))
   for data in [selected+AUTHORITY+retained+consumed+PUBLISHED+IDENTITY, GUARD+consumed+AUTHORITY+IDENTITY+retained+selected+PUBLISHED,success+b'Kernel panic:\n',success.replace(LOCKED,b'')]:
    with self.assertRaises(RuntimeError): handoff.observed_result(data,expected)
 def test_negative_requires_parent_and_exact_panic_before_any_authority(self):
  for expected in handoff.HANDOFF_CASES.values():
   if not expected.startswith('handoff-reject-'): continue
   message=('[boot handoff fixture] '+expected.removeprefix('handoff-reject-')+'\n').encode()
   capture=GUARD+b'Kernel panic:\n'+message
   self.assertTrue(handoff.observed_result(capture,expected))
   self.assertFalse(handoff.observed_result(capture[:-1],expected))
   for data in [capture+AUTHORITY,capture+PUBLISHED,message+b'Kernel panic:\n',GUARD+b'Kernel panic:\nunrelated failure\n']:
    with self.assertRaises(RuntimeError): handoff.observed_result(data,expected)
 def test_transport_timeout_and_guard_or_sentinel_results_never_qualify(self):
  for expected in handoff.HANDOFF_CASES.values():
   self.assertFalse(handoff.observed_result(b'',expected))
   self.assertFalse(handoff.observed_result(b'QEMU exited\n',expected))
   for capture in [GUARD+b'KNYTOS_BOOT_SENTINEL entered\n',b'KNYTOS_BOOT_GUARD rejected Files(NOT_FOUND)\n']:
    with self.assertRaises(RuntimeError): handoff.observed_result(capture,expected)
if __name__=='__main__': unittest.main()
