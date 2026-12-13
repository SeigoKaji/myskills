#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd)"
for runner in python3 python; do
  if command -v "$runner" >/dev/null && "$runner" -I -B -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
    exec "$runner" -I -B "$here/install.py" "$@"
  fi
done
echo 'Python 3.8 or newer is required. Check python3 or python on PATH.' >&2
exit 1
