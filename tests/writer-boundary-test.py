#!/usr/bin/env python3
"""Offline shell fixtures. Extract definitions; never source/run the installer.
Subprocess doubles only replace command dispatch in child bash; no services,
accounts, /etc, /opt, downloads or real mihomo are touched.
"""
import hashlib
import shlex
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
installer = (ROOT / 'install.sh').read_text()
boundary = (ROOT / 'scripts/writer-boundary.sh').read_text()
gate = (ROOT / 'scripts/configure-runtime-gate.sh').read_text()

def function(source, name):
    start = source.index(name + '() {')
    end = source.index('\n}', start) + 2
    return source[start:end]

def run(name, script):
    proc = subprocess.run(['bash', '-c', 'set -euo pipefail\n' + script], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(f'{name}: {"PASS" if proc.returncode == 0 else "FAIL"}')
    if proc.stdout:
        print(proc.stdout.rstrip())
    assert proc.returncode == 0

base = 'err() { printf "expected rejection: %s\\n" "$*" >&2; }\n' + boundary
with tempfile.TemporaryDirectory(prefix='writer-boundary-', dir=ROOT / 'tests') as td:
    temp = pathlib.Path(td)
    candidate = temp / 'candidate.yaml'
    core = temp / 'core.bin'
    candidate.write_text('proxies: [{name: opaque, type: ss, password: secret, proxy-protocol: false, certificate: /root/canary, future: {url: https://invalid.invalid}}]\nrules: ["MATCH,leaf"]\n')
    core.write_text('not an executable\n')
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    setup = base + f'candidate={str(candidate)!r}\ncore={str(core)!r}\n'
    # Bash permits slash-bearing function names: intercept the exact absolute
    # production command without introducing a production executable override.
    double = r'''
/usr/sbin/runuser() {
    local expected=(-u fivegpn -- /usr/bin/env -i PATH=/usr/bin:/bin HOME=/nonexistent /opt/5gpn/bin/5gpn-config-check validate --revision "$EXPECTED_REV" --core-sha256 "$EXPECTED_BUILD")
    [[ "$#" == "${#expected[@]}" ]] || return 80
    local i
    for ((i=0; i<${#expected[@]}; i++)); do [[ "$1" == "${expected[$i]}" ]] || return 81; shift; done
    set -- "${expected[@]}"
    [[ "$*" != *"$core"* && "$*" != *"$candidate"* ]] || return 82
    local revision="${11}" build="${13}"
    [[ ! -e /proc/self/fd/7 && ! -e /proc/self/fd/8 && ! -e /proc/self/fd/9 ]] || return 83
    cmp -s - "$candidate" || return 84
    case "${MODE:-ok}" in
      missing) return 127 ;;
      changed) printf '# concurrent\n' >> "$candidate" ;;
      mismatch) revision=bad ;;
      false-complete) COMPLETE=false ;;
      absent-complete) printf '{"version":1,"accepted":true,"revision":"%s","core_sha256":"%s","scope":"full"}\n' "$revision" "$build"; return ;;
      incomplete) printf '{"version":1,"accepted":true}\n'; return ;;
    esac
    printf '{"version":1,"accepted":true,"revision":"%s","core_sha256":"%s","scope":"%s","compatibility_complete":%s}\n' "$revision" "$build" "${SCOPE:-full}" "${COMPLETE:-true}"
}
'''
    setup += f'EXPECTED_REV={digest}\nEXPECTED_BUILD={hashlib.sha256(core.read_bytes()).hexdigest()}\n'
    run('fixed non-root validator identity + byte stream + bound receipt', setup + double + '\nexec 7<"$candidate"; exec 8<"$candidate"; exec 9<"$candidate"; fivegpn_config_check "$candidate" "$core"')
    for mode in ['missing', 'mismatch', 'incomplete', 'changed', 'structural', 'false-complete', 'absent-complete']:
        scope = 'SCOPE=structural' if mode == 'structural' else ''
        run('validator ' + mode, setup + double + f'\nMODE={mode}\n{scope}\nif fivegpn_config_check "$candidate" "$core"; then exit 1; fi')
    # Fixture mutations made by adversarial double must not be counted as writer output.
    candidate.write_text(candidate.read_text().removesuffix('# concurrent\n'))
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == digest
    payload = temp / 'node.yaml'
    payload.write_bytes(b'name: leaf\nsecret: keep\nopaque: /root/key\ncertificate: |\n  line1\n  line2\n\n')
    managed = base + f'payload_file={shlex.quote(str(payload))}\n' + r'''
MIHOMO_BIN=/opt/5gpn/bin/5gpn-mihomo
MIHOMO_DIR=/etc/5gpn/mihomo
NODE_REV=$(printf 'a%.0s' {1..64})
FALLBACK_REV=$(printf 'b%.0s' {1..32})
/usr/sbin/runuser() {
 local expected=(-u fivegpn -- /usr/bin/env -i PATH=/usr/bin:/bin HOME=/nonexistent /opt/5gpn/bin/5gpn-mihomo 5gpn-nodes "${operation[@]}")
 [[ "$#" == "${#expected[@]}" ]]
 local i
 for ((i=0; i<${#expected[@]}; i++)); do [[ "$1" == "${expected[$i]}" ]] || return 81; shift; done
 [[ ! -e /proc/self/fd/7 && ! -e /proc/self/fd/8 && ! -e /proc/self/fd/9 ]]
 if [[ "$HAS_PAYLOAD" == yes ]]; then cmp -s - "$payload_file"; else [[ -z "$(cat)" ]]; fi
}
exec 7<"$payload_file"; exec 8<"$payload_file"; exec 9<"$payload_file"
HAS_PAYLOAD=yes
operation=(import --dry-run --revision "$NODE_REV")
fivegpn_nodes_client "${operation[@]}" < "$payload_file"
operation=(import --revision "$NODE_REV")
fivegpn_nodes_client "${operation[@]}" < "$payload_file"
operation=(update --revision "$NODE_REV" --name leaf)
fivegpn_nodes_client "${operation[@]}" < "$payload_file"
HAS_PAYLOAD=no
operation=(list); fivegpn_nodes_client "${operation[@]}" < /dev/null
operation=(delete --revision "$NODE_REV" --name leaf)
fivegpn_nodes_client "${operation[@]}" < /dev/null
operation=(fallback-get); fivegpn_nodes_client "${operation[@]}" < /dev/null
fivegpn_fallback_get < /dev/null
operation=(fallback-set --revision "$FALLBACK_REV" --group leaf)
fivegpn_nodes_client "${operation[@]}" < /dev/null
fivegpn_fallback_set "$FALLBACK_REV" leaf < /dev/null
if fivegpn_nodes_client list --config /tmp/operator; then exit 1; fi
if fivegpn_nodes_client list --config=/tmp/operator; then exit 1; fi
if fivegpn_nodes_client update --revision "$NODE_REV" --name leaf extra; then exit 1; fi
if fivegpn_nodes_client fallback-set --revision "$NODE_REV" --group leaf; then exit 1; fi
if fivegpn_fallback_set "$NODE_REV" leaf; then exit 1; fi
MIHOMO_BIN=/tmp/chosen
if fivegpn_nodes_client list; then exit 1; fi
'''
    run('exact managed commands, wrappers, closed FDs and byte-for-byte secret YAML stdin', managed)
    apply = function(installer, 'fivegpn_apply_node_change')
    runtime_apply = function(installer, 'fivegpn_apply_saved_runtime')
    run('uncertainty, saved/newer CAS and no replay/reload/restart', base + apply + r'''
load_cert_role_helpers() { :; }
fivegpn_apply_saved_runtime() { [[ "$1" =~ ^[0-9a-f]{64}$ ]] || exit 59; return 1; }
fivegpn_nodes_snapshot() { printf '{"revision":"%s"}' "$CURRENT"; }
fivegpn_reload_operator_config() { echo forbidden-reload; exit 51; }
restart_services() { echo forbidden-restart; exit 52; }
CURRENT=$(printf 'a%.0s' {1..64})
for state in commit_unknown not_saved saved; do
 receipt=$(printf '{"save":"%s","revision":"%s","saved_revision":"%s"}' "$state" "$CURRENT" "$CURRENT")
 if fivegpn_apply_node_change "$receipt" import; then exit 1; fi
done
receipt=$(printf '{"save":"saved","revision":"%s","saved_revision":"%s"}' "$CURRENT" "$CURRENT")
CURRENT=$(printf 'b%.0s' {1..64})
if fivegpn_apply_node_change "$receipt" delete; then exit 1; fi
CURRENT=$(printf 'a%.0s' {1..64})
receipt=$(printf '{"save":"saved","revision":"%s","saved_revision":"%s"}' "${CURRENT:0:32}" "$CURRENT")
fivegpn_fallback_receipt_is_saved "$receipt"
if fivegpn_node_receipt_is_saved "$receipt"; then exit 1; fi
if fivegpn_apply_node_change "$receipt" fallback; then exit 1; fi
CURRENT=$(printf 'b%.0s' {1..64})
if fivegpn_apply_node_change "$receipt" fallback; then exit 1; fi
''')
    run('fixed apply endpoint: bound success, strict receipts, transport uncertainty, single send and no leaks',
        base + apply + '\n' + runtime_apply + f'\nCALLS={str(temp / "apply-calls")!r}\n' + r'''
load_cert_role_helpers() { :; }
fivegpn_nodes_snapshot() { printf '{"revision":"%s"}' "$CURRENT"; }
fivegpn_reload_operator_config() { echo forbidden-reload; exit 51; }
fivegpn_verify_live_node_change() { echo forbidden-name-readback; exit 52; }
restart_services() { echo forbidden-restart; exit 53; }
mihomo_authenticated_controller_curl() {
    local expected=(/5gpn/runtime/apply --silent --max-time 120 --connect-timeout 5 --retry 0 --max-filesize 4096 --request POST -H 'Content-Type: application/json' --data-binary @- --write-out $'\n%{http_code}')
    [[ "$#" == "${#expected[@]}" ]] || return 81
    local i body
    for ((i=0;i<${#expected[@]};i++)); do [[ "$1" == "${expected[$i]}" ]] || return 82; shift; done
    body=$(cat)
    [[ "$body" == "{\"expected_revision\":\"$CURRENT\"}" ]] || return 83
    echo called >> "$CALLS"
    case "$MODE" in
        transport) echo secret-canary >&2; return 28 ;;
        partial) printf '{"runtime":"applied"}'; return 18 ;;
        malformed) printf 'secret-canary\n200'; return ;;
        array) printf '[{}]\n200'; return ;;
        multiple) printf '{} {}\n200'; return ;;
        unknown) printf '{"save":"not_attempted","runtime":"apply_unknown","expected_revision":"%s","message":"secret-canary"}\n503' "$CURRENT"; return ;;
        rejected) printf '{"save":"not_attempted","runtime":"not_applied","expected_revision":"%s","message":"secret-canary"}\n403' "$CURRENT"; return ;;
    esac
    local rev="$CURRENT" disk="$CURRENT" status=200 save=not_attempted extra=""
    case "$MODE" in
        unbound) rev=$(printf 'b%.0s' {1..64}) ;;
        disk-mismatch) disk=$(printf 'b%.0s' {1..64}) ;;
        wrong-save) save=saved ;;
        extra) extra=',"message":"secret-canary"' ;;
        http-error) status=503 ;;
        truncated) printf '{"save":"not_attempted"\n200'; return ;;
    esac
    printf '{"save":"%s","runtime":"applied","runtime_revision":"%s","disk_revision":"%s"%s}\n%s' "$save" "$rev" "$disk" "$extra" "$status"
}
CURRENT=$(printf 'a%.0s' {1..64})
receipt=$(printf '{"save":"saved","revision":"%s","saved_revision":"%s"}' "$CURRENT" "$CURRENT")
for MODE in ok transport partial malformed array multiple unknown rejected unbound disk-mismatch wrong-save extra http-error truncated; do
    : > "$CALLS"
    rc=0
    output=$(fivegpn_apply_node_change "$receipt" update 2>&1) || rc=$?
    [[ $(wc -l < "$CALLS") == 1 ]]
    [[ "$output" != *secret-canary* && "$output" != *forbidden* ]]
    if [[ "$MODE" == ok ]]; then [[ "$rc" == 0 ]]; else [[ "$rc" != 0 ]]; fi
    case "$MODE" in unknown|malformed|unbound|transport|partial) [[ "$output" == *unknown* ]];; esac
done
MODE=ok
receipt=$(printf '{"save":"saved","revision":"%s","saved_revision":"%s"}' "${CURRENT:0:32}" "$CURRENT")
fivegpn_apply_node_change "$receipt" fallback
for state in commit_unknown not_saved; do
    : > "$CALLS"
    receipt=$(printf '{"save":"%s","revision":"%s","saved_revision":"%s"}' "$state" "$CURRENT" "$CURRENT")
    if fivegpn_apply_node_change "$receipt" import; then exit 1; fi
    [[ ! -s "$CALLS" ]]
done
: > "$CALLS"
receipt=$(printf '{"save":"saved","revision":"%s","saved_revision":"%s"}' "$CURRENT" "$CURRENT")
CURRENT=$(printf 'b%.0s' {1..64})
if fivegpn_apply_node_change "$receipt" delete; then exit 1; fi
[[ ! -s "$CALLS" ]]
if fivegpn_apply_saved_runtime abcd; then exit 1; fi
[[ ! -s "$CALLS" ]]
# Even a caller with tracing enabled must not expose remote error bodies.
MODE=extra
output=$(set -x; fivegpn_apply_saved_runtime "$CURRENT" 2>&1) || :
[[ "$output" != *secret-canary* ]]
''')
    auth_transport = '\n'.join(function(installer, name) for name in [
        'mihomo_authenticated_controller_curl', 'mihomo_controller_curl_with_inspection'])
    run('actual auth helper: bearer descriptor, curlrc disabled, fixed TLS target and no tracing leak',
        base + runtime_apply + '\n' + auth_transport + f'\nTRUST={str(core)!r}\n' + r'''
mihomo_controller_inspection() { printf '{}'; }
mihomo_controller_inspection_field() {
    case "$2" in secret) printf 'bearer-secret-canary';; external_controller_tls) printf '127.0.0.1:443';; certificate) printf '%s' "$TRUST";; esac
}
BASE_DOMAIN=fixture.invalid
is_valid_domain() { [[ "$1" == fixture.invalid ]]; }
derive_domains() { CONSOLE_DOMAIN=console.fixture.invalid; }
curl() {
    [[ "$1" == --disable && "$2" == --cacert && "$3" == "$TRUST" ]] || return 81
    [[ "$*" != *bearer-secret-canary* && "$*" != *--location* && "$*" != *--insecure* ]] || return 82
    [[ "$*" == *'console.fixture.invalid:443:127.0.0.1:443'* ]] || return 83
    [[ "${!#}" == https://console.fixture.invalid:443/5gpn/runtime/apply ]] || return 84
    [[ ! -e /proc/self/fd/7 && ! -e /proc/self/fd/8 && ! -e /proc/self/fd/9 ]] || return 85
    local value auth=""
    for value in "$@"; do
        if [[ "$value" == @/proc/self/fd/* ]]; then auth=$(cat "${value#@}"); fi
    done
    [[ "$auth" == 'Authorization: Bearer bearer-secret-canary' ]] || return 86
    [[ "$(cat)" == "{\"expected_revision\":\"$CURRENT\"}" ]] || return 87
    printf '{"save":"not_attempted","runtime":"applied","runtime_revision":"%s","disk_revision":"%s"}\n200' "$CURRENT" "$CURRENT"
}
CURRENT=$(printf 'a%.0s' {1..64})
exec 7<"$TRUST"; exec 8<"$TRUST"; exec 9<"$TRUST"
rc=0
output=$(set -x; fivegpn_apply_saved_runtime "$CURRENT" 2>&1) || rc=$?
[[ "$rc" == 0 && "$output" != *bearer-secret-canary* ]]
''')
    # Actual flock inode mutual exclusion; only metadata helpers are fixtures.
    lockdefs = '\n'.join(function(installer, n) for n in [
        'configure_node_lock_path_is_safe', 'acquire_configure_node_lock', 'release_configure_node_lock'])
    run('real shared inode flock, contention, legacy/missing/symlink rejection', base + lockdefs + f'\nMIHOMO_DIR={str(temp)!r}\n' + r'''
FIVEGPN_SERVICE_GROUP=root
INSTALL_LOCK_WAIT_TIMEOUT=0.1
shared_runtime_directory_metadata_is_safe() { :; }
account_gid() { id -g "$1"; }
file_uid() { stat -c %u "$1"; }
file_gid() { stat -c %g "$1"; }
file_mode() { stat -c %a "$1"; }
file_nlink() { stat -c %h "$1"; }
lock="$MIHOMO_DIR/config.yaml.5gpn-nodes.lock"
if acquire_configure_node_lock; then exit 1; fi
: > "$lock"; chmod 600 "$lock"
if acquire_configure_node_lock; then exit 1; fi
chmod 640 "$lock"
exec 6<>"$lock"; flock -x 6
if (exec 6>&-; acquire_configure_node_lock); then exit 1; fi
flock -u 6; exec 6>&-
acquire_configure_node_lock
if flock -n "$lock" true; then exit 1; fi
release_configure_node_lock
flock -n "$lock" true
mv "$lock" "$lock.original"; ln -s "$lock.original" "$lock"
if acquire_configure_node_lock; then exit 1; fi
''')
    preserve = function(installer, 'render_mihomo_config_locked')
    run('existing custom config preserved byte-for-byte without semantic root parsing', base + preserve + f'\nMIHOMO_DIR={str(temp)!r}\n' + r'''
CONF_DIR=$MIHOMO_DIR
CONF_OWNERSHIP_MARKER=fixture
CONF_OWNERSHIP_VALUE=fixture
FIVEGPN_SERVICE_USER=root
FIVEGPN_SERVICE_GROUP=root
MIHOMO_BIN=/unused/pinned-core
config="$MIHOMO_DIR/config.yaml"
printf 'proxies: [{name: leaf, type: ss, proxy-protocol: false, opaque: {private-key: /root/canary, password: keep}}]\nrules: ["MATCH,leaf"]\nextensions: {disabled: true}\n' > "$config"
chmod 640 "$config"
before=$(sha256sum "$config")
fixed_owned_dir_is_safe() { :; }
runtime_directory_slot_is_safe() { :; }
runtime_file_slot_is_safe() { :; }
runtime_tree_has_only_plain_entries() { :; }
runtime_control_file_metadata_is_safe() { :; }
install() { :; }
validate_mihomo_candidate() { [[ "$1" == "$config" && "$2" == /unused/pinned-core ]]; }
mihomo_controller_inspection() { printf '{}'; }
ok() { :; }
render_mihomo_config_locked
[[ "$(sha256sum "$config")" == "$before" ]]
''')
    run('seed/reset lock ordering, release on failure and commit-state propagation',
        function(installer, 'render_mihomo_config') + r'''
err() { echo "expected rejection: $*"; }
INSTALL_LOCK_HELD=0
if render_mihomo_config; then exit 1; fi
INSTALL_LOCK_HELD=1
ORDER=""
acquire_configure_node_lock() { ORDER+=acquire,; }
release_configure_node_lock() { ORDER+=release; }
render_mihomo_config_locked() { ORDER+=render,; MIHOMO_CONFIG_COMMIT_STATE=committed-undurable; return 17; }
rc=0
render_mihomo_config || rc=$?
[[ "$rc" == 17 && "$ORDER" == acquire,render,release && "$MIHOMO_CONFIG_COMMIT_STATE" == committed-undurable ]]
''')
    run('prestart rejects UID0 before candidate parsing', function(gate, 'validate_current_config') + r'''
die() { echo "expected rejection: $*"; exit 1; }
id() { case "$*" in '-u fivegpn'|'-g fivegpn') echo 65534;; *) echo forbidden; exit 31;; esac; }
if (validate_current_config); then exit 1; fi
''')
# Whole-file static gates complement, not replace, executed shell fixtures.
assert ' -t -f ' not in installer
assert '"$MIHOMO_BIN" 5gpn-nodes' not in installer
assert installer.count('validate_mihomo_candidate ') == 5
assert '! -name \'.5gpn-writer-*\'' in installer
assert 'chown root:root "$node_lock"' not in installer
assert 'fallback-get)' in boundary and 'fallback-set)' in boundary
assert '.scope == "full"' in boundary and '.scope == "full"' in gate
assert '.scope == "structural"' not in boundary + gate
assert '.compatibility_complete == true' in boundary and '.compatibility_complete == true' in gate
assert 'fivegpn_nodes_client update' not in installer
assert 'validate_current_config\n}' in gate
assert 'ExecStartPre=+/opt/5gpn/scripts/configure-runtime-gate.sh wait' in (ROOT / 'etc/systemd/5gpn-mihomo.service').read_text()
for rel in ['etc/mihomo/config.yaml.tmpl', 'etc/5gpn/dns.env.example', 'docker/bootstrap/config.env.example']:
    evidence = pathlib.Path('/root/.openclaw/workspace/tmp/5gpn-review-evidence-20261220/installer-release-bundle') / rel
    assert (ROOT / rel).read_bytes() == evidence.read_bytes(), rel
print('static root-consumer inventory + seed/DNS/disabled-extension preservation: PASS')
