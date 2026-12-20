# Notification compatibility

## Official Hermes Mobile connector

The catalog descriptor at
[`NousResearch/hermes-agent@4d7a63f2cf6ccba9cb480e1274bfb8dc1fad29f8`](https://github.com/NousResearch/hermes-agent/blob/4d7a63f2cf6ccba9cb480e1274bfb8dc1fad29f8/plugin-catalog/hermes-mobile-app-connector.yaml)
selects official plugin `hermes-mobile-app-connector` **2.0.4**, commit
[`104633dfa7e0f3a8e9fe20462ddc7dd3f16c0060`](https://github.com/NousResearch/hermes-official-plugins/tree/104633dfa7e0f3a8e9fe20462ddc7dd3f16c0060/hermes-mobile-app-connector),
requiring Hermes **>=0.23.6** and `cryptography>=50,<51`. This descriptor is
absent from the exact 0.23.6 release tree; that core's default installer reads
the live catalog subject to policy, compatibility and prior disable/removal.
A newer core does not prove the connector is installed, enabled or dependency-ready.

Its immutable `openapi.yaml` and `dashboard/plugin_api.py` define:

| Operation | Route / behavior |
| --- | --- |
| Inspect push pairing | `GET /api/plugins/hermes-mobile-app-connector/pair[?profile=...]`; no install or preview key returned |
| Pair through an authorized app | `POST` to that route with JSON `{relay_url, install_key?}`; returns `install_key`, `install_id`, `preview_key`, `relay_url`, `source`, `notifications_ready` |
| Unpair | `DELETE` on that route removes plugin-managed pairing, preserves the preview key and operator settings |
| Device access | `/setup`, `/devices/{device_id}`, `/requests/{request_id}`; pending/results routes additionally require `X-Hermes-Mobile-Device-Token` |
| Scheduled/webhook notification | Registered platform `push`; `deliver: push`, standalone sender, one push per delivery |

Existing pairing lives under the profile's
`plugin-data/hermes-mobile-push/pairing.json` (0600). Preserve it, preview keys,
device-access state and legacy plugin handover. An already-paired different
install key is refused with 409 rather than silently rotated. JSON media type
is required (415 otherwise); invalid input gives a field-only 400, not a body echo.

The connector sends `POST {relay_url}/notify` with JSON and the install key as
`Authorization: Bearer ...`. Private previews are protected by the established
library; a failure sends only a generic alert. The sender treats HTTP **200** as
transport acceptance, and a JSON `status: failed` as delivery failure. It records
`sent`, `failed`, `pruned`, `filtered` and statuses such as muted/skipped when
provided. None of those results alone proves phone receipt. `/activity` is a
separate Live Activity channel; device wake uses another route. This is the
connector's protocol, independent of Agent Connect's Paseo protocol below.

### Authenticated Dashboard on port 9119

At exact core `a6d60eda2aa6d0bf59189a79647ca8e35600a141`,
`hermes_cli/web_server.py` defaults the Dashboard to 9119.
`web_server_dashboard._mount_one_plugin_api` mounts a declared FastAPI router
under `/api/plugins/<plugin-name>`, or forwards it to the isolated plugin host.
User plugins need enabled consent and no explicit disable; path containment,
request-time consent and profile/secret scope remain enforced. Missing routes
may hot-mount on the first authenticated request. No separate public plugin
listener or auth exemption is required.

The request reaches the Dashboard's existing Host/auth gate before plugin code.
Gated auth accepts a verified provider bearer or a valid session cookie; API
failures are JSON 401, and cookie writes retain origin protections. Loopback mode accepts the Dashboard session token via `X-Hermes-Session-Token`
(or the legacy Bearer form). Native tickets have their own purpose and profile
checks. The connector namespace is absent from the public API allow-list. An outer
proxy's Basic auth alone does not establish that the inner listener accepts the
app's credential. Parent acceptance must verify the actual deployed auth mode,
external URL, proxy routing and app transport. In particular, an Ingress sending
all `/api` traffic to gateway 8642 does not prove the Dashboard's plugin API is
reachable at the app's URL; preserve existing authentication when correcting a
route. A separate Webapp listener may have a different API surface.

### Screenshot evidence and server acceptance

All **48** files under the pinned connector were fetched and verified against
Git blob IDs. They contain none of the reported strings `PLUGIN Hermes update
required`, `Notifications need Hermes0.23.6 or later`, `Hermes update required`
or `Notifications need`. The connector is a backend package without that app
settings renderer. Its >=0.23.6 manifest is consistent with the reported screen,
but the exact app build, UI source, probe URL and version-gate implementation
are still missing. Do not substitute Smart's native FCM gate as the cause.

Before a deployment, parent acceptance should:

1. Record the actual official app build and immutable source of the settings
   probe, plus installed core stamp, connector source/version, admitted dependency
   environment, enabled state and loaded `push` platform/hooks. Follow native
   plugin admission; do not force installation or bypass its ledger.
2. On an isolated candidate, preserve profile/config/history, device identity,
   pairing and preview files. Verify an unauthenticated plugin request is refused,
   then the existing authenticated `GET /pair` returns the documented status for
   the intended profile. Verify disabled-plugin refusal and profile isolation.
3. Using retained authorized fixture credentials and a local relay stub, generate
   a synthetic completion/attention event without model inference. Exercise one
   routine delivery and one webhook delivery with `deliver: push`; check a
   single `/notify` per delivery, bearer handling, protected/generic preview,
   muted/filtered/failed responses, errors/timeouts, silence suppression and
   existing legacy-plugin handover. Do not expose secrets in evidence.
4. Record server transport acceptance separately. Then, in an explicitly
   authorized device test, check OS permission, a backgrounded app, actual push
   receipt and tap routing, preserving the existing pairing. Device receipt has
   not been tested here.

Seven bounded synthetic integration groups passed against the pinned connector
2.0.4 and Hermes 0.23.6 sources above, using owned loopback fixtures and existing
read-only dependencies:

1. Immutable source identities and available dependency versions.
2. Platform registration arguments and hook compatibility with real core types.
3. Real native loopback HTTP auth, request-time consent and the exact read-only
   connector router, including setup protocol 2, unpaired status and profile refusals.
4. A single long synthetic routine delivery through the real delivery router/adapter.
5. A single long synthetic webhook delivery through the same real delivery path.
6. Relay acceptance, muted/filtered/skipped outcomes, failed delivery and HTTP 410.
7. Real completion callbacks and silence suppression, without model execution.

Registration callbacks and Dashboard discovery/enable sets were in-memory fixture
inputs; native auth/consent middleware, connector handlers and delivery code were
real. Routine/webhook cases entered the delivery router directly, and completion
cases invoked recorded real callbacks. A wrong-session-marker negative control
was rejected by native auth. Existing Omnigent Python dependencies and the core's
PM YAML package were reused read-only; no dependency environment was installed.

These results do not establish native PluginManager admission/installation, an
isolated plugin-host subprocess, deployed provider/cookie auth or proxy routing,
actual scheduler/webhook ingress, encrypted previews or phone receipt. Preview-key
creation was refused, exercising the content-free fallback. No pairing, new grants,
real credentials, external notifications or model calls were used. The complete
official-image dependency environment was not certified. The execution harness
and receipts remain separate from the plugin's product source.

## Separate Smart capability audit

Agent Connect 0.1.5-rc.4 uses Paseo 0.11.2 (runtime manifest 0.11.2-r4).
Its Smart patch adds brand identity to `server_info`; it preserves the feature
flags. Updating Hermes core to 0.23.6 leaves that daemon implementation unchanged.
Native Woowtech Smart push therefore needs additional integration.

The [audited Smart source](https://github.com/WOOWTECH/woowtech-smart/tree/27e10ba27a8c5368fc2788e85e7f83c7be1004c2)
checks capabilities, independently of Hermes and Paseo version labels:

| Capability | Smart behavior | Agent Connect's pinned daemon |
| --- | --- | --- |
| `features.woowtechPush === true` | Allows native push registration | Absent |
| `features.pushTokenRevocation === true` | Allows token revocation | Present |
| `features.pushNotificationPreferences === true` | Sends this device's notification settings with its token | Absent |

The registration gate lives in
[`woowtech-subscriptions.ts`](https://github.com/WOOWTECH/woowtech-smart/blob/27e10ba27a8c5368fc2788e85e7f83c7be1004c2/packages/app/src/push-notifications/internal/woowtech-subscriptions.ts#L167).
Without `woowtechPush`, it returns before asking for OS permission or an FCM token.
With that flag but without `pushNotificationPreferences`, it registers a token
without custom preferences. The latter is an optional enhancement, added in
Paseo 0.18; it is distinct from the Smart-specific sender.

The wire registration is `{type: "register_push_token", token, preferences?}`.
The token format is `wsp1:<en|zh-TW>:<FCM token>`. Revocation uses
`push.unregister.request` / `push.unregister.response` with a request ID.
The Smart daemon sends `POST https://push.woowtech.io/api/smart/v1/notify`
with exactly `{token, locale, reason, target}`. Reasons are `finished`,
`permission`, or `attention`; targets contain accepted opaque routing IDs.
User titles, replies and working directories do not belong in this relay body.
See the [token/relay contract](https://github.com/WOOWTECH/woowtech-smart/blob/27e10ba27a8c5368fc2788e85e7f83c7be1004c2/packages/protocol/src/woowtech-push.ts)
and [relay sender](https://github.com/WOOWTECH/woowtech-smart/blob/27e10ba27a8c5368fc2788e85e7f83c7be1004c2/packages/server/src/server/push/woowtech-relay.ts).

Changing a version label or adding a feature flag cannot supply the sender.
An unmodified newer upstream Paseo daemon also lacks the fork-owned
`woowtechPush` implementation. Qualify the complete integration before advertising it.
The Smart brand patch, ACP chat and a WOOWTECHBOT hook do not establish native push delivery.

## Acceptance

Use an isolated candidate and owned fixture data before changing a service.
Keep existing server identity, credentials, history and rollback data.

1. Record exact core/plugin/runtime/app source and build identities. Capture the
   candidate's actual `server_info`, including its real version and feature flags.
2. Verify registration and acknowledged revocation against the daemon. Exercise
   preference filtering only if advertised; test expiry, token refresh and reconnect.
3. Generate synthetic finished/permission/error events without model inference.
   Point the candidate sender at an owned HTTP fixture. Check request shape,
   routing, no user text, duplicate suppression, 201 acceptance, 410 token removal,
   bounded timeout/retry and non-success handling.
4. On an authorized phone, record app build, OS permission and FCM registration,
   then verify a real notification while the app is backgrounded. Confirm tap
   routing and token revocation. Record actual receipt separately from relay HTTP
   acceptance. A browser with an open tab is a separate notification surface.

This document and the frozen-server regression establish the current limitation.
They do not add notification delivery or claim a phone has received a push.
A screen that says “Hermes update required” needs its own source/build evidence
before its version gate can be identified with these capabilities.
