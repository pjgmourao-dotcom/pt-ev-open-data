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
# Two samplers (sampler.yml and the sample.yml cron backup) can store the same 5-minute sample, so the rebase
# meets the same file on both sides (17 Dec 2026). Keep the copy already in the store; any other conflict aborts.
resolve() {
  while [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; do
    c=$(git diff --name-only --diff-filter=U)
    [ -n "$c" ] && ! echo "$c" | grep -qv '^data/samples/' || return 1
    echo "$c" | xargs git checkout --ours --
    echo "$c" | xargs git add --
    if git diff --cached --quiet; then git rebase --skip >/dev/null 2>&1 || true   # nothing of ours left in it
    else GIT_EDITOR=true git rebase --continue >/dev/null 2>&1 || true; fi
  done
}
git add -A
git diff --cached --quiet && { echo "nothing to commit"; exit 0; }
git commit -qm "$1"
b="${DATA_BRANCH:-data}"
for i in 1 2 3 4 5; do
  git push -q origin HEAD:"$b" && exit 0
  sleep $((i * 5))
  git pull -q --rebase origin "$b" || resolve || { echo "::warning::rebase onto $b failed; aborting it"; unstick; }
done
exit 1
