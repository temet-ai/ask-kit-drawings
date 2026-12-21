#!/usr/bin/env bash
# Makes the kit's own Python environment in .venv, with PyMuPDF, the one package drawings.py needs.
# ask-kit runs it at install; the kit runs it on first use when .venv is missing (a linked kit).
set -euo pipefail
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then
  uv venv --quiet --allow-existing .venv
  uv pip install --quiet --python .venv/bin/python "pymupdf>=1.24"
else
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --disable-pip-version-check "pymupdf>=1.24"
fi
.venv/bin/python -c "import pymupdf; print('drawings: PyMuPDF', pymupdf.__version__)"
