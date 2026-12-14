# Updates and releases

`sudo clouddrive update` downloads the latest GitHub release, verifies its SSH signature against the public key
already installed with your copy, snapshots the database, installs into a new folder, migrates, and checks health.
If the check fails the previous release and database are restored.

## Automatic update checks and 24-hour grace period

The server checks the latest GitHub release (`nadeemmhdm/cloud-drive`) on startup and every hour.
When a newer version is found:

- An **update indicator banner** appears in the web interface and a `NEW` badge marks the Admin Portal.
- The old version is allowed to keep running for **24 hours** from when the update is first detected.
- After 24 hours, API and share-link requests return `426 Upgrade Required` and the web interface shows an
  **Update required** screen until the server is updated.
- Going offline after detecting an update does **not** reset the 24-hour timer.
- Installations that have never detected a newer release continue running normally offline.

Automatic daily install is enabled by default on Linux (`sudo clouddrive config auto_update false` to disable).
To disable the 24-hour enforcement timer: `sudo clouddrive config enforce_update_grace false`.

Manual package: `sudo clouddrive update --from clouddrive-1.0.1.tar.gz --sha256 <hash>`

## Publishing a release (maintainers)
1. Create a signing key once and commit `release/allowed_signers` (see `scripts/release.sh`). Never commit the private key.
2. Raise `VERSION`, update `CHANGELOG.md`, commit.
3. `scripts/release.sh ~/clouddrive_signing`
4. Publish a GitHub release `vX.Y.Z` with both files from `dist/`.

Installations made before `allowed_signers` was committed cannot verify downloads and must use `--from`.
