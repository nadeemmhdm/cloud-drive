#!/usr/bin/env bash
# Run the test suite against a throwaway data directory.
set -euo pipefail
cd "$(dirname "$0")"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
echo '{"secret_key":"test-only-secret-key-not-used-anywhere-else","reserve_gb":0.1,"update_check":false}' > "$tmp/config.json"
CLOUDDRIVE_CONFIG="$tmp/config.json" "${PYTHON:-python3}" app/manage.py test core "$@"
