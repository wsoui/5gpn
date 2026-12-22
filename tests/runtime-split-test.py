#!/usr/bin/env python3
"""Disposable checkout-only native runtime split/migration evidence."""
import importlib.util
import os
import pathlib
import socket
import stat
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('migration', ROOT / 'scripts/offline-writer-migrate.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def function(source, name):
    a = source.index(name + '() {')
    return source[a:source.index('\n}', a) + 2]

native = ['install.sh', 'scripts/cert-renew.sh', 'scripts/renew-hook.sh',
          'scripts/intercept-cert-renew.sh', 'scripts/configure-runtime-gate.sh',
          'scripts/cert-role-ctl.sh']
reference = ROOT / 'install.sh'
guard = function(reference.read_text(), 'native_runtime_split_is_ready')
for path in native:
    source = (ROOT / path).read_text()
    assert function(source, 'native_runtime_split_is_ready') == guard, path
    # Public occurrences may exist ONLY inside identical admission guard.
    rest = source.replace(guard, '').replace('Offline /run/5gpn private-state', 'Offline PUBLIC private-state')
    if path.endswith('cert-role-ctl.sh'):
        # Explicit UID10001 container-only staging branch.
        rest = rest.replace('[[ "$CERT_ROLE_CTL_STAGE_PARENT" == /run/5gpn ]]', '')
    import re
    assert not re.search(r'/run/5gpn(?=[/\s"\)])', rest), path
    assert '/run/5gpn-private' in source
for unit in ['5gpn-certbot-renew.service', '5gpn-intercept-cert.service']:
    new = (ROOT / 'etc/systemd' / unit).read_text()
    assert 'RuntimeDirectory=5gpn-private\n' in new
    assert 'RuntimeDirectoryMode=0700\n' in new and 'RuntimeDirectoryPreserve=yes\n' in new
    assert '/run/5gpn-private' in new
    baseline = pathlib.Path('/root/.openclaw/workspace/tmp/5gpn-review-evidence-20261220/installer-release-bundle/etc/systemd') / unit
    old = baseline.read_text()
    # Everything except ownership marker and private directory references equal.
    assert new.split('\n', 1)[1].replace('5gpn-private', '5gpn') == old.split('\n', 1)[1]
assert (ROOT / 'compose.yaml').read_bytes() == pathlib.Path('/root/.openclaw/workspace/tmp/5gpn-review-evidence-20261220/installer-release-bundle/compose.yaml').read_bytes()
assert 'profile_stage_parent=/run/5gpn\n' in (ROOT / 'scripts/gen-ios-profile.sh').read_text()
assert 'offline-writer-migrate.py' not in (ROOT / 'install.sh').read_text()
print('complete native private-path inventory, container exceptions, unit dependency/state preservation: PASS')

assert os.geteuid() == 0, 'root-owned disposable fixture required'
with tempfile.TemporaryDirectory(prefix='runtime-split-', dir=ROOT / 'tests') as tmp:
    root = pathlib.Path(tmp)
    run = root / 'run'
    run.mkdir()
    public = run / '5gpn'
    public.mkdir(mode=0o700)
    # Exercise exact shipped guard with path literals substituted ONLY to
    # relocate all filesystem effects into the fixture. id is identity double.
    fixture_guard = guard.replace('/run/5gpn', str(public))
    def admission(expected):
        script = 'set -eu\nid() { echo 65534; }\n' + fixture_guard + '\nnative_runtime_split_is_ready\n'
        p = subprocess.run(['bash', '-c', script], capture_output=True)
        assert (p.returncode == 0) == expected, p.stderr
    admission(False)  # legacy private root cannot be adopted as public
    os.chown(public, 0, 65534)
    public.chmod(0o750)
    admission(True)
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(public / 'config-writer.sock'))
    os.chown(public / 'config-writer.sock', 0, 65534)
    os.chmod(public / 'config-writer.sock', 0o660)
    admission(True)
    os.chmod(public / 'config-writer.sock', 0o666)
    admission(False)
    os.chmod(public / 'config-writer.sock', 0o660)
    (public / 'install.lock').touch()
    admission(False)
    (public / 'install.lock').unlink()
    sock.close()
    (public / 'config-writer.sock').unlink()
    os.chown(public, 0, 0)
    public.chmod(0o700)
    print('public root:service0750 + root:service0660 socket admission / legacy and mixed-state rejection: PASS')

    # Actual DAC traversal in a forked UID/GID65534 child. Make only this
    # synthetic ancestor traversable; no production directory metadata changes.
    root.chmod(0o755)
    run.chmod(0o755)
    private = run / 'dac-private'
    private.mkdir(mode=0o700)
    # Checkout lives below /root0700, so use inherited open dirfds to model
    # traversal at the trusted runtime root without widening /root.
    runtime_fd = os.open(run, os.O_RDONLY | os.O_DIRECTORY)
    os.chown(public, 0, 65534)
    public.chmod(0o750)
    child = os.fork()
    if child == 0:
        try:
            os.setgroups([])
            os.setgid(65534)
            os.setuid(65534)
            fd = os.open('5gpn', os.O_RDONLY | os.O_DIRECTORY, dir_fd=runtime_fd)
            os.close(fd)
            try:
                os.open('dac-private', os.O_RDONLY | os.O_DIRECTORY, dir_fd=runtime_fd)
                os._exit(2)
            except PermissionError:
                os._exit(0)
        except BaseException:
            os._exit(3)
    assert os.waitpid(child, 0)[1] == 0
    os.close(runtime_fd)
    private.rmdir()
    os.chown(public, 0, 0)
    public.chmod(0o700)
    print('actual dropped-UID public traversal succeeds / private0700 denied: PASS')

    config = root / 'config'
    config.mkdir()
    os.chown(config, 0, 65534)
    config.chmod(0o3770)
    content = b'proxies: [{name: leaf, password: keep, proxy-protocol: false, opaque: /root/canary}]\nrules: ["MATCH,leaf"]\n'
    (config / 'config.yaml').write_bytes(content)
    os.chown(config / 'config.yaml', 65534, 65534)
    os.chmod(config / 'config.yaml', 0o660)
    for name in ['install.lock', 'cert-renew.lock']:
        (public / name).touch(mode=0o600)
    old_inode = (public / 'install.lock').stat().st_ino
    node = config / 'config.yaml.5gpn-nodes.lock'
    node.touch(mode=0o600)
    old_node = node.stat().st_ino
    revision = m.hashlib.sha256(content).hexdigest()
    def make():
        return m.Migration(run=run, config=config, uid=65534, gid=65534)
    calls = []
    def offline(uid):
        assert uid == 65534
        calls.append(uid)
    # Destination creation race is refused even if the destination is empty.
    (run / '5gpn-private').mkdir(mode=0o700)
    fd_run = os.open(run, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            m.rename_noreplace(fd_run, '5gpn', '5gpn-private')
            raise AssertionError('rename replaced a concurrent private root')
        except FileExistsError:
            pass
    finally:
        os.close(fd_run)
    (run / '5gpn-private').rmdir()
    assert make().perform(revision, observe=offline)['state'] == 'planned'
    assert len(calls) == 2 and (public / 'install.lock').stat().st_ino == old_inode
    for name in ['configure-runtime-gate', '.cert-role-stage.stale', 'config-writer.sock']:
        (public / name).touch()
        try:
            make().perform(revision, observe=offline)
            raise AssertionError('unknown state accepted')
        except m.Refused:
            pass
        (public / name).unlink()
    try:
        make().perform('0' * 64, observe=offline)
        raise AssertionError('revision conflict accepted')
    except m.Refused:
        pass
    fd = os.open(node, os.O_RDWR)
    m.lock(fd)
    try:
        try:
            make().perform(revision, observe=offline)
            raise AssertionError('held lock accepted')
        except BlockingIOError:
            pass
    finally:
        os.close(fd)
    # Replacing a locked inode during the second observation must not create
    # an independent private lock domain even when its filename is unchanged.
    observations = 0
    def replace_private_lock(uid):
        global observations
        observations += 1
        if observations == 2:
            (public / 'install.lock').rename(public / 'held-lock')
            (public / 'install.lock').touch(mode=0o600)
            (public / 'held-lock').unlink()
    try:
        make().perform(revision, observe=replace_private_lock)
        raise AssertionError('replaced private lock accepted')
    except m.Refused:
        pass
    old_inode = (public / 'install.lock').stat().st_ino
    result = make().perform(revision, apply=True, observe=offline)
    assert result['state'] == 'migrated_offline_not_activated'
    assert (run / '5gpn-private/install.lock').stat().st_ino == old_inode
    assert node.stat().st_ino == old_node
    assert stat.S_IMODE((run / '5gpn-private').stat().st_mode) == 0o700
    assert public.stat().st_gid == 65534 and stat.S_IMODE(public.stat().st_mode) == 0o750
    assert not list(public.iterdir())
    for path in [config / 'config.yaml', node]:
        st = path.stat()
        assert st.st_uid == 0 and st.st_gid == 65534 and stat.S_IMODE(st.st_mode) == 0o640
    assert (config / 'config.yaml').read_bytes() == content
    try:
        make().perform(revision, apply=True, observe=offline)
        raise AssertionError('blind replay accepted')
    except m.Refused:
        pass
    print('offline plan/no writes, exact CAS, held locks, retained-state refusal, inode-preserving apply, no replay: PASS')

    # Failure injection covers durable-publication boundaries. State reports
    # are progress hints, not proof of crash durability or permission to replay.
    for fail_at, expected in [(1, 'private_root_renamed_not_synced'),
                              (2, 'config_metadata_started'),
                              (3, 'shared_lock_metadata_started'),
                              (5, 'public_root_created_not_secured')]:
        case = root / ('failure-' + str(fail_at))
        case.mkdir()
        r = case / 'run'; r.mkdir()
        c = case / 'config'; c.mkdir()
        os.chown(c, 0, 65534); c.chmod(0o3770)
        legacy = r / '5gpn'; legacy.mkdir(mode=0o700)
        (legacy / 'install.lock').touch(mode=0o600)
        inode = (legacy / 'install.lock').stat().st_ino
        (c / 'config.yaml').write_bytes(content)
        (c / 'config.yaml').chmod(0o600)
        # Intentionally absent shared lock exercises exclusive creation.
        migration = m.Migration(run=r, config=c, uid=65534, gid=65534)
        original = m.os.fsync
        syncs = [0]
        def failing_sync(fd):
            syncs[0] += 1
            if syncs[0] == fail_at:
                raise OSError('fixture durability failure')
            return original(fd)
        m.os.fsync = failing_sync
        try:
            try:
                migration.perform(revision, apply=True, observe=offline)
                raise AssertionError('injected failure ignored')
            except OSError:
                assert migration.state == expected, migration.state
        finally:
            m.os.fsync = original
        assert (c / 'config.yaml').read_bytes() == content
        assert (r / '5gpn-private/install.lock').stat().st_ino == inode
        try:
            migration.perform(revision, apply=True, observe=offline)
            raise AssertionError('partial migration replay accepted')
        except m.Refused:
            pass
    print('private lock replacement refusal + partial fsync failure states/byte preservation/replay refusal: PASS')
print('runtime split tests: PASS (no production paths/services touched)')
