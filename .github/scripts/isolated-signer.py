#!/usr/bin/python3 -I -S -B
"""Fresh-job StartOS package signer; stdlib only, run with `python3 -I -S -B`.

Subcommands:
  check-bundle    any no-key job: javascript/index.js must equal the reviewed pin.
  pin-bundle      developer machine, after review: write the bundle's digest into the pins file.
  export-bundle   no-key `checks` job: pin-check javascript/index.js, emit it as a job output.
  tools           no-key signer pre-step: digest-pinned start-cli + Node, pinned buildx builder.
  restore-bundle  no-key signer pre-step: decode the job output, require the reviewed pin.
  sign            key step: pops DEV_KEY before any child process, clears the environment,
                  refuses hook variables and job-spawned stray processes, checks the stable
                  key against the approved publisher BEFORE use, writes it O_EXCL 0600, runs
                  one direct pinned `start-cli s9pk pack` (never npm/make/init-workspace),
                  unlinks the key, then re-checks for stray processes and the packed signer.
RC runs never receive the publisher key; they sign with a throwaway key.
"""
import base64
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import urllib.request

# Must equal direct-release.py APPROVED_STABLE_SIGNER_SHA256 (enforced by tests).
APPROVED_STABLE_SIGNER_SHA256 = '1275c4ddc07dcbb0b7f279a94d2474f2ed7eb7a71fbd7f2e1f4794f3aac5a107'
ED25519_SPKI_PREFIX = bytes.fromhex('302a300506032b6570032100')
PINS = Path('.github/release/signer-pins.json')
BUNDLE = Path('javascript/index.js')
BUILDER = 'hf-signer'
OPENSSL = '/usr/bin/openssl'
GIT = '/usr/bin/git'
DOCKER = '/usr/bin/docker'
HOOK_NAMES = {'BASH_ENV', 'ENV', 'PROMPT_COMMAND', 'SHELLOPTS', 'BASHOPTS', 'NODE_OPTIONS', 'NODE_PATH',
              'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'BUILDX_CONFIG', 'BUILDKIT_HOST',
              'OPENSSL_CONF', 'OPENSSL_MODULES', 'PERL5OPT', 'RUBYOPT', 'GIT_EXEC_PATH', 'GIT_DIR',
              'GIT_WORK_TREE', 'GIT_SSH_COMMAND', 'GIT_ASKPASS'}
HOOK_PREFIXES = ('LD_', 'DYLD_', 'PYTHON', 'BASH_FUNC_', 'GIT_CONFIG')
ARCHES = ('x86_64', 'aarch64')
HEX64 = re.compile(r'[0-9a-f]{64}')


class Refused(Exception):
    pass


def sha256_file(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def load_pins(path=PINS):
    pins = json.loads(Path(path).read_text())
    if not HEX64.fullmatch(pins['bundle_sha256']):
        raise Refused('bundle pin malformed')
    for arch in ARCHES:
        for tool in ('start_cli', 'node'):
            if not HEX64.fullmatch(pins[tool][arch]['sha256']) or not pins[tool][arch]['url'].startswith('https://'):
                raise Refused('tool pin malformed')
    if not re.fullmatch(r'moby/buildkit:v[0-9.]+@sha256:[0-9a-f]{64}', pins['buildkit_image']):
        raise Refused('buildkit pin malformed')
    return pins


def refuse_hooks(environ):
    bad = sorted(k for k in environ if k in HOOK_NAMES or k.startswith(HOOK_PREFIXES))
    if bad:
        raise Refused('refusing injected hook variables: ' + ', '.join(bad))


# ---- process boundary ----------------------------------------------------

def _stat(proc, pid):
    raw = (Path(proc) / str(pid) / 'stat').read_text()
    rest = raw[raw.rindex(')') + 2:].split()
    return int(rest[1]), int(rest[19])  # ppid, starttime (clock ticks since boot)


def _uid(proc, pid):
    for line in (Path(proc) / str(pid) / 'status').read_text().splitlines():
        if line.startswith('Uid:'):
            return int(line.split()[1])
    raise Refused('unreadable process uid')


def stray_processes(proc='/proc', self_pid=None, uid=None):
    """Same-UID processes started at/after this job's Runner.Worker that are not
    this signer, its ancestors or its descendants. Earlier steps' daemons (even if
    reparented/detached) have a start time >= the worker's, so they are refused."""
    self_pid = os.getpid() if self_pid is None else self_pid
    uid = os.getuid() if uid is None else uid
    table = {}
    for entry in Path(proc).iterdir():
        if entry.name.isdigit():
            try:
                table[int(entry.name)] = (*_stat(proc, entry.name), _uid(proc, entry.name))
            except (FileNotFoundError, ProcessLookupError):
                continue
    if self_pid not in table:
        raise Refused('signer process missing from process table')
    ancestors, pid = set(), table[self_pid][0]
    while pid > 1 and pid in table and pid not in ancestors:
        ancestors.add(pid)
        pid = table[pid][0]
    worker = table[self_pid][0]  # the step process's parent: this job's Runner.Worker
    job_start = table[worker][1] if worker in table else 0

    def descends(p):
        seen = set()
        while p > 1 and p in table and p not in seen:
            if p == self_pid:
                return True
            seen.add(p)
            p = table[p][0]
        return False

    return sorted(p for p, (ppid, start, puid) in table.items()
                  if puid == uid and p != self_pid and p not in ancestors and p != 1
                  and start >= job_start and not descends(p))


def require_no_strays(check, when):
    strays = check()
    if strays:
        raise Refused(f'{len(strays)} job-spawned stray process(es) present {when}; refusing')


# ---- key handling (never printed) ----------------------------------------

def public_key_raw(pem):
    if not (pem.startswith(b'-----BEGIN PRIVATE KEY-----\n') and pem.count(b'-----BEGIN') == 1):
        raise Refused('key must be one unencrypted PKCS#8 PEM private key')
    der = subprocess.run([OPENSSL, 'pkey', '-passin', 'pass:', '-pubout', '-outform', 'DER'],
                         input=pem, capture_output=True, env={}, timeout=30).stdout
    if len(der) != 44 or not der.startswith(ED25519_SPKI_PREFIX):
        raise Refused('key is not an Ed25519 private key')
    return der[12:]


def throwaway_key():
    return subprocess.run([OPENSSL, 'genpkey', '-algorithm', 'ed25519'], capture_output=True,
                          env={}, check=True, timeout=30).stdout


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()


# ---- subcommands ---------------------------------------------------------

def check_bundle(pins):
    actual = sha256_file(BUNDLE)
    if actual != pins['bundle_sha256']:
        raise Refused(f'javascript/index.js is {actual}, not the reviewed pin {pins["bundle_sha256"]}; '
                      'review the change, run `isolated-signer.py pin-bundle` and commit ' + str(PINS))


def pin_bundle(pins, path=PINS):
    pins['bundle_sha256'] = sha256_file(BUNDLE)
    Path(path).write_text(json.dumps(pins, indent=2) + '\n')


def export_bundle(pins, output_path):
    check_bundle(pins)
    blob = base64.b64encode(lzma.compress(BUNDLE.read_bytes(), preset=9)).decode()
    # GitHub estimates job outputs as UTF-16 and caps one job near 1 MB.
    # Reserve room for the other outputs and fail before dispatching sign jobs.
    if len(blob) * 2 + 4096 >= 1_000_000:
        raise Refused('no-key bundle exceeds the bounded job-output budget')
    with open(output_path, 'a') as f:
        f.write(f"bundle_sha256={pins['bundle_sha256']}\n")
        # Linux limits each single environment argument to about 128 KiB.
        # Six fixed outputs of at most 100,000 characters stay below that cap;
        # the aggregate UTF-16 job-output budget is checked above.
        for i in range(6):
            f.write(f'bundle_xz_part_{i}={blob[i * 100_000:(i + 1) * 100_000]}\n')


def restore_bundle(pins, blob, expected):
    if expected != pins['bundle_sha256']:
        raise Refused('checks job bundle digest differs from the reviewed pin')
    data = lzma.decompress(base64.b64decode(blob, validate=True))
    if hashlib.sha256(data).hexdigest() != expected:
        raise Refused('transferred bundle digest mismatch')
    BUNDLE.parent.mkdir(exist_ok=False)
    fd = os.open(BUNDLE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)


def install_tools(pins, arch, dest):
    dest = Path(dest)
    (dest / 'bin').mkdir(parents=True, exist_ok=False)
    def fetch(spec):
        with urllib.request.urlopen(spec['url'], timeout=300) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != spec['sha256']:
            raise Refused('pinned tool digest mismatch')
        return data
    cli = dest / 'bin/start-cli'
    cli.write_bytes(fetch(pins['start_cli'][arch]))
    node_spec = pins['node'][arch]
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(fetch(node_spec)))) as tar:
        member = tar.getmember(node_spec['member'])
        handle = tar.extractfile(member) if member.isfile() else None
        if handle is None:
            raise Refused('pinned node member is not a regular file')
        (dest / 'bin/node').write_bytes(handle.read())
    for p in (cli, dest / 'bin/node'):
        p.chmod(0o755)
    subprocess.run([DOCKER, 'buildx', 'create', '--name', BUILDER, '--driver', 'docker-container',
                    '--driver-opt', 'image=' + pins['buildkit_image']], check=True, stdout=subprocess.DEVNULL)


def sign(environ, *, pins, workspace, check_procs=stray_processes, start_cli_sha=None):
    """environ is consumed: DEV_KEY is popped first and the mapping cleared."""
    key = environ.pop('DEV_KEY', '').encode()
    cfg = {k: environ.get(k, '') for k in ('MODE', 'ARCH', 'EXPECTED_SHA', 'BUNDLE_SHA256',
                                           'SIGNER_TOOLS', 'HOME')}
    hooks = [k for k in environ]
    environ.clear()
    refuse_hooks(hooks)
    mode, arch = cfg['MODE'], cfg['ARCH']
    if mode not in ('rc', 'stable') or arch not in ARCHES:
        raise Refused('invalid mode or architecture')
    if mode == 'stable' and not key:
        raise Refused('stable publication requires the approved publisher key; no fallback')
    if mode == 'rc' and key:
        raise Refused('RC runs must not receive the publisher key')
    ws = Path(workspace)
    tools = Path(cfg['SIGNER_TOOLS'])
    if not (tools.is_absolute() and Path(cfg['HOME']).is_absolute()):
        raise Refused('tool and home paths must be absolute')
    git_env = {'PATH': '/usr/bin:/bin', 'GIT_CONFIG_NOSYSTEM': '1', 'HOME': str(tools)}
    head = subprocess.run([GIT, 'rev-parse', 'HEAD'], cwd=ws, env=git_env, capture_output=True,
                          text=True, check=True).stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', cfg['EXPECTED_SHA']) or head != cfg['EXPECTED_SHA']:
        raise Refused('checkout is not the reviewed commit')
    if subprocess.run([GIT, 'status', '--porcelain', '--untracked-files=no'], cwd=ws, env=git_env,
                      capture_output=True, text=True, check=True).stdout:
        raise Refused('tracked files modified before signing')
    if sha256_file(ws / BUNDLE) != pins['bundle_sha256'] or cfg['BUNDLE_SHA256'] != pins['bundle_sha256']:
        raise Refused('bundle is not the reviewed no-key bundle')
    cli = tools / 'bin/start-cli'
    if sha256_file(cli) != (start_cli_sha or pins['start_cli'][arch]['sha256']):
        raise Refused('start-cli is not the pinned binary')
    keydir = ws / '.startos'
    if os.path.lexists(keydir):
        raise Refused('.startos already exists before key provisioning')
    require_no_strays(check_procs, 'before key provisioning')
    if mode == 'rc':
        key = throwaway_key()
    raw = public_key_raw(key)
    if mode == 'stable' and fingerprint(raw) != APPROVED_STABLE_SIGNER_SHA256:
        raise Refused('key does not match the approved publisher identity; not used')
    if mode == 'rc' and fingerprint(raw) == APPROVED_STABLE_SIGNER_SHA256:
        raise Refused('RC must never be signed by the publisher identity')
    out = ws / f'hyperframes_{arch}.s9pk'
    keyfile = keydir / 'build.key.pem'
    keydir.mkdir(mode=0o700)
    try:
        fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(key)
        del key
        pack_env = {'PATH': f'{tools}/bin:/usr/bin:/bin', 'HOME': cfg['HOME'],
                    'BUILDX_BUILDER': BUILDER, 'LANG': 'C.UTF-8'}
        subprocess.run([str(cli), 's9pk', 'pack', f'--arch={arch}', '-o', str(out)], cwd=ws,
                       env=pack_env, stdin=subprocess.DEVNULL, check=True, timeout=3 * 3600)
    finally:
        if os.path.lexists(keyfile):
            os.unlink(keyfile)
        keydir.rmdir()
    if os.path.lexists(keydir):
        raise Refused('key directory survived signing')
    require_no_strays(check_procs, 'after signing (possible key exfiltration); artifact rejected')
    with open(out, 'rb') as f:
        header = f.read(35)
    if header[:3] != b';;\x02' or header[3:35] != raw:
        raise Refused('packed signer does not match the provisioned key')
    return {'mode': mode, 'arch': arch, 'signer_sha256': fingerprint(raw), 'package_sha256': sha256_file(out)}


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ''
    try:
        if cmd == 'sign':
            report = sign(os.environ, pins=load_pins(), workspace=os.getcwd())
            print(json.dumps(report, sort_keys=True))
            return 0
        pins = load_pins()
        # check-bundle and pin-bundle only hash a file, on developer machines too.
        if cmd == 'check-bundle':
            return check_bundle(pins) or 0
        if cmd == 'pin-bundle':
            return pin_bundle(pins) or 0
        refuse_hooks(os.environ)
        if cmd == 'export-bundle':
            export_bundle(pins, os.environ['GITHUB_OUTPUT'])
        elif cmd == 'restore-bundle':
            restore_bundle(pins, ''.join(os.environ[f'BUNDLE_XZ_PART_{i}'] for i in range(6)),
                           os.environ['BUNDLE_SHA256'])
        elif cmd == 'tools':
            install_tools(pins, os.environ['ARCH'], os.environ['SIGNER_TOOLS'])
        else:
            raise Refused('unknown subcommand')
    except Refused as exc:
        print(f'isolated-signer: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
