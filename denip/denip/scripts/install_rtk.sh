#!/usr/bin/env bash
set -euo pipefail

if command -v rtk >/dev/null 2>&1; then
  echo "rtk already installed: $(rtk --version)"
  exit 0
fi

curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/refs/heads/master/install.sh | sh

echo 'RTK installed. If rtk is not found, add ~/.local/bin to PATH.'
echo 'Cursor integration: rtk init -g --agent cursor'