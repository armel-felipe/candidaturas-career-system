#!/usr/bin/env sh
set -eu

project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

test_root="$project_root"
cleanup_test_root=""
if ! test -w "$project_root"; then
  # Production containers mount the canonical source read-only.  Run from a
  # disposable writable copy so pytest can create SQLite WAL/journal files,
  # reports and other test-local state without weakening bot isolation.
  test_root=$(mktemp -d "${TMPDIR:-/tmp}/candidaturas-pytest.XXXXXX")
  cleanup_test_root="$test_root"
  tar -C "$project_root" \
    --exclude='./.git' \
    --exclude='./.venv' \
    --exclude='./node_modules' \
    --exclude='./hermes-src/.venv' \
    --exclude='./hermes-src/node_modules' \
    --exclude='./.pytest-cache' \
    -cf - . | tar -C "$test_root" -xf -
fi

# The bot gateway exports production authority and profile settings.  Project
# tests create isolated temporary databases and must not inherit those values,
# otherwise Database() validates a temporary DB against the live authority
# ledger before the test can provision its own schema.
unset \
  CAREER_CONTROL_DB_PATH \
  CAREER_AUTHORITY_LEDGER_PATH \
  CAREER_CONTROL_DB_ID \
  CAREER_RUNTIME_PERSISTENCE_MODE \
  CAREER_HERMES_PROFILE_NAME

if "$test_root/scripts/python.sh" -m pytest -q "$test_root/tests" \
  --import-mode=importlib "$@"; then
  status=0
else
  status=$?
fi

if [ -n "$cleanup_test_root" ]; then
  rm -rf "$cleanup_test_root"
fi
exit "$status"
