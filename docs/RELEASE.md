# ClipCrop release preparation

The Windows source package contains the CLI, dashboard source, schemas, demo records, workflows, and setup instructions. The `creatoros` Python package remains at version 0.2.0 and uses workspace schema 2.0.0.

The public source package starts with an empty workspace. Optional demo records live under `demo/data/`. Extract the ZIP with the Windows archive tool. The workspace backup commands are for private workspace snapshots. [Public source and site guide](PUBLISHING.md)

## Start with a clean workspace

1. Extract the source ZIP into a new writable folder. Open a terminal in that folder.
2. Run `scripts\setup.bat` in Command Prompt or `.\scripts\setup.ps1` in PowerShell. The script creates a local Python environment, initializes a fresh configuration, and runs the environment check.
3. Run the commands below.

```powershell
.\.venv\Scripts\python.exe -m creatoros validate
.\.venv\Scripts\python.exe -m creatoros agency brief onboarding --json
```

Open the folder in a filesystem-enabled assistant and ask it to onboard a brand using the ClipCrop workflow. To try sample data, use `demo load` in a separate copy. For browser use, build the optional frontend and set up the owner credential and local TLS. [Chat guide](AGENCY.md) · [Dashboard setup](../dashboard/README.md)

## Upgrade a copy of an existing workspace

1. Stop ClipCrop and copy the existing folder while idle, or verify a workspace ZIP created by the existing version. Keep that copy as the rollback point.
2. Prepare the new source in a separate folder. Bring over the old `config.json`, `data/`, and any workspace-relative assets or evidence files referenced in the records. Keep the enrolled owner's encrypted private key separately at its existing path.
3. Run the setup script in the new folder. Then run the checks below from that folder.

```powershell
.\.venv\Scripts\python.exe -m creatoros doctor
.\.venv\Scripts\python.exe -m creatoros migrate --json
.\.venv\Scripts\python.exe -m creatoros validate
```

When migration has changes to make, it creates a pre-migration data ZIP. Unsigned approvals on unpublished legacy content go back to review and retain the earlier approval metadata. Unsigned historical published or analyzed records require individual review before migrating. A current v2 workspace needs no data conversion. If verification fails, resume in the original folder or restore the verified archive into a fresh location. [Authorization model](AUTHORIZATION.md) · [Backup and restore](../README.md#back-up-and-move-a-workspace)

## Verification evidence

| Check | Verified result |
| --- | --- |
| Windows 11 Pro and Python | Full regression on Python 3.11.18 and 3.14.10, with 67 tests passing on each. |
| Clean installation | PowerShell and Command Prompt setup in separate restored source folders with spaces in their paths. |
| Upgrade | A v1 content, task, and memory fixture migrated to v2. The prior approval stayed in history, the item required review, and the pre-migration ZIP restored the original bytes. A repeat migration made no changes. |
| Browser and portability | Chrome covered brand setup, draft, owner approval, calendar, and logout. The dashboard rebuilt from a restored workspace ZIP and verified the original signed approval over newly configured loopback TLS. |
| Linux and macOS | Instructions are available for the CLI. This release verification covers Windows. |

The dashboard requires the locally configured HTTPS certificate to be trusted by the owner. Local filesystem or terminal control can bypass the process-level authorization boundary. Sudden power-loss durability remains unverified. External publishing remains disabled. [Engineering audit](ENGINEERING_AUDIT.md) · [Transaction limits](TRANSACTIONS.md)
