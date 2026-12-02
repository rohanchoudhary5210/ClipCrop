# ClipCrop local dashboard

The ClipCrop dashboard shows brands and accounts, sourced research and ideas, drafts, reviews, local calendar slots, agency tasks, scoped memories, manual publication reports, and performance snapshots. The browser and `creatoros` CLI use the same workspace.

## Set up on Windows

From the workspace root, run the setup wizard. It prepares the environment, guides owner enrollment, and starts the dashboard. Import of the generated local CA requires your typed confirmation. After unlocking, the overview guides you through creating the first brand and destination account.

```powershell
.\scripts\setup-owner.ps1
```

Use `-Check` for a read-only readiness check. Use `-OwnerKey` to select an existing encrypted key at another path. Stop any running ClipCrop server before launching another on the same port.

### Manual setup

To set up the steps individually, install the optional dashboard dependencies and build the local frontend. The build uses Node.js 20.19+ in the 20 series, or 22.12+.

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[api,dev]'
npm.cmd --prefix dashboard/web ci
npm.cmd --prefix dashboard/web run build
```

From the workspace root, use the Windows shortcut in an interactive terminal if this workspace has no enrolled owner. Type `EO` or `ENROLL OWNER` at the confirmation prompt. The shortcut uses `%USERPROFILE%\creatoros-owner.pem`.

```powershell
.\eo.cmd
```

For a different key location, use the full enrollment command with a path outside the workspace. If you already enrolled, use the existing private key.

```powershell
.\.venv\Scripts\python.exe -m creatoros approval enroll-owner --key "$env:USERPROFILE\creatoros-owner.pem"
```

Generate the local HTTPS certificate if you still need one.

```powershell
.\.venv\Scripts\python.exe -m creatoros.dashboard init-tls
```

The TLS command prints the path and SHA-256 fingerprint of the new local CA certificate in `logs/.dashboard-tls/ca.pem`. Compare the printed fingerprint with the certificate you intend to trust. Add that public certificate to **Current User → Trusted Root Certification Authorities** if you choose to trust it for your Windows browser. On Windows, you can inspect the DER fingerprint with this PowerShell snippet and import with the second command after verification.

```powershell
$studioCA = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
    (Resolve-Path 'logs/.dashboard-tls/ca.pem').Path
)
[BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($studioCA.RawData)).Replace('-', '').ToLower()
certutil.exe -user -addstore Root 'logs/.dashboard-tls/ca.pem'
```

You control your trust store. The generated TLS certificate is valid for one year and covers only `127.0.0.1`. The private CA key is discarded after issuance. Keep `server.pem` local. Existing dashboard certificates and owner keys can be reused. Alternatively, pass `--cert` and `--tls-key` to use your own trusted certificate covering `127.0.0.1`. If your browser shows a certificate error, check the certificate trust and address before unlocking.

```powershell
.\.venv\Scripts\python.exe -m creatoros.dashboard serve --owner-key "$env:USERPROFILE\creatoros-owner.pem"
```

Open [the local dashboard](https://127.0.0.1:8420). The launcher reads `dashboard.api_port` in `config.json` and binds to `127.0.0.1`. Use `--port` on `serve` to override the port, and open the matching HTTPS address. Use `Ctrl+C` to stop it. Use `--workspace <path>` before `serve` or `init-tls` to select a copied workspace. The optional `--web-dist <path>` flag supplies a built frontend from another location.

## Use the dashboard

1. Unlock with the encrypted owner key's passphrase. Set up a brand, destination account and optional project. The selectors change the browser view without changing the CLI's active scope.
2. Use **Content** to see the Kanban board or switch to the list. Open a card to edit the draft or apply a permitted lifecycle transition. Add workspace-relative paths under `assets/` to attach files.
3. In **Review queue**, compare up to 25 earlier saved versions with the current draft. The comparison shows changed copy and asset paths. Preview attached PNG, JPEG, GIF, WebP, or UTF-8 text files. Review other file types directly in the workspace. Enter the displayed confirmation phrase to sign or withdraw approval.
4. Use **Content calendar** in week or month view. Select a date to see its slots, add a tentative slot, or confirm and cancel an existing slot. Times follow the device's time zone. Confirming a slot requires current owner approval. A later deliverable edit may send the slot back to **needs review**.
5. In **Research & ideas**, capture sources and claims, review a finding, and link reviewed evidence when selecting an idea. Save the draft from the chat workflow or **Content**.
6. After posting outside ClipCrop, add a manual report in **Performance**. Enter sourced counts or import one CSV snapshot per report and measurement window.

The browser also queues agency tasks and captures confirmed memory. Memory corrections and account constraints remain available through the chat and CLI workflows. External publishing stays disabled.

In **Brands & accounts**, open **Archive account** under the handle and select **Confirm archive**. The account disappears from destination selectors. Existing drafts, approvals, and performance history remain available in the relevant brand and project with **All accounts** selected. Confirmed calendar slots for the archived destination show **Needs review**. To see archived accounts in the CLI, use `python -m creatoros account list --brand <brand-id> --status archived`.

### Performance CSV format

Choose a publication report, a source URL or existing workspace file, and the three timestamps in the import form. Paste the CSV contents or load a local file with this format.

```csv
metric,count
impressions,120
likes,0
```

Supported metrics are impressions, likes, comments, shares, saves, and clicks. Each metric can appear once and needs a nonnegative integer count. An omitted metric remains unknown. Importing the same source, report, timestamps, and counts again returns the existing snapshot. Invalid rows write nothing.

## Portability and tests

After installation and build, the dashboard runs offline. Workspace ZIPs contain the dashboard source and lockfile. Rebuild the frontend and configure TLS at the destination. Keep the encrypted owner key separately and verify the restored workspace's enrolled public key. Local browser sessions and TLS credentials are excluded from ZIP backups.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_dashboard.py
```

The API is served only over the configured loopback HTTPS origin. Browser writes require owner authentication, exact origin and CSRF proof. The standard launcher enables owner access only. For a custom local integration, `create_app()` optionally accepts one separately scoped read-only `AgentAccess` token. See the [authorization model](../docs/AUTHORIZATION.md).

## Reel studio

The **Reel studio** page turns a short video script and your own clips into an edited 1080×1920 reel. You choose a reel type (style) and the brain that plans the edit: Claude, Local (Ollama) or Antigravity. The reel lands in Review for your approval. Setup, brains and settings are in [Reel Studio](../docs/REELS.md).
