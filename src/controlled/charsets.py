"""A source selection by characteristic sets, as in Odyssey, on the controlled federation: the comparison that tells
which pruning of SASS a custom summary of the predicate combinations would also give.

The characteristic set of a subject in an endpoint is the set of its predicates. A query is decomposed into stars,
the mandatory triple patterns of a subject variable, and an endpoint is selected for every triple pattern of a star
when one of its characteristic sets contains the predicates of the star. An optional triple pattern is selected at
every endpoint that has its predicate, since its absence never removes an answer. Filters are ignored, as
characteristic sets record no values.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from rdflib import Graph, URIRef, Variable
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parserutils import CompValue

Pattern = tuple[object, object, object]


def characteristic_sets(path: Path) -> set[frozenset[str]]:
    """The characteristic sets of the subjects of an N-Triples file."""
    graph = Graph()
    graph.parse(path, format="nt")
    predicates: dict[object, set[str]] = defaultdict(set)
    for subject, predicate, _ in graph:
        predicates[subject].add(str(predicate))
    return {frozenset(found) for found in predicates.values()}


def patterns(query: str) -> list[tuple[Pattern, bool]]:
    """The triple patterns of a query in depth-first order, each with whether it is mandatory."""
    found: list[tuple[Pattern, bool]] = []

    def visit(node: object, mandatory: bool) -> None:
        if not isinstance(node, CompValue):
            return
        if node.name == "BGP":
            found.extend((triple, mandatory) for triple in node["triples"])
            return
        if node.name == "LeftJoin":
            visit(node["p1"], mandatory)
            visit(node["p2"], False)
            return
        for key in ("p", "p1", "p2"):
            if key in node:
                visit(node[key], mandatory)

    visit(prepareQuery(query).algebra, True)
    return found


def select(query: str, sets: dict[str, set[frozenset[str]]]) -> dict[int, list[str]]:
    """The endpoints selected for each triple pattern, by its index."""
    found = patterns(query)
    stars: dict[object, set[str]] = defaultdict(set)
    for (subject, predicate, _), mandatory in found:
        if mandatory and isinstance(subject, Variable) and isinstance(predicate, URIRef):
            stars[subject].add(str(predicate))
    selected: dict[int, list[str]] = {}
    for index, ((subject, predicate, _), mandatory) in enumerate(found):
        if mandatory:
            needed = stars[subject]
            selected[index] = sorted(e for e, cs in sets.items() if any(needed <= one for one in cs))
        else:
            selected[index] = sorted(e for e, cs in sets.items() if any(str(predicate) in one for one in cs))
    return selected


def pairs(query: str, sets: dict[str, set[frozenset[str]]]) -> int:
    """The number of (pattern, source) pairs that the selection keeps."""
    return sum(len(endpoints) for endpoints in select(query, sets).values())
