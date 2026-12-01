#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

system_python="${PYTHON_BIN:-python3}"
create_venv=0
python="venv/bin/python"
if [[ ! -x "$python" ]]; then
    python="$system_python"
    create_venv=1
fi

if [[ $# -gt 1 || ( $# -eq 1 && "${1:-}" != --dev ) ]]; then
    printf 'Ús: %s [--dev]\n' "$0" >&2
    exit 2
fi

if ! "$python" -I -c 'import sys; sys.exit(sys.version_info[:2] != (3, 14))'; then
    printf 'Cal Python 3.14. Per a un entorn nou, indica’l amb PYTHON_BIN=python3.14.\n' >&2
    exit 1
fi

if (( create_venv )); then
    "$python" -I -m venv venv
fi

locks=(-r requirements.lock.txt)
if [[ ${1:-} == --dev ]]; then
    locks+=(-r requirements-dev.lock.txt)
fi
venv/bin/python -I -m pip --disable-pip-version-check install --require-hashes "${locks[@]}"
printf '\nDiagnòstic: ./venv/bin/python -m src.main doctor\n'
