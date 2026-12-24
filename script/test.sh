#!/bin/sh
# Lint and test the integration in a Python container, against the Home
# Assistant release that requirements_test.txt names.
# usage: sh script/test.sh [pytest arguments]   (from the repository root)
set -e
export MSYS_NO_PATHCONV=1
podman build -q -t localhost/ha-atrea-test -f script/Containerfile . >/dev/null
# A Windows drive shows every file as executable, which ruff reports: work on
# a copy with plain permissions.
podman run --rm -v "$(pwd -W 2>/dev/null || pwd):/work:ro" localhost/ha-atrea-test sh -c '
  mkdir /tmp/work && cd /work &&
  cp -r custom_components script tests pyproject.toml requirements_test.txt /tmp/work/ && cd /tmp/work &&
  find . -type f -exec chmod 644 {} + &&
  ruff check . && ruff format --check . &&
  python -m pytest -q -n 4 -p no:cacheprovider --cov --cov-report term-missing "$@"
' -- "$@"
