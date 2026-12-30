#!/bin/bash
set -eu
cd "$(dirname "$0")"
data="$(cd ../../tmp/native_analysis/001261-${1:-nwb} && pwd)"
test -f "$data/sanpy2.json"
npm run build
site=$(mktemp -d)
trap 'rm -f "$site/index.html" "$site/assets" "$site/data"; rmdir "$site"' EXIT
ln -s "$PWD/dist/index.html" "$PWD/dist/assets" "$site/"
ln -s "$data" "$site/data"
node serve.mjs "$site" "${PORT:-8767}" "$(basename "$data")"
