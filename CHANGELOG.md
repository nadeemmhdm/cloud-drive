# Changelog

## 1.0.0 - 2026-12-14
- First release: web app, installer, CLI, backups, updates with rollback, sharing, admin portal, support tickets.

## Unreleased

- New: **largest single file** setting (Admin > Settings, default 5 GB, 0 = no limit). The server refuses bigger files before
  storing anything, including uploads into shared folders. The web app shows the limit next to Upload and warns before sending.
- UI: upload panel shows done and failed files in green and red, has "Clear finished", animated progress, a clear drop-zone
  overlay when dragging files, press feedback on buttons and larger touch targets on phones.

### Security audit fixes

- Fixed: a public link with downloads switched off could still hand out files that cannot be previewed (`?view=1`).
- Fixed: first-run setup with no setup code configured could be completed by any computer on the network; it is now limited to this computer.
- Fixed: deleting files could remove content from disk before the database change was saved, so a failure part-way lost data. Content is now removed only after the change is committed.
- Fixed: a just-finished upload could be removed by housekeeping if the upload had taken more than a day.
- Fixed: restoring a backup now checks every path before changing anything and restores the database last.
- Fixed: a failed automatic rollback during an update could leave the service stopped.
- Fixed: invalid quota values (nan, inf, text), invalid release tags and invalid `clouddrive config` values caused crashes instead of clear errors.
- Hardened: systemd service sandboxing, `ai_url` must be http(s), missing ticket attachments return 404.
- Tests: added regression tests for each fix above.

