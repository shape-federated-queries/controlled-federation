#!/usr/bin/env bash
# Serves every generated dataset in its own QLever endpoint, one container per dataset, on consecutive ports from
# the base port of config/benchmark.json (in the order of its datasets). The image is pinned by digest.
#   scripts/endpoints.sh up     index (if needed) and serve every dataset
#   scripts/endpoints.sh down   stop and remove the containers
# BUILD (build/ by default) is the federation to serve, and CONFIG its configuration (config/benchmark.json by
# default): the matrix (scripts/matrix.sh) serves one federation per shape set, one at a time, on the same ports.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="adfreiburg/qlever@sha256:3d3959f9cd97ca70a5b878ba647c4671a059597db2472bc1850f3ada99124bf5"
BUILD="${BUILD:-$HERE/build}"
DATA="$BUILD/data"
INDEX="$BUILD/qlever"
CONFIG="${CONFIG:-$HERE/build/endpoints-config.json}"

datasets() { python3 -c 'import json,sys; c=json.load(open(sys.argv[1])); [print(i, c["endpoint_base_port"]+i, d["name"]) for i, d in enumerate(c["datasets"])]' "$CONFIG"; }

up() {
  datasets | while read -r _ port name; do
    dir="$INDEX/$name"
    mkdir -p "$dir"
    if [ ! -f "$dir/$name.index.spo" ] || [ "$DATA/$name.nt" -nt "$dir/$name.index.spo" ]; then
      rm -f "$dir"/"$name".*
      cp "$DATA/$name.nt" "$dir/$name.nt"
      docker run --rm -u "$(id -u):$(id -g)" -v "$dir:/data" -w /data --entrypoint qlever-index "$IMAGE" \
        -i "$name" -f "$name.nt" -F nt -m 1G -p false >"$dir/index.log" 2>&1
    fi
    docker rm -f "controlled-$name" >/dev/null 2>&1 || true
    docker run -d --name "controlled-$name" -u "$(id -u):$(id -g)" -v "$dir:/data" -w /data -p "$port:$port" \
      --entrypoint qlever-server "$IMAGE" -i "$name" -p "$port" -m 4G -c 0B -k 0 -s 60s >/dev/null
  done
  datasets | while read -r _ port name; do
    for _ in $(seq 60); do
      if curl -sf "http://localhost:$port/sparql" --data-urlencode 'query=ASK { ?s ?p ?o }' -H 'Accept: application/sparql-results+json' >/dev/null; then
        echo "$name http://localhost:$port/sparql"
        continue 2
      fi
      sleep 1
    done
    echo "$name did not start, see: docker logs controlled-$name" >&2
    exit 1
  done
}

down() {
  datasets | while read -r _ _ name; do docker rm -f "controlled-$name" >/dev/null 2>&1 || true; done
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  *) echo "usage: $0 up|down" >&2; exit 2 ;;
esac
