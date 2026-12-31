#!/bin/bash
# Collect deals, store them on the one-commit `data` branch, then touch main so GitHub republishes the site.
#   ./update.sh            collect and publish
#   ./update.sh --publish  publish the data already in site/data
set -euo pipefail
cd "$(dirname "$0")"
export GIT_AUTHOR_NAME=deals-bot GIT_AUTHOR_EMAIL=noreply@anthropic.com GIT_COMMITTER_NAME=deals-bot GIT_COMMITTER_EMAIL=noreply@anthropic.com
FILES="deals.json top.json meta.json history.json"
git pull -q --ff-only origin main
if [ "${1:-}" != "--publish" ]; then
  # start from the last published data: failed stores keep old deals, price history goes on
  if git fetch -q --depth 1 origin data; then for f in $FILES; do git show "FETCH_HEAD:$f" > "site/data/$f"; done; fi
  python3 collector/collect.py
fi
# refuse to replace good data with a mostly failed run
python3 - <<'P'
import json, sys
m = json.load(open("site/data/meta.json"))
ok = sum(s["ok"] for s in m["stores"])
print(f"{ok}/{len(m['stores'])} stores theek")
if ok < len(m["stores"]) / 2: sys.exit("Aadhay se zyada stores fail huay, website nahi badli.")
open("last-update.txt", "w").write(m["updated"] + "\n")
P
index=$(mktemp -u)
for f in $FILES; do GIT_INDEX_FILE=$index git update-index --add --cacheinfo "100644,$(git hash-object -w "site/data/$f"),$f"; done
commit=$(git commit-tree -m "Deals data" "$(GIT_INDEX_FILE=$index git write-tree)")
rm -f "$index"
git push -q --force origin "$commit:refs/heads/data"
git add last-update.txt
git diff --cached --quiet || { git commit -q -m "Publish deals"; git push -q origin HEAD:main; }
