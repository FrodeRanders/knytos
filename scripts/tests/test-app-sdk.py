#!/usr/bin/env python3
"""Exercise SDK input verification and project creation without native syscalls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('app_sdk', ROOT / 'scripts/app-sdk.py')
sdk_cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sdk_cli)


class SdkTests(unittest.TestCase):
    def test_snapshot_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            sdk = Path(directory)
            (sdk / 'source.rs').write_text('original')
            (sdk / 'sdk.json').write_text(json.dumps({'files': {'source.rs': hashlib.sha256(b'original').hexdigest()}}))
            sdk_cli.checked_sdk(sdk)
            (sdk / 'source.rs').write_text('substitute')
            with self.assertRaisesRegex(ValueError, 'source.rs'):
                sdk_cli.checked_sdk(sdk)

    def test_starter_has_independent_host_logic_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk = root / 'sdk'; sdk.mkdir()
            channel = tomllib.loads((ROOT / 'rust-toolchain.toml').read_text())['toolchain']['channel']
            host = tomllib.loads((ROOT / 'tools/cluster-sign/rust-toolchain.toml').read_text())['toolchain']['channel']
            lock = {'toolchain': channel, 'host_toolchain': host, 'files': {}}
            (sdk / 'sdk.json').write_text(json.dumps(lock))
            (sdk / 'Cargo.lock').write_text('version = 4\n')
            (sdk / 'crates/knytos-app').mkdir(parents=True)
            (sdk / 'crates/knytos-app/Cargo.toml').write_text('[package]\nname="knytos-app"\n')
            project = root / 'orders'
            sdk_cli.new_project(sdk, project, lock)
            self.assertEqual(tomllib.loads((project / 'rust-toolchain.toml').read_text())['toolchain']['channel'], channel)
            self.assertEqual(tomllib.loads((project / 'logic/rust-toolchain.toml').read_text())['toolchain']['channel'], host)
            config = json.loads((project / 'knytos.json').read_text())
            self.assertEqual(config['grants'], [])
            self.assertEqual(config['sdk_fingerprint'], hashlib.sha256((sdk / 'sdk.json').read_bytes()).hexdigest())
            self.assertTrue((project / 'logic/src/lib.rs').is_file())
            self.assertTrue((project / 'app/src/main.rs').is_file())
            sdk_cli.checked_project_sources(project / config['sdk'], project)
            moved = root / 'moved-orders'
            project.rename(moved)
            project = moved
            sdk_cli.checked_project_sources(project / config['sdk'], project)
            manifest = project / 'app/Cargo.toml'
            manifest.write_text(manifest.read_text().replace('../.knytos/sdk/knytos-app-sdk/crates/knytos-app', str(root / 'other-sdk/knytos-app')))
            with self.assertRaisesRegex(ValueError, 'selected SDK'):
                sdk_cli.checked_project_sources(project / config['sdk'], project)
            (project / 'sentinel').write_text('keep')
            with self.assertRaisesRegex(ValueError, 'overwrite'):
                sdk_cli.new_project(sdk, project, lock)
            self.assertEqual((project / 'sentinel').read_text(), 'keep')


if __name__ == '__main__':
    unittest.main()
