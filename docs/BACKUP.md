# Backup and recovery

A daily full backup runs inside the service and keeps the last 7. Each archive holds a consistent database snapshot,
file content, ticket attachments and configuration, with SHA-256 checksums. It is verified before older ones are removed.

```bash
sudo clouddrive backup            # full
sudo clouddrive backup --db-only
sudo clouddrive backup --list
sudo clouddrive restore clouddrive-YYYYMMDD-HHMMSS.tar
```

Backups are **not encrypted** and are on the same machine by default. Put them on another disk
(`--backup-dir` at install) or copy them elsewhere.

## Replacement hardware
1. Install CLOUD DRIVE (same or newer version) on the new machine.
2. Copy the backup archive into the new backup folder and make it readable by the `clouddrive` user.
3. `sudo clouddrive restore <file>`
4. Sign in with the old accounts. Server settings in `config.json` inside the archive are not applied
   automatically; copy any you want with `clouddrive config`.
