#!/usr/bin/env bash
# Bring a demo instance (DEMO_MODE, docs/admin/demo.md) up to date. Run it
# in the demo's checkout when the demo should catch up with the app, by
# hand or as the last step of the deploy that ships the app itself:
#
#   scripts/deploy-demo.sh               pull the branch that is checked out
#   scripts/deploy-demo.sh origin/dev    fetch, and check that commit out
#
# The second form is for a demo that is a git worktree beside the checkout
# the deploy runs from: a branch can be checked out in one worktree only,
# so the demo sits on the commit, detached.
#
# It pulls, installs the locked dependencies, rebuilds the seeded database
# (which applies new migrations and, when there were any, ends the demos in
# progress) and restarts the web service. If the seed no longer builds, it
# stops there: the service is not restarted and visitors keep the old demo.
#
# DEMO_RESTART is the command that restarts the service; the default suits
# a systemd user unit named kosmos-demo.
set -euo pipefail

cd "$(dirname "$0")/.."
restart=${DEMO_RESTART:-systemctl --user restart kosmos-demo.service}
# Run over ssh, the shell is not a login shell: uv may not be on PATH, and
# systemctl --user needs to be told where the user's bus is.
uv=$(command -v uv || echo "$HOME/.local/bin/uv")
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}

if ! grep -q '^DEMO_MODE=True' config/.env; then
  echo "config/.env does not set DEMO_MODE=True: this is not a demo instance." >&2
  exit 1
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "The checkout has uncommitted changes; commit or discard them first." >&2
  exit 1
fi

ref=${1:-}
before=$(git rev-parse --short HEAD)
if [ -n "$ref" ]; then
  git fetch --quiet --all
  # A commit from before demo mode existed would leave the service with
  # no demo to run.
  if ! git cat-file -e "$ref:apps/demo/management/commands/demo_build.py" 2>/dev/null; then
    echo "$ref does not have demo mode (apps/demo) yet; leaving the demo as it is." >&2
    exit 1
  fi
  git checkout --quiet --detach "$ref"
else
  git pull --ff-only
fi
"$uv" sync --frozen --no-dev
.venv/bin/python manage.py demo_build
$restart
echo "Demo deployed: $before -> $(git rev-parse --short HEAD)${ref:+ ($ref)}."
