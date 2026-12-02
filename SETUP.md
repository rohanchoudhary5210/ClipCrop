# ClipCrop setup on Windows

Install **Python 3.11 or newer** and **Node.js 22.12 or newer**. The first setup needs internet access or a local dependency cache. Once installed and built, ClipCrop can run offline.

## Fresh install

1. Extract the ClipCrop source ZIP into a writable folder, for example `C:\Apps\ClipCrop`.
2. Open PowerShell in the extracted folder and run:

   ```powershell
   .\scripts\setup-owner.ps1
   ```

3. At the enrollment prompt, type `EO`. Choose a private passphrase of at least 12 characters and enter it twice. The terminal hides the passphrase as you type. The default encrypted key is `$env:USERPROFILE\creatoros-owner.pem`.
4. Verify the local certificate fingerprint printed by the wizard. If you choose to trust that certificate in Windows, type `TRUST`. Open the HTTPS address printed by the wizard, usually [https://127.0.0.1:8420](https://127.0.0.1:8420), and unlock with your passphrase.

Keep the PowerShell window open while using ClipCrop. Press `Ctrl+C` there to stop the local server.

## Move your existing workspace to another PC

1. Stop ClipCrop and close any assistants or editors writing to the workspace. If an operation was interrupted, check the original workspace with `.\.venv\Scripts\python.exe -m creatoros transaction list`. Follow the [recovery guide](docs/TRANSACTIONS.md) if a transaction is prepared or corrupt.
2. ZIP the project folder with `config.json`, `data/`, `assets/`, and any other workspace-relative files referenced by your records. You can leave out `.venv`, `node_modules`, `dashboard/web/dist`, `logs/`, and old backups once the workspace is idle and its transaction journal is clear.
3. Securely copy your existing encrypted owner key **separately**. Keep it outside the extracted workspace. The key and your existing passphrase are needed to unlock your restored workspace.
4. Extract the ZIP on the new Windows PC. Open PowerShell in the extracted folder and run the wizard with the key's new path:

   ```powershell
   .\scripts\setup-owner.ps1 -OwnerKey "D:\Private\creatoros-owner.pem"
   ```

5. Review the new machine's local HTTPS certificate when prompted. Unlock with the same passphrase and check that your brands, drafts, and attachments are present.

To check the moved workspace from a second PowerShell window in the same folder, run:

```powershell
.\.venv\Scripts\python.exe -m creatoros validate
```

See [backup and restore](README.md#back-up-and-move-a-workspace) for ClipCrop's verified private workspace ZIP workflow. For GitHub or public sharing, use the [public source export](docs/PUBLISHING.md).

## Quick checks

- Run `.\scripts\setup-owner.ps1 -Check` to check the local environment, owner key, browser build, and certificate files.
- For a browser certificate warning, verify that you opened the printed HTTPS address and completed the local certificate trust step.
- For owner unlock errors after a move, check that `-OwnerKey` points to the encrypted key enrolled for that workspace.
- For manual setup and separate CLI commands, see the [dashboard guide](dashboard/README.md).

The Windows transfer flow has been verified. Linux and macOS compatibility remains unverified.
