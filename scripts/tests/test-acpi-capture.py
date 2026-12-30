#!/usr/bin/env python3
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('capture',ROOT/'scripts/extract-acpi-capture.py')
capture=importlib.util.module_from_spec(spec);spec.loader.exec_module(capture)


def table(signature=b'DSDT', length=37):
    data=bytearray(length);data[:4]=signature;data[4:8]=length.to_bytes(4,'little')
    data[9]=-sum(data)&255
    return data


def wire(bodies):
    lines=[f'KNYTOS_ACPI_CAPTURE_BEGIN count={len(bodies)} bytes={sum(map(len,bodies))}']
    for index,data in enumerate(bodies):
        lines.append(f'KNYTOS_ACPI_TABLE index={index} signature={data[:4].decode()} source={0x1000*(index+1):#x} length={len(data)}')
        for offset in range(0,len(data),32):
            lines.append(f'KNYTOS_ACPI_DATA index={index} offset={offset} hex={data[offset:offset+32].hex()}')
        lines.append(f'KNYTOS_ACPI_TABLE_END index={index}')
    lines.append(f'KNYTOS_ACPI_CAPTURE_END count={len(bodies)} bytes={sum(map(len,bodies))}')
    return ('\n'.join('[+ 0.000001] '+line for line in lines)+'\n').encode()


class Capture(unittest.TestCase):
    def test_complete_ordered_tables_and_every_prefix(self):
        data=wire([table(),table(b'SSDT',64),table(b'SSDT',36)])
        for stop in range(len(data)):
            with self.assertRaises(ValueError):capture.parse(data[:stop])
        records=capture.parse(data)
        self.assertEqual([r['signature'] for r in records],['DSDT','SSDT','SSDT'])
        self.assertEqual(records[0]['data'],table())
        self.assertEqual(capture.parse(data.replace(b'\n',b'\r\n')),records)

    def test_bad_order_duplicates_lengths_and_checksums_reject(self):
        good=wire([table()])
        variants=[good+good,good.replace(b'offset=0',b'offset=1'),
                  good.replace(b'index=0 offset=32',b'index=1 offset=32'),
                  good.replace(b'length=37',b'length=65537'),
                  good.replace(b'count=1 bytes=37',b'count=2 bytes=37',1),
                  good.replace(b'hex=0000000000',b'hex=0000000001'),
                  good.replace(b'KNYTOS_ACPI_CAPTURE_END',b'KNYTOS_ACPI_OTHER'),
                  wire([table(b'SSDT')]),wire([table(),table()])]
        for data in variants:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):capture.parse(data)

    def test_failed_boot_or_artifact_never_creates_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);diag=root/'diag';diag.mkdir();serial=wire([table()])
            (diag/'serial.log').write_bytes(serial)
            (diag/'manifest.json').write_text(json.dumps({'arch':'aarch64','kernel_sha256':'abc'}))
            (diag/'artifacts.json').write_text(json.dumps({'serial.log':hashlib.sha256(serial).hexdigest(),'kernel.elf':'abc'}))
            (diag/'result.json').write_text(json.dumps({'reason':'timeout'}))
            with self.assertRaises(ValueError):capture.extract(diag,root/'out')
            self.assertFalse((root/'out').exists())
            (diag/'result.json').write_text(json.dumps({'reason':'complete'}))
            record=capture.extract(diag,root/'out')
            self.assertEqual(record['tables'][0]['sha256'],hashlib.sha256(table()).hexdigest())
            self.assertTrue((root/'out/manifest.json').exists())
            (diag/'serial.log').write_bytes(b'changed')
            with self.assertRaises(ValueError):capture.extract(diag,root/'bad')
            self.assertFalse((root/'bad').exists())


if __name__=='__main__':unittest.main()
