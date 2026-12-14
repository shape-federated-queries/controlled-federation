"""A runtime source selection by ASK queries on stars with their filters, on the controlled federation: the comparison
that tells which pruning of SASS a selection without any summary would also give, and at which cost in requests.

A query is decomposed into stars, the mandatory triple patterns of a subject, and every endpoint is asked whether it
has a solution to the star together with the conjuncts of the filters whose variables the star binds. The endpoints
that answer true are selected for every triple pattern of the star. An optional triple pattern is asked alone, as in
FedX, since its absence never removes an answer. The filters are the top-level conjunctions of the FILTER clauses of
the query, which is all that the queries of the controlled federation use.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from rdflib import Variable

from .charsets import Pattern, patterns

_FILTER = re.compile(r"FILTER\s*\(")
_VARIABLE = re.compile(r"[?$](\w+)")


def _balanced(text: str, start: int) -> int:
    """The index of the parenthesis closing the one before `start`."""
    depth = 1
    for index in range(start, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    raise ValueError("unbalanced parentheses in a FILTER")


def conjuncts(query: str) -> list[str]:
    """The top-level conjuncts of the FILTER clauses of a query, in order."""
    found = []
    for match in _FILTER.finditer(query):
        body = query[match.end() : _balanced(query, match.end())]
        depth, last = 0, 0
        for index, char in enumerate(body):
            depth += {"(": 1, ")": -1}.get(char, 0)
            if depth == 0 and body.startswith("&&", index):
                found.append(body[last:index].strip())
                last = index + 2
        found.append(body[last:].strip())
    return found


def prefixes(query: str) -> str:
    """The PREFIX declarations of a query."""
    return "".join(line + "\n" for line in query.splitlines() if line.strip().upper().startswith("PREFIX"))


@dataclass(frozen=True)
class Ask:
    """An ASK query and the indexes of the triple patterns that its endpoints are selected for."""

    patterns: tuple[int, ...]
    query: str


def _term(term: object) -> str:
    return term.n3()  # type: ignore[attr-defined, no-any-return]


def asks(query: str) -> list[Ask]:
    """The ASK queries of a query: one per star, with the conjuncts it binds, and one per optional triple pattern."""
    found = patterns(query)
    declared = prefixes(query)
    filters = conjuncts(query)
    stars: dict[object, list[int]] = {}
    result = []
    for index, ((subject, _, _), mandatory) in enumerate(found):
        if mandatory:
            stars.setdefault(subject, []).append(index)
    for indexes in stars.values():
        triples = [found[i][0] for i in indexes]
        bound = {str(term) for triple in triples for term in triple if isinstance(term, Variable)}
        kept = [c for c in filters if set(_VARIABLE.findall(c)) <= bound]
        body = " ".join(f"{_triple(t)} ." for t in triples) + "".join(f" FILTER({c})" for c in kept)
        result.append(Ask(tuple(indexes), f"{declared}ASK {{ {body} }}"))
    for index, (triple, mandatory) in enumerate(found):
        if not mandatory:
            result.append(Ask((index,), f"{declared}ASK {{ {_triple(triple)} . }}"))
    return result


def _triple(triple: Pattern) -> str:
    return " ".join(_term(term) for term in triple)


@dataclass(frozen=True)
class Selection:
    """The endpoints selected for each triple pattern, by its index, and the number of ASK requests sent."""

    patterns: dict[int, list[str]]
    requests: int

    @property
    def pairs(self) -> int:
        """The number of (pattern, source) pairs that the selection keeps."""
        return sum(len(endpoints) for endpoints in self.patterns.values())


def select(query: str, endpoints: list[str], ask: Callable[[str, str], bool]) -> Selection:
    """Select the endpoints of every triple pattern, `ask(endpoint, query)` answering an ASK query."""
    selected: dict[int, list[str]] = {}
    requests = 0
    for one in asks(query):
        answering = sorted(e for e in endpoints if ask(e, one.query))
        requests += len(endpoints)
        for index in one.patterns:
            selected[index] = answering
    return Selection(dict(sorted(selected.items())), requests)
