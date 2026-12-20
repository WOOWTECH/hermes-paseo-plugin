# 0.1.5-rc.4: locked runtime refresh

This reviewed version retains Paseo CLI/server 0.11.2 and the Hermes ACP provider.
It prepares runtime `0.11.2-r4-6ed7631fdc1b` alongside existing releases. Only
three dependency packages change from rc.3:

| Package | Previous | 0.1.5-rc.4 |
| --- | --- | --- |
| cross-spawn | 7.0.6 | 7.1.1 |
| semver | 7.8.5 | 7.8.6 |
| ws | 8.22.0 | 8.23.0 |

All existing overrides remain. The lock also changes its root manifest version
from `0.11.2-r3` to `0.11.2-r4`; no other dependency metadata changes. The three
versions were resolved with a normal lock-only npm install, then installed with
`npm ci --omit=dev`, without force or an audit bypass.

Exact reviewed runtime files:

| File | SHA-256 |
| --- | --- |
| runtime/package.json | `5f91a066446222888afb2754c61a32f62bc2bd3befc4943a97eebdd06e5c6b54` |
| runtime/package-lock.json | `6ed7631fdc1bcceb45c5e58602d223c2c29f981b1a07decbd5f469f614bbd380` |

These hashes identify the reviewed runtime pair. This version does not authorize
a platform allow-list or admission-ledger change. Each consumer must review the pair together with the
canonical host adapter bytes and record their source commit. An old approved
pair must continue to be rejected when presented as this version.

## Preparation and rollback

Use the existing prepare-before-stop contract: under the service's UID/profile,
run `node bin/control.mjs prepare` with `{}` on stdin. Continue only on exit 0
and `installed === true`. Preparation leaves the running daemon, selected target,
server identity, keys, history and configuration in place.

An rc.2/rc.3 daemon uses exactly its retained
`0.11.2-r3-523d451cc096` modules for status/control/stop even after r4 preparation.
Its full prior lock SHA is pinned in `PRIOR_RELEASES`. Unknown revisions or a
forged/missing receipt are refused. Both r3 and r2 stay available for rollback;
the pre-existing r1 cleanup policy is unchanged. Budget space for r4, its install
cache and retained r3/r2 before preparation; insufficient capacity fails without
stopping the old service or deleting rollback data.

Stop the old daemon only after successful preparation, install the reviewed
plugin, start it and verify health and identity separately. To roll back, first
stop r4 using rc.4, restore rc.3 and start its retained r3. Do not run rc.3's
control modules against an r4 daemon. A prerelease flag does not prevent an
updater from selecting it; publication must wait for consumer approval.

## Verification

The new fixture regression reproduces loss of control of the rc.3 daemon with
only the refreshed lock changed, then verifies preparation, control/stop,
identity preservation, receipt rejection and rollback retention after the fix.
The real locked-runtime smoke runs on Node 22.19.0 and 26 in CI. It verifies
CLI version, real control-module imports, literal cross-spawn arguments, semver,
a loopback WebSocket round trip and the exact frozen server brand patch. It
starts no daemon and contacts no relay or model. Existing Python, browser and
locked-audit checks remain required.

This version also contains the reviewed Hermes 0.23.6 launcher fix. It adds no
Smart push implementation. The official Hermes Mobile connector is a separate
plugin; see [notification compatibility](notification-compatibility.md).
