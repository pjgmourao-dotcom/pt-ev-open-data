#!/bin/bash
# Commit whatever changed under store/ to the data store and push (retry on transient errors).
# DATA_BRANCH: main in the private repo pt-ev-data (set by .github/actions/store); data in the old fallback.
set -e
cd store
git add -A
git diff --cached --quiet && { echo "nothing to commit"; exit 0; }
git -c user.name="pt-ev-open-data bot" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "$1"
for i in 1 2 3 4 5; do
  git push -q origin HEAD:"${DATA_BRANCH:-data}" && exit 0
  sleep $((i * 5)); git pull -q --rebase origin "${DATA_BRANCH:-data}" || true
done
exit 1
