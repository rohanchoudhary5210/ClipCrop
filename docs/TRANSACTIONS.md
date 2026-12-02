# Workspace transaction recovery

CreatorOS journals grouped content writes, approval events, idea promotion, calendar confirmation and cancellation, handovers, session completion records and task board, demo loading, workspace initialization, schema migrations, and backup restores. A single workspace lock serializes cooperating readers and writers. Each transaction stages its changes in memory under that lock.

## Commit protocol

1. Capture the original and intended bytes with their SHA-256 digests, canonical relative paths, and the previous revision for versioned JSON records. Check that on-disk bytes still match the captured bytes. A unique transaction ID names the journal in `logs/.transactions/`.
2. Write a checksummed `prepared` journal with the full before and after images before touching targets. Flush the temporary file, atomically replace the journal entry and flush directory metadata on supported POSIX filesystems.
3. Recheck and apply each path with a flushed atomic replacement, exclusive file creation, or file removal. Verify the intended bytes across all targets. Flush directory metadata on supported POSIX filesystems.
4. Atomically replace the prepared journal with a compact `committed` receipt. The receipt keeps path, expected revision and before/after hashes. Images are discarded from the live receipt. The append-only activity log is written after commit. Approval and revocation records are primary data committed with their associated content changes.

Session records, checkpoint files and the generated task board commit together. The optional session backup runs after that commit. Its failure leaves the saved session accessible. Retrying the same completion can create the missing backup.

## Startup and recovery

Normal engine operations stop when a prepared or unreadable journal is found. The recovery commands keep the workspace lock and can run with `--root` even when an interrupted restore has yet to create `config.json`.

```text
creatoros transaction list
creatoros transaction inspect <transaction-id>
creatoros transaction recover [<transaction-id>]
```

Recovery rolls prepared transactions back. It preflights every path before writing. A path must match its exact original bytes, its exact intended bytes, or the recorded absence of a file. If anything has unrelated bytes or a newer revision, recovery stops and leaves the journal and targets for review. A corrupt journal also blocks recovery. Preserve the affected workspace and verify a backup before choosing an offline repair or restoring into a fresh directory. There is no force-recovery mode.

Recovery walks changed files in reverse order, restoring their before images, and marks the journal `rolled_back` when done. A second attempt safely resumes an interrupted rollback. Committed receipts are final and recovery leaves their target files alone. A termination before a prepared journal is installed leaves the target records untouched. Transaction status and inspection show hashes and metadata without dumping file images.

## Durability and portability limits

Transactions coordinate CreatorOS processes on a local filesystem. An unrestricted external editor can race the gap between a file comparison and replacement. Run external edits, folder copies and journal repair with the workspace idle. A process exit can leave empty directories or temporary files. Those files are outside the record set and excluded from backups.

Files use flush, `fsync` and atomic replacement. POSIX also flushes directory entries where supported. Windows has no portable directory flush in this implementation. Power loss, write caches, network shares, filesystem corruption, and non-cooperating processes are outside the tested guarantee. Keep verified backups as secondary recovery. Portable archive creation excludes journals and requires a clear workspace. Prepared journals hold base64 images and staged writes consume memory, so especially large media restores need corresponding free disk and memory.
