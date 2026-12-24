"""Repository wiring contracts; no GitHub network or credentials required."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]

class WorkflowTests(unittest.TestCase):
    def test_no_actions_artifact_service_in_any_workflow(self):
        for path in (ROOT/'.github/workflows').glob('*.yml'):
            text = path.read_text()
            for forbidden in ('actions/upload-artifact', 'actions/download-artifact', 'softprops/action-gh-release'):
                self.assertNotIn(forbidden, text, str(path))
    def test_stable_entrypoints_share_gated_direct_delivery(self):
        for name in ('tagAndRelease.yml', 'release.yml'):
            text = (ROOT/'.github/workflows'/name).read_text()
            self.assertIn('uses: ./.github/workflows/directRelease.yml', text)
            self.assertIn('expected_sha: ${{ github.sha }}', text)
            self.assertNotIn('git push', text)
    def test_existing_build_entrypoint_can_dispatch_premerge_rc(self):
        text = (ROOT/'.github/workflows/build.yml').read_text()
        self.assertIn('deliver_assets:', text)
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.deliver_assets", text)
        self.assertIn('expected_sha: ${{ inputs.expected_sha }}', text)

    def test_pr_build_readonly_no_secrets(self):
        text = (ROOT/'.github/workflows/build.yml').read_text()
        pr_jobs = text.split('  deliver_rc:')[0]
        self.assertNotIn('contents: write', pr_jobs)
        self.assertNotIn('secrets.', text)
        self.assertNotIn('pull_request_target', text)
    def test_direct_gate_uses_same_runner_and_id(self):
        text = (ROOT/'.github/workflows/directRelease.yml').read_text()
        self.assertLess(text.index('native-package-qa.py'), text.index('direct-release.py upload'))
        self.assertIn('needs: [checks, prepare, native]', text)
        self.assertIn('release_id:', text)
        self.assertIn('persist-credentials: false', text)
        self.assertNotIn('continue-on-error: true\n        uses:', text)

    def test_packed_qa_tools_and_non_destructive_storage_diagnostics(self):
        text = (ROOT/'.github/workflows/directRelease.yml').read_text()
        self.assertIn('squashfs-tools squashfs-tools-ng', text)
        self.assertIn('command -v sqfs2tar', text)
        self.assertIn('docker system df', text)
        self.assertIn('df -hT', text)
        self.assertIn('df -i', text)
        self.assertIn('du -xsh', text)
        self.assertIn('trap storage_diagnostics EXIT', text)
        for forbidden in ('prune', 'rm -rf', 'docker system clean'):
            self.assertNotIn(forbidden, text)

    def test_fresh_signer_job_runs_no_mutable_or_untrusted_code(self):
        import re
        text = (ROOT/'.github/workflows/directRelease.yml').read_text()
        native = text.split('\n  native:\n')[1].split('\n  finalize:\n')[0]
        uses = re.findall(r'uses: (\S+)', native)
        self.assertEqual(uses, ['actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803'])
        for forbidden in ('@master', 'npm ', 'npx ', 'make ', 'init-workspace', 'init-key', 'GITHUB_ENV',
                          'GITHUB_PATH', 'setup-node', 'setup-build-env', 'start-cli s9pk pack'):
            self.assertNotIn(forbidden, native)
        sign = native.index('name: Sign at the isolated key boundary')
        self.assertLess(native.index('restore-bundle'), sign)
        self.assertLess(sign, native.index('native-package-qa.py'))
        self.assertIn('shell: /usr/bin/python3 -I -S -B {0}', native[sign:native.index('native-package-qa.py')])
        self.assertIn("environment: ${{ needs.checks.outputs.mode == 'stable' && 'stable-signing' || 'rc-no-key' }}", native)

    def test_publisher_key_reaches_only_stable_sign_step(self):
        text = (ROOT/'.github/workflows/directRelease.yml').read_text()
        self.assertEqual(text.count('secrets.DEV_KEY'), 1)
        self.assertIn("DEV_KEY: ${{ needs.checks.outputs.mode == 'stable' && secrets.DEV_KEY || '' }}", text)
        build = (ROOT/'.github/workflows/build.yml').read_text()
        self.assertNotIn('DEV_KEY', build)

    def test_no_key_bundle_built_only_in_checks(self):
        text = (ROOT/'.github/workflows/directRelease.yml').read_text()
        checks = text.split('\n  prepare:\n')[0]
        self.assertIn('isolated-signer.py export-bundle', checks)
        for i in range(6):
            self.assertIn(f'bundle_xz_part_{i}: ${{{{ steps.bundle.outputs.bundle_xz_part_{i} }}}}', checks)

    def test_pr_checks_fail_on_a_stale_bundle_pin(self):
        text = (ROOT/'.github/workflows/build.yml').read_text()
        checks = text.split('\n  build:\n')[0]
        self.assertIn('isolated-signer.py check-bundle', checks)
        self.assertLess(checks.index('npm run build'), checks.index('check-bundle'))

    def test_pr_checks_fail_on_a_bundle_over_the_job_output_budget(self):
        text = (ROOT/'.github/workflows/build.yml').read_text()
        checks = text.split('\n  build:\n')[0]
        self.assertIn('isolated-signer.py export-bundle', checks)
        self.assertLess(checks.index('npm run build'), checks.index('export-bundle'))

    def test_key_dir_never_tracked_or_in_image_context(self):
        ignore = (ROOT/'.dockerignore').read_text().splitlines()
        self.assertEqual([l for l in ignore if l and not l.startswith('#')][0], '*')
        self.assertFalse(any('.startos' in l for l in ignore if l.startswith('!')))
        import subprocess
        tracked = subprocess.run(['git', 'ls-files', '.startos'], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(tracked.stdout, '')

if __name__ == '__main__':
    unittest.main()
