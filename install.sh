#!/usr/bin/env bash
# CLOUD DRIVE installer for Linux and macOS.
#   curl -fsSLO https://raw.githubusercontent.com/nadeemmhdm/cloud-drive/main/install.sh
#   less install.sh && sudo bash install.sh
# Options are passed to "clouddrive install" (for example --yes --port 8080).
set -euo pipefail

main() {
  local repo="${CLOUDDRIVE_REPO:-nadeemmhdm/cloud-drive}" ref="${CLOUDDRIVE_REF:-main}" src="" tmp=""
  [ "$(id -u)" -eq 0 ] || [ -n "${CLOUDDRIVE_ROOT:-}" ] || { echo "Please run with sudo." >&2; exit 1; }
  case "$(uname -s)" in Linux|Darwin) ;; *) echo "Unsupported system: $(uname -s). On Windows use install.ps1." >&2; exit 1 ;; esac
  case "$(uname -m)" in x86_64|amd64|aarch64|arm64) ;; *) echo "Unsupported CPU: $(uname -m)" >&2; exit 1 ;; esac

  if ! command -v python3 >/dev/null || ! python3 -c 'import sys,venv,ensurepip; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
    echo "Python 3.10+ with venv is required. These system packages will be installed: python3 (and venv support)."
    case " $* " in *" --yes "*|*" -y "*) ;; *) read -r -p "Continue? [y/N] " a </dev/tty; [[ "$a" =~ ^[Yy] ]] || exit 1 ;; esac
    if command -v apt-get >/dev/null; then apt-get update && apt-get install -y python3 python3-venv
    elif command -v dnf >/dev/null; then dnf install -y python3
    elif [ "$(uname -s)" = Darwin ]; then echo "Install Python 3.10+ from https://www.python.org/downloads/ and run again." >&2; exit 1
    else echo "Install Python 3.10+ with your package manager and run again." >&2; exit 1; fi
    python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || { echo "The system Python is too old for CLOUD DRIVE." >&2; exit 1; }
  fi

  # Run from a checkout or an offline bundle when possible; otherwise download the source over HTTPS.
  local here; here="$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" 2>/dev/null && pwd || true)"
  if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "$here/cli/clouddrive.py" ]; then
    src="$here"
  else
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    echo "Downloading $repo ($ref)..."
    curl --proto '=https' --tlsv1.2 -fsSL "https://codeload.github.com/$repo/tar.gz/$ref" -o "$tmp/src.tar.gz"
    if [ -n "${CLOUDDRIVE_SHA256:-}" ]; then
      echo "$CLOUDDRIVE_SHA256  $tmp/src.tar.gz" | { command -v sha256sum >/dev/null && sha256sum -c - || shasum -a 256 -c -; }
    fi
    mkdir "$tmp/src"; tar -xzf "$tmp/src.tar.gz" -C "$tmp/src" --strip-components=1
    src="$tmp/src"
  fi
  local extra=()
  [ -d "$src/wheelhouse" ] && extra=(--wheelhouse "$src/wheelhouse")
  python3 -I "$src/cli/clouddrive.py" install ${extra[@]+"${extra[@]}"} "$@"
}

main "$@"
