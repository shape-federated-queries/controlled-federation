#!/usr/bin/env bash
# Builds the summaries of the federation (build/federation.json, written by `minibench generate`) with the
# shex-to-summary submodule of Comunica:
#   build/summaries/fedup-h0.nq                      the FedUP summary of the data
#   build/summaries/shape-index/shape-index.ttl      the shape index of the shapes, closed, without ASK reach
#   build/summaries/shape-index/shape-index-reach.ttl the same with the ASK reach (against the running endpoints)
# SASS is given a shape index and builds its LCGs when it loads it; `lcg` also writes them (sass/, sass-ask/) to
# check and inspect them. BUILD (build/ by default) is the federation.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOL="${SHEX_TO_SUMMARY:-$HERE/../coding/comunica/external/shex-to-summary}"
BUILD="${BUILD:-$HERE/build}"
OUT="$BUILD/summaries"
INDEX="$OUT/shape-index"
mkdir -p "$OUT"
run() { (cd "$TOOL" && bun lib/cli.ts "$@"); }
run fedup --manifest "$BUILD/federation.json" --out "$OUT/fedup-h0.nq"
run shape-index --manifest "$BUILD/federation.json" --out "$INDEX"
cp "$INDEX/shape-index.ttl" "$INDEX/shape-index-reach.ttl"
run ask-reach --shape-index "$INDEX/shape-index-reach.ttl"
run lcg --shape-index "$INDEX/shape-index.ttl" --out "$OUT/sass"
run lcg --shape-index "$INDEX/shape-index-reach.ttl" --out "$OUT/sass-ask"
