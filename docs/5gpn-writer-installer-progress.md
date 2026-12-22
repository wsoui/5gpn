# Companion installer writer-boundary checkpoint

2026-12-21. Local implementation only; **not a deployable/complete upgrade**.
No installer invocation, installation, activation, service control, production
contact, core/evidence writes, commit, push, reset, or delegation occurred.

## Baseline and scope

Before editing, recursively compared this existing directory to
`/root/.openclaw/workspace/tmp/5gpn-review-evidence-20261220/installer-release-bundle`:
there were no differences. This directory has no `.git`; git-status/diff gates
are unavailable. Read the ADR and core writer/API checkpoints, actual
`5gpn/nodes/cli.go`, `main.go`, inspector, validator, and transaction source
read-only. Existing solution preflight follows the ADR's shared transaction
and independent validator; no new framework.

Changed files: `install.sh`, `scripts/configure-runtime-gate.sh`.
Added: `scripts/writer-boundary.sh`, `tests/writer-boundary-test.py`, this file.
All other release files remain byte-identical to evidence.

## Implemented boundary

- All five former root `mihomo -t -f` paths now call independent validation:
  staging fresh seed, staging retained config, preservation, explicit reset
  candidate, and configure revalidation. Shell hashes bytes and build only.
  Exact controller inspector remains the existing root structural projection;
  it is not strengthened into a full parser.
- New sourced integration adapter is installed through the existing exact
  script list and trusted helper admission. It invokes only fixed
  `/opt/5gpn/bin/5gpn-config-check` as `fivegpn`, with clean environment and
  candidate bytes on stdin. The chosen staged binary path is **never executed
  by this adapter**, nor passed as an executable argument. Digests are checked
  before/after. Missing/rejecting/incomplete/mismatched worker fails closed,
  never falls back to root parsing. This executable does not exist in current
  core: the contract below is a genuine parent-owned blocker, not a fake stub.
- Existing nonprivileged `validate-ui` prestart mode now also validates config
  through that fixed checker, requiring exact non-root fivegpn UID and sole
  primary group first. Existing root `wait` mode does not read YAML. No separate
  configguard executable exists in the inspected bundle/core; this is the
  concrete packaged prestart/configguard integration point.
- Node list/import preview/import/delete use the **actual supported**
  `5gpn-mihomo 5gpn-nodes list|import|delete` syntax, default managed path, as
  fivegpn. Update and fallback support below supersedes this initial inventory. No socket flag, generic chosen
  executable or non-managed path fallback. Overrides via `--config` rejected.
  fds 7/8/9 (root installer/cert/node lock descriptors) closed in child, avoiding
  propagation of root-owned writable lock capabilities.
- Preserve install.lock and real existing node-lock logic; node lock metadata
  aligned to broker root:fivegpn0640. Seed/reset now also acquire shared node
  lock under install lock and retain commit-state globals. Missing/legacy
  lock is explicitly blocked pending quiesced migration, never chowned or
  recreated live. Broker hidden backup/temp entries excluded from service-owned
  permission sweep. Normal preservation no longer silently chowns config.
- CLI nonzero mutation results no longer claim unchanged disk. Bounded receipt
  metadata is retained in failure output. `commit_unknown`/missing receipts,
  stale saved revision and unavailable projection trigger no retry, reload,
  restart or rollback. A confirmed save reports runtime apply pending because
  current `/configs` path PUT has no revision-bound apply/readback contract.
  This is an explicit remaining feature/integration blocker, not success.

No config template, node, rule, whitelist, credentials, opaque YAML, extension
state, SS default, DNS management/private-protection setting was rewritten.
Existing preservation fixture proves byte equality with opaque credentials and
path-like fields plus explicit SS `proxy-protocol: false`. Existing seed and
DNS example files are tested byte-identical to evidence. No new fallback
writer exists in this companion; no leaf contract was widened to DIRECT or
selectors. The seed's historical `MATCH,Proxies` is unchanged; it is not a
fallback API authorization rule.

## Required parent additions / exact contracts

1. **Whole-config independent check (missing):** trusted fixed executable
   `/opt/5gpn/bin/5gpn-config-check validate --revision <64hex> --core-sha256 <64hex>`.
   Input <=16MiB exact YAML bytes on stdin; no path, executable or environment
   authority; non-root fivegpn client forwards to independent sealed worker.
   Fixed trusted build registration must resolve the digest to the approved
   staged/published dialect, never execute a caller-chosen binary. Successful
   exit0 produces one bounded JSON object:
   `{"version":1,"accepted":true,"revision":"<input sha256>","core_sha256":"<approved build sha256>","scope":"full","compatibility_complete":true}`.
   Structural scope is rejected, including with compatibility_complete true.
   Existing worker currently always withholds approval; it cannot manufacture
   `compatibility_complete:true`. Denials/unknown builds/timeout/denied syscall
   must exit nonzero. No write, apply, subprocess, network or provider fetch.
   Worker must bound inputs/outputs/CPU/time; shell fixture is not isolation
   proof. Fresh-host prerelease check also needs a trusted staged checker and
   sealed worker/account bootstrap BEFORE publication; do not run it as root or
   grant staged path execution through a generic launcher to solve this.
2. **Managed update/fallback CLI (now inspected/integrated):** actual core
   dispatch includes update and fallback-get/fallback-set. Companion now exposes
   same-name update and fallback selection using those exact commands. Reuse broker operations/CAS/normalization, retain full
   credential-bearing node YAML, fallback JSON `group` and 32hex revisions,
   and real leaf-only/provider-catalog proof; reject DIRECT/groups. Node
   revisions stay 64hex. Do not pretend those CLI commands already exist.
3. **Revision-bound runtime apply/readback (companion transport unconfirmed):** apply only expected
   saved full revision as the ordinary unprivileged runtime; return observed
   disk and runtime revision plus explicit applied/reload_failed/stale state.
   Existing path-only controller PUT and node-name verification cannot prove
   this. Until added, installer node mutations explicitly stop at saved/live
   pending; no automatic restart or misleading success. Current companion
   implementation must not be advertised as seamless CRUD upgrade.
4. **Coordinated offline migration/executable packaging:** core broker/checker/
   sealed worker binaries, exact accounts, build identity, sockets/units,
   quiesced ownership and persistent root:fivegpn0640 shared-lock establishment,
   secure seed/reset transaction admission, failure/recovery tests. The native
   private runtime directory conflict is addressed by the subsequent source
   increment below; its actual operator-reviewed offline execution remains
   unperformed. Current six-unit bundle has no broker/socket units.
5. **Core root consumers outside write scope:** ordinary `main.go` root startup
   and `-t`, runtime full parser/reload graph still need explicit refusal or
   audited unprivileged path, as do external scripts not in this bundle. This
   companion removes its own root `-t` callers but cannot certify global root
   consumers. Inspector custom decode changes need continued audit. The shell
   shared-lock metadata checks are not secure dirfd/ACL/TOCTOU proofs; core
   migration transaction must supply the trusted fixed file/lock environment.

These blockers mean complete local upgrade preserving all customization is
**not yet executable end to end**. No feature was silently replaced with
success or whole-config reset to hide the missing contracts.

## Exact verification

Probed tools first: bash, python3, jq, runuser, flock, stat, timeout available;
`shellcheck` unavailable. Did not run the installer, even in lib-only mode
(which performs release-pin snapshot side effects); fixtures extract only
specified function definitions into child bash processes.

Passed (exit0):

```
find . -name '*.sh' -type f -print0 | xargs -0 -n1 bash -n
python3 tests/writer-boundary-test.py
```

Twelve reported gates: fixed command/non-root identity/bytes/digest binding;
missing worker; digest mismatch; incomplete verdict; concurrent candidate
change; real supported managed CLI syntax/path/executable rejection;
uncertainty/stale saved CAS/no automatic reload/restart; actual flock
contention/same-inode exclusion/missing+legacy+symlink denial; byte-for-byte
custom config preservation; seed/reset install-before-node lock ordering and
release on failure while preserving committed-undurable state; prestart UID0
rejection before parsing; static inventory and unchanged seed/DNS defaults.
Expected denials appear as normal `expected rejection:` output, not hidden
stderr or fake successful test commands. Command identity uses child-bash
slash-named function doubles for exact absolute program names; it does not
actually execute runuser/mihomo or establish OS isolation. flock tests use
actual temporary checkout-local files; no production lock accessed.

At this initial checkpoint, recursive baseline comparison confirmed only the five files listed above differed. The subsequent increment below supersedes that changed-file inventory.
No shellcheck, installed-systemd proof, live broker/checker execution, full
compatibility corpus or service deployment evidence is claimed.


## Native private runtime split and offline migration increment

Parent authorized additional local source work only. All native private state
now uses **`/run/5gpn-private` root:root0700**:

- installer/install+certificate lock files and all four configure gate records;
- gate root and mount/traversal validation;
- cert-renew, deploy hook, interception renewal lock/traversal;
- certificate-role private staging and native profile certificate staging;
- both native certificate oneshots' `RuntimeDirectory`, `ReadWritePaths`.

The certbot service marker advances v1→v2 and interception oneshot v2→v3;
all other unit directives, dependencies, timeout/restart/state policies remain
identical, verified by exact normalized fixture comparison. Existing main unit
and its privileged-wait/unprivileged-prestart ordering are unchanged.

Public broker endpoint stays **`/run/5gpn/config-writer.sock`**, public directory
root:fivegpn0750, socket root:fivegpn0660. Identical source admission guards in
all native private-state entrypoints reject a legacy root:root0700 public-name
directory, mixed old lock/gate/staging content, unsafe socket metadata and
links. They never chmod/adopt it or silently start a second lock domain. Missing
public directory is allowed for fresh private initialization; trusted broker
packaging still owns subsequent public socket creation and stronger admission.

**Container exception preserved deliberately:** `/run/5gpn` remains the existing
UID/GID10001 mode0700 isolated container tmpfs. `gen-ios-profile.sh` and
`cert-role-ctl.sh` explicitly select it only in the preexisting authenticated
container identity branch; native production selects `/run/5gpn-private`.
Compose/Docker fixtures and core container runtime contracts remain unchanged.
This is not a second native public socket policy.

### Operator-only offline source migration

Added `scripts/offline-writer-migrate.py`. It is **not** added to install_files,
not auto-invoked, not installed and was never run against production paths.
Its fixed-path CLI defaults to read-only `--plan`, requires exact `--revision`
and root operator; `--apply` additionally requires
`--confirm-offline all-writers-stopped-root-writers-excluded`.

It queries fixed systemd units read-only, requires inactive/no-job states,
rejects extant fivegpn processes and aliased/shared/supplementary identities,
walks trusted ancestors by no-follow dirfds, rejects ACLs, nonregular,
symlink/hardlinked files, unexpected owners/modes, and retained gate/staging/
socket/unknown legacy state. It takes nonblocking locks on the old private
installer/cert inodes and the existing shared node lock; verifies the exact
config digest before and after the post-lock offline observation.

For an explicitly excluded-writer maintenance window only, apply:
1. `renameat2(RENAME_NOREPLACE)` relocates the old root0700 directory intact
   to `/run/5gpn-private`, retaining existing private-lock inodes;
2. changes only pinned config metadata to root:fivegpn0640, no YAML parse or
   byte rewrite; migrates the same existing shared-lock inode to0640 or creates
   a missing lock exclusively while all writers are excluded;
3. creates a **distinct** new public root:fivegpn0750 inode, without socket,
   executable installation, unit activation or service action;
4. fsyncs files/directories and emits staged state. Partial failures are explicit,
   never rolled back or replayed automatically. Re-running after relocation
   refuses adoption and requires operator reconciliation.

Process/unit observations cannot prove future root-writer exclusion. That is
why this is operator-only offline and requires an external maintenance fence;
it is not a safe live migration mechanism. Old backup metadata is not swept
or copied; any legacy backup-owner conversion needs its own reviewed policy.
A partial migration/recovery and fresh boot without a legacy directory need
parent packaging orchestration; no automatic recovery is invented here.

### Increment evidence

Passed exit0:

```
find . -name '*.sh' -type f -print0 | xargs -0 -n1 bash -n
python3 -B tests/writer-boundary-test.py
python3 -B tests/runtime-split-test.py
```

Also Python `ast.parse` syntax checks passed for both test programs and migration
source. Split test output:

```
complete native private-path inventory, container exceptions, unit dependency/state preservation: PASS
public root:service0750 + root:service0660 socket admission / legacy and mixed-state rejection: PASS
actual dropped-UID public traversal succeeds / private0700 denied: PASS
offline plan/no writes, exact CAS, held locks, retained-state refusal, inode-preserving apply, no replay: PASS
runtime split tests: PASS (no production paths/services touched)
```

Fixtures use disposable checkout-owned directories, real flock and
renameat2/no-replace behavior, actual forked UID/GID65534 with groups cleared,
exact shipped guard relocated to fixture paths and UID resolution double.
Migration manager/process observation is an injected test double, **not** a
claim that real systemd quiescence was established. Tested plan/no-writes,
unknown gate/stage/socket refusal, digest conflict, held shared lock, concurrent
empty destination refusal, inode retention, exact config byte preservation and
blind replay refusal. The first static inventory run failed because it counted
an error-message literal as an active path; the fixture was corrected to
exclude that literal, then all gates passed. No failure was hidden as success.

Additional modified files: cert-renew.sh, cert-role-ctl.sh, gen-ios-profile.sh,
intercept-cert-renew.sh, renew-hook.sh, the two certificate service units and
the deployment/disruption smoke documentation. Added migration source and
runtime-split fixture. All other release files remain baseline-identical.

Remaining primary contracts: actual checker executable/complete sealed verdict,
confirmed companion apply transport/readback, coordinated broker
packaging and offline operator execution/recovery evidence. No new verdict or
end-to-end success is asserted. No core/evidence/production mutation,
installation, service control, delegation, commit, push or reset occurred.


## 2026-12-22 continuation (supersedes earlier CLI/receipt inventories)

- Fixed non-root managed commands now include `update --revision NODE64 --name
  NAME` with complete YAML on stdin, `fallback-get`, and `fallback-set --revision
  FALLBACK32 --group LEAF`. Management menu actions use the existing install
  lock. Core owns same-name normalization and real-leaf authorization; no new
  companion YAML parser or fallback writer was added.
- Both independent-check adapter and unprivileged prestart require scope `full`
  AND explicit boolean `compatibility_complete: true`. Structural receipts are
  rejected, even if compatibility_complete is true.
- Fallback saved receipts bind the public 32hex revision to the full saved
  digest prefix; disk confirmation uses the full node-snapshot revision.
  Saved/live-pending remains a failure return, never automatic apply/replay.
- Read-only core inspection found exported Go `ApplySavedRuntime` taking
  `ExpectedRevision`, and mutation HTTP handlers using it. This is not a verified
  shell-callable post-save endpoint. No endpoint, flags, or path-only reload was
  invented; companion runtime apply stays blocked pending the actual transport
  contract from the API lane. Earlier claims that core has no apply implementation
  should be read as historical, not the present implementation inventory.
- Exact argv/identity/environment/closed-descriptor fixtures cover managed
  list/import preview/import/update/delete/fallback aliases and dedicated fallback
  wrappers. `cmp` verifies complete secret YAML stdin including trailing newlines;
  no secret payload is printed. Full/structural/false/missing compatibility
  receipt cases, fallback receipts and stale full revisions are covered.

### Migration recovery review

Review tightened leaf-directory metadata admission, rechecked each locked private
inode and the private lock set after offline observation, and refused shared-lock
appearance/disappearance. The new missing-lock fixture exposed setgid inheritance:
exclusive creation in root:fivegpn3770 yields group fivegpn, not root. Admission
now expects that inherited group before final root:fivegpn0640 metadata.

Progress state is a last-reached hint, **not** a transaction journal or durability
proof. Keep all writers externally excluded after any partial/error result:

- `publication_started`: inspect both names and inode identity; rename may have
  occurred. Never infer that old layout remains from this state alone.
- `private_root_renamed_not_synced` / `private_root_relocated`: private directory
  may be relocated; retain original lock inodes. Parent directory fsync may have
  failed. Do not recreate private locks or start legacy writers.
- `config_metadata_started` / `shared_lock_metadata_started`: owner/mode may be
  partially changed, or an exclusive new shared lock may already exist. Check
  exact digest, owners/modes, ACLs, directory and lock identities under the fence.
- `config_and_shared_lock_secured` / `public_root_created_not_secured`: public
  directory may be absent or root0700/partially secured. Never adopt an unknown
  inode, overwrite it, or activate a socket to repair this automatically.
- `migrated_offline_not_activated`: bytes and layout migrated, not deployed or
  activated; packaging and independent checks remain separate gates.

Re-entry refuses any relocated/private-present layout. Recovery requires a new
reviewed operator plan from observed state; no automatic rollback, lock deletion,
blind rerun, or recovery command is supplied. A reboot removes /run evidence:
persistent config/lock metadata still require inspection, while fresh runtime
initialization belongs to parent packaging. Historical backup metadata remains
outside this migration's policy. Unit/process observations are test doubles here
and cannot establish future exclusion of external root writers.

Offline fixtures now inject fsync failures after rename, config metadata, shared
lock metadata and public creation; verify explicit partial states, exact config
bytes, retained private lock inode, and refusal of blind replay. Private lock
replacement is rejected. No live recovery or crash-durability proof is claimed.


## Delivered runtime transport integration (2026-12-22, latest state)

This section supersedes earlier pending/unwired transport statements above.
Read-only inspection of actual Core `5gpn/api/runtime.go`, `writer.go`,
`runtime_http_test.go`, API registration, and `hub/route/server.go` established:

- Fixed `POST /5gpn/runtime/apply` is mounted in the existing authenticated
  controller group, with no second listener/token. Request is exactly
  `{"expected_revision":"FULL64"}`; it never saves, accepts paths, or accepts YAML.
- HTTP 200 success contains exactly `save: "not_attempted"`, `runtime: "applied"`,
  and full `runtime_revision` and `disk_revision` equal to the requested digest.
  Core fences fixed disk bytes around managed hot-apply; receipt attests that
  operation, not permanent disk/runtime equality or a separate live-generation
  read API.
- HTTP 403/503 pre-apply rejection reports `not_applied`; post-entry uncertainty
  reports `apply_unknown`. Failures include expected_revision and no disk/runtime
  equality. Companion treats any transport error, malformed/unbound receipt,
  unexpected status or unknown outcome conservatively and never replays it.

Companion now calls this endpoint only after a saved node/fallback receipt and
full current broker revision agree. The existing TLS/controller inspection and
bearer-descriptor helper is reused. A tracing-disabled subshell contains secret
handling and captured remote output; only fixed local diagnostics are emitted.
Curl default config is disabled before all options, connect/overall time limits
and max-filesize are set, retries are explicitly zero, redirects are not enabled,
and inherited lock descriptors 7/8/9 are closed. There is no path/content fallback,
name-only live equality check, mutation retry, restart, or rollback.

Offline doubles exercise actual adapter success and fallback projection,
malformed/array/multiple/truncated/extra receipts, runtime/disk mismatch, wrong save,
HTTP error, transport/partial response, bound not_applied and apply_unknown, exact
one-send counting, no-send for uncertain saves/stale disk, and no secret diagnostic
output even with caller tracing. An additional actual auth-helper/curl double
verifies descriptor-backed bearer (not argv), disabled curlrc, fixed TLS route,
closed lock descriptors and stdin revision-only request. No real network request,
installer execution, deployment, or service control was performed. Live acceptance
still requires a separately authorized disposable integration run and available
complete independent validator; offline doubles do not prove deployment readiness.
