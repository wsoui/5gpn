#!/usr/bin/env python3
"""Operator-only, offline fixed-path migration. NOT installed or auto-invoked.

Default --plan is read-only. --apply requires explicit maintenance confirmation
and exact pre-reviewed config digest. The operator must exclude ALL other root
writers (including external CLI/manual edits); process observations cannot prove
future quiescence. No service control or config parsing is performed here. No backup/config bytes
are copied or rewritten; metadata changes are limited to the pinned config and
its fixed shared lock. Existing backup ownership needs separate reviewed policy.
"""
import argparse
import ctypes
import grp
import fcntl
import hashlib
import json
import os
import pathlib
import pwd
import stat
import subprocess

UNITS = (
    '5gpn-mihomo.service', '5gpn-config-writer.socket',
    '5gpn-config-writer.service', '5gpn-config-validator.service',
    '5gpn-certbot-renew.service', '5gpn-certbot-renew.timer',
    '5gpn-intercept-cert.service', '5gpn-intercept-cert.timer',
    '5gpn-intercept-cert.path',
)
CONFIRM = 'all-writers-stopped-root-writers-excluded'

class Refused(Exception):
    pass

def require(value, message):
    if not value:
        raise Refused(message)

def no_acl(fd):
    require(not any(n in os.listxattr(fd) for n in
                    ('system.posix_acl_access', 'system.posix_acl_default')),
            'ACL requires separate reviewed migration')

def identity(st):
    return (st.st_dev, st.st_ino)

def open_dir(path, leaf_uid=0, leaf_gid=0, leaf_mode=None):
    """No-follow descriptor walk; ancestors root-owned/nonwritable."""
    path = pathlib.Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'noncanonical fixed directory')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in path.parts[1:]:
            st = os.fstat(fd)
            require(st.st_uid == 0 and not st.st_mode & 0o022, 'unsafe directory ancestor')
            no_acl(fd)
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = nxt
        no_acl(fd)
        leaf = os.fstat(fd)
        require(leaf.st_uid == leaf_uid and
                (leaf_mode is None and not leaf.st_mode & 0o022 or
                 leaf_mode is not None and stat.S_IMODE(leaf.st_mode) == leaf_mode
                 and leaf.st_gid == leaf_gid), 'unsafe leaf directory metadata')
        return fd
    except BaseException:
        os.close(fd)
        raise

def checked_file(directory, name, uid_set, gid_set, modes, create=False):
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    fd = os.open(name, flags, 0o600, dir_fd=directory)
    try:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid in uid_set
                and st.st_gid in gid_set and stat.S_IMODE(st.st_mode) in modes,
                'unsafe file metadata: ' + name)
        no_acl(fd)
        require(identity(st) == identity(os.stat(name, dir_fd=directory, follow_symlinks=False)),
                'file identity changed: ' + name)
        return fd
    except BaseException:
        os.close(fd)
        raise

def rename_noreplace(directory, source, destination):
    # A concurrently appearing empty private root must not be overwritten.
    libc = ctypes.CDLL(None, use_errno=True)
    call = getattr(libc, 'renameat2', None)
    require(call is not None, 'renameat2 unavailable; no unsafe rename fallback')
    call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    call.restype = ctypes.c_int
    if call(directory, os.fsencode(source), directory, os.fsencode(destination), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))

def lock(fd):
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

def digest(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    h = hashlib.sha256()
    size = 0
    while True:
        b = os.read(fd, 65536)
        if not b:
            break
        size += len(b)
        require(size <= 16 << 20, 'config exceeds migration byte limit')
        h.update(b)
    return h.hexdigest()

def observe_offline(uid):
    # Read-only manager queries. Unknown manager/errors/transitional units fail.
    for unit in UNITS:
        result = subprocess.run(['/usr/bin/systemctl', 'show', unit,
                                 '--property=LoadState,ActiveState,Job', '--no-pager'],
                                text=True, capture_output=True, timeout=10, check=True)
        values = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        require(values.get('LoadState') in {'loaded', 'not-found'}, 'unknown unit load state: ' + unit)
        require(values.get('ActiveState') == 'inactive' and values.get('Job') in {'', '0'},
                'unit/job is not quiescent: ' + unit)
    for entry in pathlib.Path('/proc').iterdir():
        if entry.name.isdigit():
            try:
                status = (entry / 'status').read_text()
            except FileNotFoundError:
                continue
            line = next((v for v in status.splitlines() if v.startswith('Uid:')), '')
            require(str(uid) not in line.split()[1:], 'service UID still has a process')

class Migration:
    """Paths are constructor-bound for checkout fixture tests, never CLI args."""
    def __init__(self, run='/run', config='/etc/5gpn/mihomo', uid=None, gid=None):
        self.run = pathlib.Path(run)
        self.config = pathlib.Path(config)
        self.uid, self.gid = uid, gid
        self.state = 'not_started'

    def perform(self, revision, apply=False, observe=observe_offline):
        require(os.geteuid() == 0, 'root operator required')
        require(self.uid not in {None, 0} and self.gid not in {None, 0}, 'non-root service identity required')
        require(len(revision) == 64 and all(c in '0123456789abcdef' for c in revision), 'exact config digest required')
        observe(self.uid)
        old_umask = os.umask(0o077)
        descriptors = []
        private_locks = []
        try:
            run = open_dir(self.run)
            descriptors.append(run)
            st = os.fstat(run)
            require(st.st_uid == 0 and not st.st_mode & 0o022, 'unsafe runtime root')
            names = set(os.listdir(run))
            require('5gpn' in names and '5gpn-private' not in names,
                    'requires legacy private root and absent new root; no automatic adoption/recovery')
            old = os.open('5gpn', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=run)
            descriptors.append(old)
            old_st = os.fstat(old)
            require(old_st.st_uid == 0 and old_st.st_gid == 0 and stat.S_IMODE(old_st.st_mode) == 0o700,
                    'legacy runtime root is not root:root0700')
            no_acl(old)
            require(set(os.listdir(old)) <= {'install.lock', 'cert-renew.lock'},
                    'retained gate/stage/socket/unknown state; recover separately, never discard')
            # Existing lock inodes are retained across directory rename. Never
            # invent substitute lock inodes in a live/uncertain old root.
            for name in ('install.lock', 'cert-renew.lock'):
                if name in os.listdir(old):
                    fd = checked_file(old, name, {0}, {0}, {0o600})
                    descriptors.append(fd)
                    lock(fd)
                    private_locks.append((name, fd))
            cfg = open_dir(self.config, leaf_uid=0, leaf_gid=self.gid, leaf_mode=0o3770)
            descriptors.append(cfg)
            st = os.fstat(cfg)
            require(st.st_uid == 0 and st.st_gid == self.gid and stat.S_IMODE(st.st_mode) == 0o3770,
                    'config directory must already be root:service3770')
            file_fd = checked_file(cfg, 'config.yaml', {0, self.uid}, {0, self.gid}, {0o600, 0o640, 0o660})
            descriptors.append(file_fd)
            require(digest(file_fd) == revision, 'config revision conflict')
            node_name = 'config.yaml.5gpn-nodes.lock'
            node_exists = node_name in os.listdir(cfg)
            if node_exists:
                node = checked_file(cfg, node_name, {0, self.uid}, {0, self.gid}, {0o600, 0o640, 0o660})
                descriptors.append(node)
                lock(node)
            observe(self.uid)
            require(identity(os.stat('5gpn', dir_fd=run, follow_symlinks=False)) == identity(old_st), 'runtime root changed')
            require(set(os.listdir(old)) <= {'install.lock', 'cert-renew.lock'}, 'runtime state appeared')
            require(set(os.listdir(old)) == {name for name, _ in private_locks}, 'private lock set changed')
            for name, fd in private_locks:
                require(identity(os.fstat(fd)) == identity(os.stat(name, dir_fd=old, follow_symlinks=False)),
                        'private lock identity changed')
            require(identity(os.fstat(cfg)) == identity(os.stat(self.config, follow_symlinks=False)),
                    'config directory changed')
            require(node_exists == (node_name in os.listdir(cfg)), 'shared lock appeared or disappeared')
            require(digest(file_fd) == revision, 'config changed under lock')
            for fd, name in [(file_fd, 'config.yaml')] + ([(node, node_name)] if node_exists else []):
                require(identity(os.fstat(fd)) == identity(os.stat(name, dir_fd=cfg, follow_symlinks=False)), 'target changed')
            if not apply:
                return {'state': 'planned', 'revision': revision,
                        'operations': ['rename legacy private root preserving lock inodes',
                                       'secure config metadata without changing bytes',
                                       'secure existing shared lock or create exclusively',
                                       'create public root:service0750 (no socket/unit activation)']}
            # Past this point failures are partial/uncertain, never auto-retried
            # or rolled back. Emit state rather than a fake all-or-nothing claim.
            self.state = 'publication_started'
            rename_noreplace(run, '5gpn', '5gpn-private')
            self.state = 'private_root_renamed_not_synced'
            os.fsync(run)
            self.state = 'private_root_relocated'
            self.state = 'config_metadata_started'
            os.fchown(file_fd, 0, self.gid)
            os.fchmod(file_fd, 0o640)
            os.fsync(file_fd)
            require(digest(file_fd) == revision, 'config changed after metadata migration')
            if not node_exists:
                node = checked_file(cfg, node_name, {0}, {self.gid}, {0o600}, create=True)
                descriptors.append(node)
                lock(node)
            self.state = 'shared_lock_metadata_started'
            os.fchown(node, 0, self.gid)
            os.fchmod(node, 0o640)
            os.fsync(node)
            os.fsync(cfg)
            self.state = 'config_and_shared_lock_secured'
            # Never chmod/adopt old /run/5gpn. It was renamed intact; public
            # root is a distinct new inode and remains socket-free/inactive.
            os.mkdir('5gpn', 0o700, dir_fd=run)
            self.state = 'public_root_created_not_secured'
            public = os.open('5gpn', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=run)
            descriptors.append(public)
            os.fchown(public, 0, self.gid)
            os.fchmod(public, 0o750)
            os.fsync(public)
            os.fsync(run)
            self.state = 'migrated_offline_not_activated'
            return {'state': self.state, 'revision': revision, 'runtime': 'not_attempted'}
        finally:
            for fd in reversed(descriptors):
                os.close(fd)
            os.umask(old_umask)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--plan', action='store_true')
    mode.add_argument('--apply', action='store_true')
    parser.add_argument('--revision', required=True)
    parser.add_argument('--confirm-offline')
    args = parser.parse_args()
    migration = None
    try:
        require(not args.apply or args.confirm_offline == CONFIRM, 'explicit offline maintenance confirmation required')
        account = pwd.getpwnam('fivegpn')
        require([p.pw_name for p in pwd.getpwall() if p.pw_uid == account.pw_uid] == ['fivegpn'], 'service UID alias')
        group = grp.getgrnam('fivegpn')
        require(group.gr_gid == account.pw_gid and not group.gr_mem, 'unexpected service group membership')
        require([g.gr_name for g in grp.getgrall() if g.gr_gid == account.pw_gid] == ['fivegpn'], 'service GID alias')
        require([p.pw_name for p in pwd.getpwall() if p.pw_gid == account.pw_gid] == ['fivegpn'], 'shared primary service GID')
        require(os.getgrouplist('fivegpn', account.pw_gid) == [account.pw_gid], 'supplementary service groups')
        migration = Migration(uid=account.pw_uid, gid=account.pw_gid)
        print(json.dumps(migration.perform(args.revision, args.apply)))
        return 0
    except (Refused, OSError, KeyError, subprocess.SubprocessError) as error:
        # Metadata/state only; config contents and credentials never printed.
        print(json.dumps({'state': migration.state if migration else 'not_started',
                          'error': str(error), 'retry': 'operator_reconciliation_required'}))
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
