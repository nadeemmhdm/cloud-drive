# Architecture

```
Browser ──HTTP(S)── Waitress ── Django ── SQLite (WAL)
                                   └───── blobs on disk (files/ab/<id>)
Optional: llama-server on 127.0.0.1:8081 (separate service)
```

| Path | Contents |
|---|---|
| `app/core/auth_api.py` | accounts, recovery, sessions |
| `app/core/files_api.py` | files, uploads, permissions |
| `app/core/share_api.py` | user shares and links |
| `app/core/admin_api.py`, `tickets_api.py`, `ai.py` | portal and support |
| `app/core/backup.py`, `maintenance.py` | backups and housekeeping |
| `app/web/` | dependency-free HTML, CSS and JavaScript |
| `cli/` | installer, service manager, updater, uninstaller |

**Choices.** SQLite instead of PostgreSQL keeps a 4 GB machine light and backups simple; it suits a household or
small office, not hundreds of concurrent writers. Waitress runs the same way on all three systems, so no Gunicorn or
Nginx is required. File content is immutable: copies share a blob and edits write a new one.
Quota counts each copy.
