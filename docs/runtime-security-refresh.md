# 0.1.5-rc.7: locked runtime refresh (ws)

Candidate, not released. Paseo CLI/server stay at 0.11.2. The runtime becomes
`0.11.2-r6-5f7513d7a894`, prepared alongside existing releases. Only one
dependency package changes from rc.6 (r5):

| Package | Previous | 0.1.5-rc.7 |
| --- | --- | --- |
| ws | 8.23.0 | 8.23.4 |

Why: on 2026-12-31 `npm audit` lists four high-severity ws DoS advisories for
8.23.0 (GHSA-rx28-c24h-x234 and GHSA-w7p6-25gg-jppr fixed in 8.23.2,
GHSA-8862-65x6-997w and GHSA-25qv-j4h4-x525 fixed in 8.23.4), so the locked
zero-findings audit of r5 fails and the consumer update recipes stop before
stopping the old daemon. The runtime allowlist stays empty.

Only the `ws` override and the root version (`0.11.2-r5` to `0.11.2-r6`)
change; in the lock only the root version and the `node_modules/ws` entry
(version, resolved, integrity) change. A lock-only `npm install` reproduces the
same bytes. `npm ci --omit=dev` installs it without force or an audit bypass.

| File | SHA-256 |
| --- | --- |
| runtime/package.json | `9d619f25c54e32f3af39f8c25e5ec2313de4010376fcd61557fc0bd1803b773c` |
| runtime/package-lock.json | `5f7513d7a894d2acdebbd6086df3ec9087f6ca69588c908af3914002a710ecad` |

`host/` is unchanged from rc.5/rc.6. r5 (`fbfb05455059...`) joins
`PRIOR_RELEASES`: an rc.6 daemon is stopped by its own r5 modules, and r5, r4,
r3 and r2 are kept for rollback (budget disk for r6 plus the retained
releases). New regression tests in `tests/security-refresh.test.mjs` (r5
control through r6 preparation, forged r5 receipt refused).

## 0.1.5-rc.6: locked runtime refresh (hono, previous)

Candidate, not released. Paseo CLI/server stay at 0.11.2. The runtime becomes
`0.11.2-r5-fbfb05455059`, prepared alongside existing releases. Only two
dependency packages change from rc.4/rc.5 (r4):

| Package | Previous | 0.1.5-rc.6 |
| --- | --- | --- |
| hono | 4.13.16 | 4.13.28 |
| @hono/node-server | 2.1.6 | 2.1.13 |

Why these versions: hono 4.13.26 fixes GHSA-fchq-xxfc-3c5m (the advisory the
rc.5 audit allowlist tolerated until 2027-01-31). hono 4.13.27/4.13.28 and
@hono/node-server 2.1.13 also fix advisories already published in the upstream
repositories (for example GHSA-mw99-gmf7-9h45, GHSA-4g8q-x826-x59j,
GHSA-9p9w-j23h-x3px, GHSA-2qhq-466j-6xf6) that `npm audit` had not listed on
2026-12-27; once listed they would fail the locked audit of r4. The runtime
allowlist in `tests/audit-allowlist.mjs` is now empty.

The lock was regenerated with a lock-only `npm install` after changing only the
two overrides and the root version (`0.11.2-r4` to `0.11.2-r5`); no other
package entry changed. `npm ci --omit=dev` installs it without force or an
audit bypass.

| File | SHA-256 |
| --- | --- |
| runtime/package.json | `6520125eede835611b0bef1fac5a1c01e5c39b0ad0d6c595ba7365c8c01dfd45` |
| runtime/package-lock.json | `fbfb054550590e629cb13dbf80aa98002d6bb674bf612687b0da9e2df5a4d8d7` |

`host/` is unchanged from rc.5 (`host/dashboard_control.py` stays
`10a3e345...`). Consumers must still review this new runtime pair together with
the canonical host adapter bytes; an approved r4 pair presented as rc.6 must be
rejected. r4 (`6ed7631fdc1b...`) joins `PRIOR_RELEASES`: an rc.4/rc.5 daemon is
stopped by its own r4 modules, and r4, r3 and r2 are kept for rollback (budget
disk for r5 plus the retained releases). New regression tests:
`tests/security-refresh.test.mjs` (r4 control through r5 preparation, forged r4
receipt refused) and a hono/node-server loopback in `tests/locked-runtime-smoke.mjs`.

## 0.1.5-rc.4: locked runtime refresh (previous)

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
