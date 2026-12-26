#!/bin/bash
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/../.."
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD"
if [[ "${1:-}" == "--variants" ]]; then
    exec "$PWD/.venv/bin/python" "$here/sil_variants.py"
fi
exec "$PWD/.venv/bin/python" "$here/present.py"
