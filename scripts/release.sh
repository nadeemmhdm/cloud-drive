#!/usr/bin/env bash
# Build and sign a release:  scripts/release.sh /path/to/private_ed25519_key
# One-time setup:
#   ssh-keygen -t ed25519 -f ~/clouddrive_signing -C release@clouddrive
#   echo "release@clouddrive $(cut -d' ' -f1,2 ~/clouddrive_signing.pub)" > release/allowed_signers   # commit this
# Upload both files in dist/ to a GitHub release tagged v<VERSION>.
set -euo pipefail
cd "$(dirname "$0")/.."
key="${1:?usage: scripts/release.sh PRIVATE_KEY}"
v="$(cat VERSION)"; out="dist/clouddrive-$v.tar.gz"
[ -f release/allowed_signers ] || { echo "Create release/allowed_signers first (see the top of this script)." >&2; exit 1; }
mkdir -p dist; rm -f "$out" "$out.sig"
git archive --format=tar.gz --prefix="clouddrive-$v/" -o "$out" HEAD
ssh-keygen -Y sign -f "$key" -n clouddrive "$out"
(cd dist && sha256sum "clouddrive-$v.tar.gz")
