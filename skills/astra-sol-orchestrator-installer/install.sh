#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)' >/dev/null 2>&1; then
        exec "$candidate" "$SCRIPT_DIR/install.py" "$@"
    fi
done
printf '%s\n' 'ERROR: Python 3.11+ is required. No files were changed.' >&2
exit 2
