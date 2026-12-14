"""Isolated signer contracts with synthetic Ed25519 keys and a stub start-cli.

No network, Docker, GitHub or real publisher key. Run with `python3 -B`.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location('isolated_signer', HERE / 'isolated-signer.py')
signer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signer)

HAVE_TOOLS = os.path.exists(signer.OPENSSL) and os.path.exists(signer.GIT)

STUB = '''#!{py}
import json, os, stat, subprocess, sys
from pathlib import Path
marker = Path({marker!r})
key = Path('.startos/build.key.pem')
info = {{'env': sorted(os.environ), 'mode': oct(stat.S_IMODE(key.stat().st_mode)),
        'argv': sys.argv[1:]}}
marker.write_text(json.dumps(info))
der = subprocess.run(['{openssl}', 'pkey', '-pubout', '-outform', 'DER'], input=key.read_bytes(),
                     capture_output=True, check=True).stdout
Path(sys.argv[sys.argv.index('-o') + 1]).write_bytes(b';;\\x02' + der[12:] + bytes(64))
'''


def synthetic_key(algorithm='ed25519'):
    return subprocess.run([signer.OPENSSL, 'genpkey', '-algorithm', algorithm], capture_output=True,
                          check=True).stdout


@unittest.skipUnless(HAVE_TOOLS, 'needs /usr/bin/openssl and /usr/bin/git')
class SignTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='signer-test-'))
        self.ws = self.tmp / 'ws'
        self.tools = self.tmp / 'tools'
        (self.ws / 'javascript').mkdir(parents=True)
        (self.tools / 'bin').mkdir(parents=True)
        git = lambda *a: subprocess.run([signer.GIT, *a], cwd=self.ws, check=True, capture_output=True,
                                        text=True).stdout.strip()
        (self.ws / 'README.md').write_text('fixture\n')
        git('init', '-q')
        git('add', 'README.md')
        git('-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'fixture')
        self.sha = git('rev-parse', 'HEAD')
        (self.ws / signer.BUNDLE).write_bytes(b'module.exports = {}\n')
        self.marker = self.tmp / 'pack-ran.json'
        cli = self.tools / 'bin/start-cli'
        cli.write_text(STUB.format(py=sys.executable, marker=str(self.marker), openssl=signer.OPENSSL))
        cli.chmod(0o755)
        bundle = signer.sha256_file(self.ws / signer.BUNDLE)
        self.pins = {'bundle_sha256': bundle}
        self.cli_sha = signer.sha256_file(cli)
        self.env = {'MODE': 'rc', 'ARCH': 'x86_64', 'EXPECTED_SHA': self.sha, 'BUNDLE_SHA256': bundle,
                    'SIGNER_TOOLS': str(self.tools), 'HOME': str(self.tmp), 'DEV_KEY': ''}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_sign(self, env=None, strays=lambda: []):
        return signer.sign(env if env is not None else self.env, pins=self.pins, workspace=self.ws,
                           check_procs=strays, start_cli_sha=self.cli_sha)

    def assert_no_key_left(self):
        self.assertFalse(os.path.lexists(self.ws / '.startos'))

    def test_rc_uses_throwaway_key_and_clean_pack_environment(self):
        report = self.run_sign()
        info = json.loads(self.marker.read_text())
        self.assertEqual(info['env'], ['BUILDX_BUILDER', 'HOME', 'LANG', 'PATH'])
        self.assertEqual(info['mode'], '0o600')
        self.assertEqual(info['argv'][:3], ['s9pk', 'pack', '--arch=x86_64'])
        self.assertNotEqual(report['signer_sha256'], signer.APPROVED_STABLE_SIGNER_SHA256)
        self.assert_no_key_left()

    def test_environment_consumed_before_children(self):
        env = dict(self.env)
        self.run_sign(env)
        self.assertEqual(env, {})

    def test_rc_refuses_publisher_key(self):
        env = dict(self.env, DEV_KEY=synthetic_key().decode())
        with self.assertRaisesRegex(signer.Refused, 'RC runs must not receive'):
            self.run_sign(env)
        self.assertEqual(env, {})
        self.assertFalse(self.marker.exists())

    def test_stable_requires_key_without_fallback(self):
        with self.assertRaisesRegex(signer.Refused, 'no fallback'):
            self.run_sign(dict(self.env, MODE='stable'))

    def test_stable_wrong_publisher_rejected_before_any_key_write(self):
        env = dict(self.env, MODE='stable', DEV_KEY=synthetic_key().decode())
        with self.assertRaisesRegex(signer.Refused, 'approved publisher'):
            self.run_sign(env)
        self.assertFalse(self.marker.exists())
        self.assert_no_key_left()

    def test_injected_hooks_refused(self):
        for name in ('BASH_ENV', 'LD_PRELOAD', 'NODE_OPTIONS', 'PYTHONPATH', 'BASH_FUNC_x%%', 'GIT_CONFIG_COUNT'):
            env = dict(self.env, **{name: 'x'})
            with self.assertRaisesRegex(signer.Refused, 'hook'):
                self.run_sign(env)
            self.assertEqual(env, {})
        self.assertFalse(self.marker.exists())

    def test_stray_process_before_key_refused(self):
        with self.assertRaisesRegex(signer.Refused, 'before key'):
            self.run_sign(strays=lambda: [4242])
        self.assertFalse(self.marker.exists())
        self.assert_no_key_left()

    def test_stray_process_after_pack_rejects_artifact_and_removes_key(self):
        calls = []
        def strays():
            calls.append(1)
            return [] if len(calls) == 1 else [4242]
        with self.assertRaisesRegex(signer.Refused, 'after signing'):
            self.run_sign(strays=strays)
        self.assert_no_key_left()

    def test_wrong_commit_bundle_tool_or_preexisting_keydir_refused(self):
        for env, pins, regex in ((dict(self.env, EXPECTED_SHA='0' * 40), self.pins, 'reviewed commit'),
                                 (self.env, {'bundle_sha256': '1' * 64}, 'bundle')):
            self.pins = pins
            with self.assertRaisesRegex(signer.Refused, regex):
                self.run_sign(dict(env))
        self.pins = {'bundle_sha256': self.env['BUNDLE_SHA256']}
        self.cli_sha = '2' * 64
        with self.assertRaisesRegex(signer.Refused, 'pinned binary'):
            self.run_sign(dict(self.env))
        self.cli_sha = signer.sha256_file(self.tools / 'bin/start-cli')
        (self.ws / '.startos').symlink_to(self.tmp)
        with self.assertRaisesRegex(signer.Refused, 'already exists'):
            self.run_sign(dict(self.env))
        self.assertFalse(self.marker.exists())

    def test_key_format_gate(self):
        self.assertEqual(len(signer.public_key_raw(synthetic_key())), 32)
        for bad in (synthetic_key('ed448'), b'not a key', synthetic_key() + synthetic_key()):
            with self.assertRaises(signer.Refused):
                signer.public_key_raw(bad)


class ProcessBoundaryTests(unittest.TestCase):
    def fake_proc(self, rows):
        root = Path(tempfile.mkdtemp(prefix='fakeproc-'))
        self.addCleanup(shutil.rmtree, root)
        for pid, ppid, start, uid in rows:
            d = root / str(pid)
            d.mkdir()
            fields = ['S', str(ppid)] + ['0'] * 17 + [str(start)]
            (d / 'stat').write_text(f'{pid} (x) y) ' + ' '.join(fields) + '\n')
            (d / 'status').write_text(f'Name:\tx\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n')
        return root

    def test_detached_job_process_flagged_preexisting_and_family_allowed(self):
        rows = [(1, 0, 1, 0), (10, 1, 5, 1001), (20, 10, 100, 1001),  # listener -> worker
                (30, 20, 200, 1001),                                    # signer step
                (31, 30, 210, 1001),                                    # signer child
                (40, 1, 150, 1001),                                     # detached earlier-step daemon
                (50, 1, 50, 1001),                                      # pre-job user process
                (60, 1, 300, 0)]                                        # root daemon (other uid)
        self.assertEqual(signer.stray_processes(self.fake_proc(rows), self_pid=30, uid=1001), [40])


class ContractTests(unittest.TestCase):
    def test_approved_identity_matches_release_gate(self):
        text = (HERE / 'direct-release.py').read_text()
        self.assertIn(f"APPROVED_STABLE_SIGNER_SHA256 = '{signer.APPROVED_STABLE_SIGNER_SHA256}'", text)

    def test_pins_are_digest_bound(self):
        pins = signer.load_pins(ROOT / signer.PINS)
        for arch in signer.ARCHES:
            self.assertIn('/start-cli/v3.0.0/', pins['start_cli'][arch]['url'])

    def test_pins_file_is_exactly_what_pin_bundle_writes(self):
        pins = signer.load_pins(ROOT / signer.PINS)
        self.assertEqual((ROOT / signer.PINS).read_text(), json.dumps(pins, indent=2) + '\n')

    def test_check_bundle_names_both_digests_and_pin_bundle_repins(self):
        tmp = Path(tempfile.mkdtemp(prefix='pin-'))
        self.addCleanup(shutil.rmtree, tmp)
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            (tmp / 'javascript').mkdir()
            (tmp / signer.BUNDLE).write_bytes(b'reviewed')
            reviewed = hashlib.sha256(b'reviewed').hexdigest()
            pins = {'bundle_sha256': '0' * 64, 'note': 'kept'}
            with self.assertRaisesRegex(signer.Refused, f'{reviewed}.*{"0" * 64}.*pin-bundle'):
                signer.check_bundle(pins)
            signer.pin_bundle(pins, tmp / 'pins.json')
            self.assertEqual(json.loads((tmp / 'pins.json').read_text()), {'bundle_sha256': reviewed, 'note': 'kept'})
            signer.check_bundle(pins)
        finally:
            os.chdir(cwd)

    def test_bundle_export_restore_roundtrip(self):
        tmp = Path(tempfile.mkdtemp(prefix='bundle-'))
        self.addCleanup(shutil.rmtree, tmp)
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            (tmp / 'javascript').mkdir()
            (tmp / signer.BUNDLE).write_bytes(b'x' * 1000)
            pins = {'bundle_sha256': hashlib.sha256(b'x' * 1000).hexdigest()}
            signer.export_bundle(pins, tmp / 'out')
            values = dict(line.split('=', 1) for line in (tmp / 'out').read_text().splitlines())
            self.assertEqual(len([k for k in values if k.startswith('bundle_xz_part_')]), 6)
            self.assertTrue(all(len(values[f'bundle_xz_part_{i}']) <= 100_000 for i in range(6)))
            shutil.rmtree(tmp / 'javascript')
            encoded = ''.join(values[f'bundle_xz_part_{i}'] for i in range(6))
            signer.restore_bundle(pins, encoded, values['bundle_sha256'])
            self.assertEqual((tmp / signer.BUNDLE).read_bytes(), b'x' * 1000)
            with self.assertRaises(signer.Refused):
                signer.restore_bundle({'bundle_sha256': '0' * 64}, encoded, values['bundle_sha256'])
            (tmp / signer.BUNDLE).write_bytes(b'tampered')
            with self.assertRaises(signer.Refused):
                signer.export_bundle(pins, tmp / 'out2')
        finally:
            os.chdir(cwd)


if __name__ == '__main__':
    unittest.main()
