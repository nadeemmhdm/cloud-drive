# Changelog

## 1.1.1 - 2026-12-14
- Header layout: pinned Notifications, Theme, and Sign out icons to the far right edge of the top bar.
- Centered previews & dialogs: fixed global `margin: 0` reset overriding `<dialog>` centering so all image, video, PDF, text previews, and modals open centered on screen.
- Hide / show sidebar toggle: works smoothly on both desktop (collapsible rail, saved in `localStorage`) and mobile (slide-over drawer with dimmed backdrop and `X` close button).
- Upgraded shared folder & file links (`/s/<token>`): added Grid / List view toggle, lazy image thumbnails (without consuming download limits), click-to-preview modal, and a single 3-dot (`⋮`) action menu (Open/View and Download / Download as ZIP).
- Mobile responsive polish: 2-column grids on phones, horizontally scrollable filter chips and tabs, compact spacing, and full-width mobile dialogs.

## 1.1.0 - 2026-12-14
- Auto-runner fix: Windows scheduled tasks now trigger on both boot and logon with explicit working directory, SYSTEM fallback, and silent Startup VBS launcher (survives Fast Startup/reboot); macOS LaunchDaemons now set `0644`, `root:wheel`, `WorkingDirectory`, and run `launchctl bootstrap`; `launcher.py` creates log dir and sets `cwd` before starting Waitress.
- Local AI support backends: Admin Settings now connects to **Ollama** (`:11434`), **LM Studio** (`:1234`), **llama.cpp** (`:8081`), or any OpenAI-compatible URL with auto-detection, local `.gguf` model discovery, **Answer any question** mode, and live **Test AI connection**.
- Custom animated error pages (`404`, `403`, `500`) using the Uiverse.io retro TV card by Praashoo7 (MIT).
- Google Drive–inspired light theme redesign with animated icons, `+ New` button, sidebar storage bar, quick filter chips, Uiverse splash screen loader (SelfMadeSystem), and Uiverse input styling (adamgiebl).
- Single-storage auto-sorter: default category folders (`Images`, `Photos`, `Videos`, `Music`, `Voice`, `Documents`) automatically show matching files from all folders with zero duplicate storage.
- Added folder ZIP downloads, time-limited user shares, improved image thumbnails, offline SVG QR code in Admin Portal, download limits & expiry text on public links, Gallery view with full-screen slideshow, Music playlists, Duplicate Finder & storage cleanup, and Phone auto-upload (`Photos / Camera Roll`).
- GitHub release auto-updater with live UI update indicator, `NEW` badge, and 24-hour grace-period enforcement.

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

