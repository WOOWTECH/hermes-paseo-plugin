# Smart notification compatibility

Agent Connect 0.1.5-rc.3 uses Paseo 0.11.2 (runtime manifest 0.11.2-r3).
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
