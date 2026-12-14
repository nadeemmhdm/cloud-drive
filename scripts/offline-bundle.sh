#!/usr/bin/env bash
# Run on an online machine with the SAME OS, CPU and Python version as the target server.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf wheelhouse; python3 -m pip download -r requirements.txt -d wheelhouse
mkdir -p dist
tar -czf "dist/clouddrive-offline-$(cat VERSION).tar.gz" --exclude=__pycache__ app cli release deploy wheelhouse install.sh install.ps1 VERSION requirements.txt LICENSE
echo "Copy dist/clouddrive-offline-$(cat VERSION).tar.gz to the server, extract it, then run: sudo bash install.sh"
