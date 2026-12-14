#!/usr/bin/env bash
# macOS entry point; the logic is shared with install.sh.
set -euo pipefail
[ "$(uname -s)" = Darwin ] || { echo "This installer is for macOS." >&2; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" 2>/dev/null && pwd || true)"
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "$here/install.sh" ]; then exec bash "$here/install.sh" "$@"; fi
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
curl --proto '=https' --tlsv1.2 -fsSL "https://raw.githubusercontent.com/${CLOUDDRIVE_REPO:-nadeemmhdm/cloud-drive}/main/install.sh" -o "$tmp"
bash "$tmp" "$@"
