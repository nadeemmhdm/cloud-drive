# Installation

## Requirements
Python 3.10+, 64-bit x86 or ARM, 512 MB RAM (4 GB recommended), 1 GB free disk. Linux needs systemd.
On Debian/Ubuntu/Fedora the installer can add Python; on macOS install it from python.org first.
Python libraries are installed into a private virtual environment; system Python packages are not changed.

## Options
```bash
sudo bash install.sh --port 8080 --data-dir /mnt/disk/clouddrive --backup-dir /mnt/backup/clouddrive \
  --hostname files --bind 192.168.1.100 --no-firewall --yes
```
Data and backup folders must be empty or previously created by CLOUD DRIVE. The default port is 80 when free, else 8080.
Running the installer again repairs services and permissions without touching data or configuration.

Pin what you download with `CLOUDDRIVE_REF=v1.1.1` and `CLOUDDRIVE_SHA256=<hash>`.

## Locations
| | Linux | macOS | Windows |
|---|---|---|---|
| Application | `/opt/clouddrive` | `/usr/local/clouddrive` | `%ProgramData%\CloudDrive\app` |
| Configuration | `/etc/clouddrive` | `/usr/local/etc/clouddrive` | `...\CloudDrive\config` |
| Data | `/var/lib/clouddrive` | `/usr/local/var/clouddrive/data` | `...\CloudDrive\data` |
| Backups | `/var/backups/clouddrive` | `/usr/local/var/clouddrive/backups` | `...\CloudDrive\backups` |

## Services
- **Linux:** systemd unit `clouddrive`, run by the unprivileged `clouddrive` user.
- **macOS:** LaunchDaemon `in.qezvo.clouddrive`, run as the user who invoked `sudo`.
- **Windows:** a boot-time scheduled task running as `LOCAL SERVICE` with restart on failure (not a native Windows Service).

## Offline installation
On an online machine with the same OS, CPU and Python version run `scripts/offline-bundle.sh`,
copy the archive to the server, extract it and run `sudo bash install.sh`. Python itself must already be there.

## Network
Reserve the server's IP in your router's DHCP settings. `http://<hostname>.local` needs mDNS (Avahi on Linux).
Active `ufw` or `firewalld` gets a rule for the port (ufw rule assumes a /24 subnet). Do not forward the port on your router.
For HTTPS see [deploy/nginx.conf](../deploy/nginx.conf).
