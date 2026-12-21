#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=deploy/cloud-run
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
: "${CODEX_BINARY:?set CODEX_BINARY to the Linux x86_64 native Codex executable}"
[[ "$("$CODEX_BINARY" --version)" == "codex-cli 0.179.0" ]]
install -m755 "$CODEX_BINARY" "$stage/codex"
mkdir "$stage"/{books,rm_hotfix,embeddings}
cp "$dir"/{Dockerfile,instructions.md} "$stage/"
cp data/bbs/2027/editions.json "$stage/"
cp -r schemas "$stage/"
cp rm_hotfix/*.py "$stage/rm_hotfix/"
cp data/books/{RMUC,RMUL,RMU,RMUP,RMUCP,RMULP,RMUCA,RMULA}.json "$stage/books/"
cp .cache/embeddings/bge-small-zh-v1.5/{model.onnx,tokenizer.json} "$stage/embeddings/"
for index in .cache/embeddings/bge-small-zh-v1.5/*.npz; do
    if [[ -f "$index" ]]; then cp "$index" "$stage/embeddings/"; fi
done
chmod a+r "$stage"/{books,rm_hotfix,schemas}/*
uv pip install --quiet --python-version 3.12 --python-platform x86_64-manylinux_2_36 \
    --only-binary :all: --target "$stage/packages" -r "$dir/requirements.lock"
docker build --platform linux/amd64 -t "${1:-rmh-daily:local}" "$stage"
