#!/usr/bin/env bash
# Fetch the archive data a nightly run saved, so a release check can run with the network off (Derek, 3 Dec 2026:
# no dependencies on outside services in release CI). Usage:
#   scripts/saved_archive_data.sh <artifact name> <folder> [run id]
# Looks in the given run, or else in the newest nightly runs on main, for the artifact and unpacks it into <folder>.
# Exits 1 when there is none: the check is then not measured (never a pass), and the nightly run must save it.
set -u
name="$1"; dest="$2"; pick="${3:-}"
repo="${GITHUB_REPOSITORY:-derek/diplo}"
if [ -n "$pick" ]; then runs="$pick"
else runs=$(gh api "repos/$repo/actions/workflows/nightly.yml/runs?branch=main&status=completed&per_page=10" --jq '.workflow_runs[].id'); fi
for run in $runs; do
  art=$(gh api "repos/$repo/actions/runs/$run/artifacts?name=$name" --jq '[.artifacts[] | select(.expired | not)][0].id // empty')
  [ -n "$art" ] || continue
  mkdir -p "$dest"
  if gh api "repos/$repo/actions/artifacts/$art/zip" > "$RUNNER_TEMP/$name.zip" && unzip -q -o "$RUNNER_TEMP/$name.zip" -d "$dest"; then
    rm -f "$RUNNER_TEMP/$name.zip"
    echo "Using $name saved by run $run ($(du -sh "$dest" | cut -f1))"
    echo "run=$run" >> "${GITHUB_OUTPUT:-/dev/null}"
    exit 0
  fi
done
echo "::error::No saved archive data '$name' in the latest nightly runs on main. The check is not measured: run the nightly workflow on main (it saves the data), then run the release checks again."
exit 1
