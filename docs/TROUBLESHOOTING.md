# Troubleshooting

| Problem | Try |
|---|---|
| Page does not open | `sudo clouddrive status`, then `diagnose`. Check same network, no guest Wi-Fi isolation, firewall. |
| "Only available on the local network" | You are using a public address or unknown host name. Add it: `clouddrive config extra_hosts name`. |
| `.local` name fails | Install/start Avahi, or use the IP address. |
| Port in use | Install with `--port`, or `clouddrive config port 8090`. |
| "Not enough unallocated storage" | Lower quotas, or set a smaller `reserve_gb`. |
| Service fails after OS upgrade | `sudo clouddrive repair`. If Python was upgraded, delete the release `venv` first. |
| Logs | `sudo clouddrive logs -n 200` |
