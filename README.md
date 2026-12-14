<div align="center">
<img src="docs/images/logo.svg" width="96" alt="CLOUD DRIVE logo">

# CLOUD DRIVE

**Self-hosted file storage for your local network. Works without the internet.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/nadeemmhdm/cloud-drive/actions/workflows/ci.yml/badge.svg)](https://github.com/nadeemmhdm/cloud-drive/actions)

<img src="docs/images/drive-light.png" width="800" alt="My Drive in the light theme">
</div>

## Features

- Resumable chunked uploads, previews, text editing, folders, search, trash, starred and recent
- Per-user quotas (1 GB by default, up to 60 GB) and an admin-set limit for the largest single file, both enforced by the server
- Sharing with users (view, download, upload, create folders, edit, delete) and password-protected, expiring LAN links
- Admin portal: users, quotas, links, audit log, backups, settings, real system statistics
- Support tickets with documentation-based answers and an optional local AI model
- Verified backups, signed updates with automatic rollback, start at boot
- Light and dark glass interface for desktop and mobile

## Install

**Linux and macOS**

```bash
curl -fsSLO https://raw.githubusercontent.com/nadeemmhdm/cloud-drive/main/install.sh
less install.sh            # read before running
sudo bash install.sh
```

**Windows 10/11** (PowerShell as administrator)

```powershell
iwr https://raw.githubusercontent.com/nadeemmhdm/cloud-drive/main/install.ps1 -OutFile install.ps1 -UseBasicParsing
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

The installer shows a compatibility report and what it will change, then prints the address and a one-time **setup code**.
Open the address in a browser and create the administrator account.

## Manage

| Task | Command (use `sudo` on Linux/macOS) |
|---|---|
| Status, start, stop, restart | `clouddrive status` / `start` / `stop` / `restart` |
| Logs and diagnosis | `clouddrive logs` / `diagnose` / `repair` |
| Backup and restore | `clouddrive backup` / `restore FILE` |
| Updates | `clouddrive check-update` / `update` / `rollback` |
| Uninstall, keeping data | `clouddrive uninstall` |
| Remove everything | `clouddrive uninstall --purge` |

## Platform status

| Platform | Status |
|---|---|
| Ubuntu 24.04 x86_64 | Unit, browser, install, backup, restore, update and uninstall tests passed (in a container; systemd was simulated, reboot not tested) |
| Debian, Mint, Fedora, Rocky, AlmaLinux | Expected to work, **not yet tested** |
| Windows 10/11 | Implemented, **not yet tested** |
| macOS | Implemented, **not yet tested** |
| ARM64 | Implemented, **not yet tested** |

Please report results through [issues](https://github.com/nadeemmhdm/cloud-drive/issues).

## Documentation

- [Installation and offline install](docs/INSTALL.md)
- [Administration](docs/ADMIN.md)
- [Backup and recovery](docs/BACKUP.md)
- [Updates and releases](docs/UPDATES.md)
- [Local AI](docs/AI.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Roadmap and known limits](docs/ROADMAP.md)
- [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
./tests_run.sh
python app/manage.py migrate && python app/clouddrive/serve.py   # http://localhost:8080
```

## License

[MIT](LICENSE). Built by [Nadeem Muhammed M](https://github.com/nadeemmhdm).
