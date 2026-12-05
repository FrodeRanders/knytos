#!/usr/bin/env python3
"""Host file-boundary and real OTP resource/BEAM validation controls."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('package_ebin', ROOT/'ports/erts/package_ebin.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class Capture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        (self.path/'app.app').write_bytes(b'resource')
        (self.path/'app.beam').write_bytes(b'beam')

    def test_capture_is_immutable_after_source_replacement(self):
        name,files = package.capture(self.path)
        (self.path/'app.beam').write_bytes(b'changed')
        self.assertEqual((name,files),('app',{'app.app':b'resource','app.beam':b'beam'}))

    def test_symlink_fifo_directory_and_bad_names_reject(self):
        original=self.path/'app.beam'
        original.unlink()
        for kind in ('symlink','fifo','directory'):
            with self.subTest(kind=kind):
                if kind=='symlink':original.symlink_to(self.path/'app.app')
                elif kind=='fifo':os.mkfifo(original)
                else:original.mkdir()
                with self.assertRaises((OSError,ValueError)):package.capture(self.path)
                if kind=='directory':original.rmdir()
                else:original.unlink()
        original.write_bytes(b'beam')
        for name in ('Bad','knytos_shadow','erts_shadow','prim_shadow'):
            with self.subTest(name=name):
                p=self.path/(name+'.beam')
                p.write_bytes(b'beam')
                with self.assertRaises(ValueError):package.capture(self.path)
                p.unlink()

    def test_missing_duplicate_resource_count_and_byte_limits_reject(self):
        (self.path/'app.app').unlink()
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'app.app').write_bytes(b'app')
        (self.path/'extra.app').write_bytes(b'extra')
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'extra.app').unlink()
        (self.path/'app.app').write_bytes(b'x'*(package.MAX_APP_BYTES+1))
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'app.app').write_bytes(b'app')
        (self.path/'app.beam').write_bytes(b'x'*package.MAX_BYTES)
        with self.assertRaises(ValueError):package.capture(self.path)
        (self.path/'app.beam').write_bytes(b'beam')
        for n in range(47):(self.path/f'extra{n}.beam').write_bytes(b'beam')
        with self.assertRaises(ValueError):package.capture(self.path)


class Resource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path=Path(cls.temp.name)
        cls.beams=cls.path/'compiled';cls.beams.mkdir()
        subprocess.run(['erlc','+deterministic','-o',str(cls.beams),
            str(ROOT/'ports/erts/knytos_package.erl'),
            *map(str,sorted((ROOT/'ports/erts/examples/counter/src').glob('*.erl')))],check=True)
        cls.resource=(ROOT/'ports/erts/examples/counter/src/counter_service.app.src').read_text()

    def validate(self,resource,change=None):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            (path/'counter_service.app').write_text(resource)
            for name in ('counter_service','counter_worker'):
                shutil.copyfile(self.beams/(name+'.beam'),path/(name+'.beam'))
            if change:change(path)
            return subprocess.run(['erl','+S1','+SDcpu1','+SDio1','-noshell','-pa',str(self.beams),
                '-s','knytos_package','validate','-extra',str(path),
                str(ROOT/'.dependencies/otp-29.1.2/lib/kernel/src/kernel.app.src'),
                str(ROOT/'.dependencies/otp-29.1.2/lib/stdlib/src/stdlib.app.src'),str(path/'metadata.json')],
                capture_output=True,text=True,timeout=20)

    def test_real_resources_and_module_identity(self):
        self.assertEqual(self.validate(self.resource).returncode,0)
        for text in (self.resource.replace('[kernel,stdlib]','[kernel,crypto]'),
                     self.resource.replace('{mod,{counter_service,[]}}','{mod,{counter_worker,[]}}'),
                     self.resource.replace('{initial,21}','{initial,21},{initial,22}'),
                     self.resource.replace('[counter_service_sup,counter_worker]','[init]'),
                     self.resource.replace('{application,counter_service','{application,other_service')):
            with self.subTest(resource=text):
                result=self.validate(text)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)
                self.assertIn('Invalid native application',result.stderr)
        result=self.validate(self.resource,lambda p:(p/'counter_worker.beam').unlink())
        self.assertEqual(result.returncode,2)
        renamed=self.resource.replace('counter_worker','renamed_worker')
        result=self.validate(renamed,lambda p:(p/'counter_worker.beam').rename(p/'renamed_worker.beam'))
        self.assertEqual(result.returncode,2)  # filename and declared module cannot adopt another BEAM identity


if __name__=='__main__':unittest.main(verbosity=2)
