"""The controlled federation: generate it, compute the ground truth of its queries, run the engines and report."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path

from minibench.queries import ground_truth, union_store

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
    arguments = parser.parse_args(argv)
    config = Config.load(arguments.config)
    if arguments.command == "generate":
        return command_generate(config)
    if arguments.command == "truth":
        return command_truth(config)
    if arguments.command == "run":
        return command_run(config, arguments.repetitions, arguments.timeout)
    if arguments.command == "charsets":
        return command_charsets(config, arguments.out)
    return command_report(arguments.out)


if __name__ == "__main__":
    raise SystemExit(main())
