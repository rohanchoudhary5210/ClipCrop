# ClipCrop owner authorization

## Local trust model

ClipCrop treats drafts, review requests, and approved deliverables as separate states. An agent can prepare content, send it to `review`, and edit it or request further revisions. The owner grants approval by unlocking the enrolled owner credential and explicitly confirming the content on screen. Scheduling checks a current grant. Publishing is disabled.

The owner enrolls an Ed25519 key in an interactive terminal. The workspace stores only the public trust anchor in `data/approval-owner.pem`. The CLI creates or unlocks a passphrase-encrypted private key at an owner-chosen path outside the workspace. Keep the key and passphrase under owner control. Record the enrollment fingerprint independently and compare it when trusting a restored or copied workspace. Owner enrollment starts from a trusted workspace and permits one key. The CLI has no key replacement or rotation command.

```text
creatoros approval enroll-owner --key <private-key-path-outside-workspace>
creatoros content approve <id> --by <display-label> --key <private-key-path-outside-workspace>
creatoros content revoke <id> --by <display-label> --key <private-key-path-outside-workspace>
```

The terminal displays the deliverables and SHA-256 fingerprint for approval. The owner must unlock the key and type the exact confirmation. The engine rechecks the enrolled key, storage revision, record, and fingerprint under the workspace lock before signing. The `--by` value is an audit label. Authorization comes from the matching signing credential and confirmation path. Supplying command flags, asserting an actor name, setting an approval field, or copying somebody else's grant cannot establish owner authority.

## What the owner approves

Each signature binds a unique grant ID, content item ID, deliverable revision, SHA-256 fingerprint, timestamp, display label, and review notes. The fingerprint covers title, hook, body, caption, call to action, the destination scope and format, and the ordered asset paths and file bytes. The general storage `revision` remains the optimistic concurrency token. The separate `content_revision` changes when deliverables change. Schedule metadata, internal tags, and permitted status progression preserve the same signed deliverable revision and fingerprint.

Verification requires the enrolled public key, valid signature, matching current deliverable revision and fingerprint, and a corresponding grant event with no revocation. `data/approval_events/` stores grants and revocations, and the normal storage API cannot edit those records. Managed edits atomically clear approval and scheduling, return approved content to review, and preserve a revocation event and prior revision. With an out-of-band asset or content edit, validation and transitions fail closed when they observe the mismatch. The next managed content update clears the stale grant. An owner can explicitly revoke, and leaving an approved stage for rework or archival also invalidates the grant.

Migration returns unsigned legacy approvals for unpublished content to review and retains the old metadata for historical reference. Unsigned published or analyzed records require separate historical review. A workspace ZIP preserves the public anchor, events, and assets. A data ZIP requires the matching asset bytes at the destination before asset-backed approvals can verify.

## Dashboard authorization contract

1. Bind the local dashboard to loopback and serve the owner UI and its API from one configured origin. Validate the request host and browser origin against exact allowlists. Reject unexpected hostnames, cross-origin requests, and missing or null `Origin` on browser mutations. Keep cross-origin access disabled for owner routes.
2. Create an authenticated local owner session after owner authentication and successful proof of control of the enrolled credential. Maintain the role, workspace association, expiration and revocation on the server. Use an opaque random session ID in a host-only, `HttpOnly`, `SameSite=Strict`, `Secure` cookie over the trusted local HTTPS origin. Rotate the ID on authentication, expire idle sessions, and clear key material and outstanding challenges on logout or lock. Agent clients use separate, explicitly scoped credentials without access to owner sessions, the passphrase, or signing operations. [OWASP session management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
3. Protect every browser mutation, including authentication and session changes, with server-side authorization where applicable and a session-bound CSRF token sent in a request header. Reject a missing or invalid token, unexpected content type, or origin mismatch. GET routes are read-only. Loopback network reachability does not confer authorization. [OWASP CSRF prevention guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
4. Separate owner grant and revocation routes from agent-facing operations. The server authorizes the role and workspace on every request. The review UI shows a server-calculated preview, deliverable revision and hash and requires explicit confirmation for each item. Issue a short-lived, single-use challenge bound to the authenticated owner session, action, item, storage revision and hash. Recheck the challenge and current deliverables under the workspace lock, then write the grant or revocation atomically with the content change. Treat a stale challenge as a conflict requiring a fresh review.
5. Before exposing approval routes, test missing and expired authentication, wrong roles or workspace, missing CSRF tokens, cross-origin requests, challenge replay, changed item or assets, and separate agent credentials. Keep publishing disabled until a suitable owner authorization boundary exists for it and has been verified.

### Implemented controls

- The launcher listens on `127.0.0.1` and disables forwarded-header processing. The app checks the peer, HTTPS scheme and exact host on every request. Browser writes also require the matching origin and JSON content type. The owner sets up local TLS trust before using the dashboard.
- Unlock requires a five-minute signed bootstrap cookie and matching CSRF header. Failed key unlocks impose a two-second retry delay. Successful unlock replaces the previous owner session and rotates the cookie and CSRF token. Authenticated activity can extend the 15-minute idle timeout up to an eight-hour absolute limit. Locking or stopping the server clears the in-memory sessions and their review challenges.
- `POST /api/owner/approval/prepare` returns the exact server review snapshot and a two-minute challenge. `POST /api/owner/approval/commit` consumes it before matching the typed phrase and rechecking the content, revision and asset hash. The shared lifecycle writes the grant or revocation with the content in one transaction. If an asset is unavailable, the terminal owner can withdraw the grant using the CLI.
- The standard launcher exposes no agent token. A local app embedding the API can supply one separate scoped read-only token. That credential cannot read personal memory, obtain an owner session, or call owner write routes. Browser selection affects the view only. It leaves the CLI's active scope as saved in `config.json`.
- Draft history and asset previews require an owner session and the selected content scope. Asset preview resolves an attachment by index and serves only supported raster images and UTF-8 text under the workspace's `assets/` directory. The approval dialog checks the selected asset bytes against the hash captured when review opened. The approval commit rechecks the full deliverable fingerprint.

See [dashboard setup](../dashboard/README.md) and [authorization tests](../tests/test_dashboard.py).

## Limits

Unrestricted local filesystem and terminal access prevents a fully tamper-proof boundary. A party controlling the host can replace the trust anchor or executable, alter history, replay a complete old snapshot, read an unlocked credential, or observe or control an owner terminal. Browser cookies are scoped to the host and can travel to another trusted HTTPS service on the same host. Use the dashboard on a trusted machine with the owner credential, terminal and unlocked browser session under human control. A signature proves control of the enrolled key. Local approval events provide workflow history under that trust model.
