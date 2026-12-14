# Updates and releases

`sudo clouddrive update` downloads the latest GitHub release, verifies its SSH signature against the public key
already installed with your copy, snapshots the database, installs into a new folder, migrates, and checks health.
If the check fails the previous release and database are restored. Daily automatic installs:
`sudo clouddrive config auto_update true` (Linux only).

Manual package: `sudo clouddrive update --from clouddrive-1.0.1.tar.gz --sha256 <hash>`

## Publishing a release (maintainers)
1. Create a signing key once and commit `release/allowed_signers` (see `scripts/release.sh`). Never commit the private key.
2. Raise `VERSION`, update `CHANGELOG.md`, commit.
3. `scripts/release.sh ~/clouddrive_signing`
4. Publish a GitHub release `vX.Y.Z` with both files from `dist/`.

Installations made before `allowed_signers` was committed cannot verify downloads and must use `--from`.
