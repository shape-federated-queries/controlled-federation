"""The controlled federation: generate it, compute the ground truth of its queries, run the engines and report."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from minibench.queries import ground_truth, union_store

from .askstars import asks
from .askstars import select as select_by_asks
from .charsets import characteristic_sets, select
from .generate import Config, endpoints, generate

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parent
CONFIG = ROOT / "config" / "federation.json"
BUILD = ROOT / "build"
QUERIES = ROOT / "queries"
FEDBENCH = Path(
    os.environ.get("FEDBENCH", WORKSPACE / "shape-federation-experiments" / "large_rdf_bench_setup" / "runner")
)
COMUNICA = Path(os.environ.get("COMUNICA", WORKSPACE / "coding" / "comunica"))
ENGINES = ["stock", "fedup", "sass-s1", "sass-s12", "sass"]


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def command_generate(config: Config) -> int:
    for endpoint in generate(config, BUILD):
        print(f"{endpoint.name} {endpoint.convention} ages {endpoint.ages[0]}-{endpoint.ages[1]} {endpoint.url}")
    return 0


def command_truth(config: Config) -> int:
    urls = {endpoint.name: endpoint.url for endpoint in endpoints(config)}
    store = union_store({name: (BUILD / "data" / f"{name}.nt").read_text() for name in urls}, urls)
    for path in sorted(QUERIES.glob("*.sparql")):
        truth = ground_truth(path.read_text(), store)
        _write_json(
            BUILD / "ground_truth" / f"{path.stem}.json", {"query": path.stem, "endpoints": urls} | asdict(truth)
        )
        relevant = sorted({source for sources in truth.relevant_sources.values() for source in sources})
        print(f"{path.stem}: {len(truth.answers)} answers, relevant endpoints {len(relevant)}")
    return 0


def _fedbench(*args: str) -> int:
    return subprocess.run(["node", str(FEDBENCH / "lib" / "cli.ts"), *args], check=False).returncode


def command_run(config: Config, repetitions: int, timeout: int) -> int:
    endpoints_file = BUILD / "results" / "endpoints.json"
    _write_json(endpoints_file, [endpoint.url for endpoint in endpoints(config)])
    summaries = BUILD / "summaries"
    return _fedbench(
        "run",
        "--comunica",
        str(COMUNICA),
        "--endpoints",
        str(endpoints_file),
        "--queries",
        str(QUERIES),
        "--out",
        str(BUILD / "results"),
        "--engines",
        ",".join(ENGINES),
        "--fedup-summary",
        str(summaries / "fedup-h0.nq"),
        "--shape-index",
        str(summaries / "shape-index" / "shape-index-reach.ttl"),
        "--shape-index-noask",
        str(summaries / "shape-index" / "shape-index.ttl"),
        "--repetitions",
        str(repetitions),
        "--timeout",
        str(timeout),
        "--trace",
    )


def command_report(out: Path) -> int:
    return _fedbench(
        "report",
        "--results",
        str(BUILD / "results"),
        "--queries",
        str(QUERIES),
        "--expected",
        str(BUILD / "ground_truth"),
        "--out",
        str(out),
    )


def command_charsets(config: Config, out: Path) -> int:
    """The selection by characteristic sets of every query: the endpoints of each triple pattern, and their pairs."""
    sets = {
        endpoint.name: characteristic_sets(BUILD / "data" / f"{endpoint.name}.nt") for endpoint in endpoints(config)
    }
    report = {}
    for path in sorted(QUERIES.glob("*.sparql")):
        selected = select(path.read_text(), sets)
        report[path.stem] = {
            "patterns": {str(i): e for i, e in selected.items()},
            "pairs": sum(map(len, selected.values())),
        }
        print(f"{path.stem}: {report[path.stem]['pairs']} pairs")
    _write_json(out, report)
    return 0


def _ask(endpoint: str, query: str) -> bool:
    """The answer of an endpoint to an ASK query."""
    body = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(endpoint, body, {"Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return bool(json.load(response)["boolean"])


def command_asks(config: Config, repetitions: int, out: Path) -> int:
    """The runtime selection by ASK queries on stars of every query: the endpoints of each triple pattern, their pairs,
    the ASK requests, and the wall-clock time of sending them all concurrently, as FedX does, over the repetitions."""
    urls = {endpoint.name: endpoint.url for endpoint in endpoints(config)}
    report = {}
    with ThreadPoolExecutor(max_workers=64) as pool:
        for path in sorted(QUERIES.glob("*.sparql")):
            query = path.read_text()
            requests = [(name, one.query) for one in asks(query) for name in urls]
            times: list[float] = []
            answers: dict[tuple[str, str], bool] = {}
            for _ in range(repetitions):
                start = time.perf_counter()
                found = list(pool.map(lambda request: _ask(urls[request[0]], request[1]), requests))
                times.append((time.perf_counter() - start) * 1000)
                run = dict(zip(requests, found, strict=True))
                if answers and run != answers:
                    raise RuntimeError(f"{path.stem}: the endpoints changed their ASK answers between runs")
                answers = run
            selection = select_by_asks(query, list(urls), lambda name, one: answers[(name, one)])
            report[path.stem] = {
                "patterns": {str(i): e for i, e in selection.patterns.items()},
                "pairs": selection.pairs,
                "requests": selection.requests,
                "timesMs": times,
                "medianMs": statistics.median(times),
            }
            print(
                f"{path.stem}: {selection.pairs} pairs, {selection.requests} requests, {statistics.median(times):.1f} ms"
            )
    _write_json(out, report)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="controlled", description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help="write the shapes, targets and data, validated against the shapes")
    commands.add_parser("truth", help="compute the answers and relevant sources of every query")
    run = commands.add_parser("run", help="run every query with every engine over the endpoints")
    run.add_argument("--repetitions", type=int, default=10)
    run.add_argument("--timeout", type=int, default=120)
    report = commands.add_parser("report", help="check the answers against the ground truth")
    report.add_argument("--out", type=Path, default=ROOT / "report" / "report.json")
    charsets = commands.add_parser("charsets", help="select the sources of every query by characteristic sets")
    charsets.add_argument("--out", type=Path, default=ROOT / "report" / "charsets.json")
    ask = commands.add_parser("asks", help="select the sources of every query by ASK queries on stars")
    ask.add_argument("--repetitions", type=int, default=10)
    ask.add_argument("--out", type=Path, default=ROOT / "report" / "asks.json")
    arguments = parser.parse_args(argv)
    config = Config.load(arguments.config)
    if arguments.command == "generate":
        return command_generate(config)
    if arguments.command == "truth":
        return command_truth(config)
    if arguments.command == "run":
        return command_run(config, arguments.repetitions, arguments.timeout)
    if arguments.command == "asks":
        return command_asks(config, arguments.repetitions, arguments.out)
    if arguments.command == "charsets":
        return command_charsets(config, arguments.out)
    return command_report(arguments.out)


if __name__ == "__main__":
    raise SystemExit(main())
