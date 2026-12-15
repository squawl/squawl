#!/bin/sh
# Fail if any non-merge commit in BASE..HEAD lacks a Signed-off-by line with its author's email.
base=$1 head=$2 missing=0
for c in $(git rev-list --no-merges "$base..$head"); do
  email=$(git log -1 --format=%ae "$c")
  if ! git log -1 --format=%B "$c" | grep -i '^Signed-off-by:' | grep -qiF "<$email>"; then
    echo "::error::$(git log -1 --format='%h %s' "$c") has no Signed-off-by for $email"
    missing=1
  fi
done
if [ "$missing" = 1 ]; then
  echo "Sign off with git commit -s. To fix commits already made, run"
  echo "git rebase --signoff $base and force-push."
  exit 1
fi
echo "All commits signed off."
