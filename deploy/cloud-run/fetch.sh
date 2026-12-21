#!/usr/bin/env bash
# Download only public Q&A review materials, never Secret Manager contents.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
: "${PROJECT_ID:?set PROJECT_ID}"
date_key=${1:-$(TZ=Asia/Shanghai date +%F)}
[[ "$date_key" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]
root="gs://${PROJECT_ID}-private/2027/runs/$date_key"
dest=".cache/review/cloud-$date_key"
mkdir -p "$dest"
gcloud storage cp "$root/run.json" "$dest/run.json" --quiet
if python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["quick"] or d["focus"]))' "$dest/run.json"; then
    mkdir -p "$dest/cases"
    gcloud storage cp "$root/queue.json" "$root/review.md" "$root/snapshot.json" "$dest/" --quiet
    gcloud storage cp "$root/cases/*.json" "$dest/cases/" --quiet
    echo "$dest/review.md"
fi
if python3 -c 'import json,sys; sys.exit("commit" not in json.load(open(sys.argv[1])))' "$dest/run.json"; then
    gcloud storage cp "$root/final.json" "$dest/" --quiet
fi
gcloud storage cp "$root/summary.txt" "$dest/summary.txt" --quiet
echo "$dest/summary.txt"
if gcloud storage objects describe "$root/bbs.json" --quiet >/dev/null 2>&1; then
    gcloud storage cp "$root/bbs.json" "$dest/" --quiet
    echo "$dest/bbs.json"
fi
