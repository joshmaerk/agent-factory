#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export FACTORY_DEPLOYMENT=azure
export FACTORY_VECTOR_BACKEND=sql
export FACTORY_UI_DIR="$PWD/ui"
exec python -m app.serve
