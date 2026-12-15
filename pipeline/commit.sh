#!/bin/bash
# Commit whatever changed under store/ to the data store and push (retry on transient errors).
# DATA_BRANCH: main in the private repo pt-ev-data (set by .github/actions/store); data in the old fallback.
set -e
cd store
# Identity for every git step here, the rebase included: without it a rebase stops half-way, leaves
# .git/rebase-merge behind, and every later push of this run fails (lost samples on 14 Dec 2026).
git config user.name "pt-ev-open-data bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
# Clear a rebase left over from an earlier failure before doing anything else.
unstick() {
  git rebase --abort 2>/dev/null || true
  rm -rf .git/rebase-merge .git/rebase-apply   # if abort couldn't clear it
}
{ [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; } && unstick
git add -A
git diff --cached --quiet && { echo "nothing to commit"; exit 0; }
git commit -qm "$1"
b="${DATA_BRANCH:-data}"
for i in 1 2 3 4 5; do
  git push -q origin HEAD:"$b" && exit 0
  sleep $((i * 5))
  git pull -q --rebase origin "$b" || { echo "::warning::rebase onto $b failed; aborting it"; unstick; }
done
exit 1
