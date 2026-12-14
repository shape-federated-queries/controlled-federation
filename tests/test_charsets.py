"""The selection by characteristic sets on the controlled federation."""

import json
from pathlib import Path

from controlled.charsets import pairs, select

FOAF = "http://xmlns.com/foaf/0.1/"
SETS = {
    "either": {frozenset({FOAF + "name", FOAF + "knows"}), frozenset({FOAF + "givenName", FOAF + "familyName"})},
    "both": {frozenset({FOAF + "name", FOAF + "givenName", FOAF + "familyName", FOAF + "knows"})},
}
PREFIX = f"PREFIX foaf: <{FOAF}>\n"


def test_a_star_needs_one_characteristic_set_with_all_its_predicates() -> None:
    query = PREFIX + "SELECT * WHERE { ?u foaf:name ?n . ?u foaf:givenName ?g }"
    assert select(query, SETS) == {0: ["both"], 1: ["both"]}


def test_each_star_is_selected_on_its_own() -> None:
    query = PREFIX + "SELECT * WHERE { ?u foaf:name ?n . ?u foaf:knows ?v . ?v foaf:givenName ?g }"
    assert select(query, SETS) == {0: ["both", "either"], 1: ["both", "either"], 2: ["both", "either"]}


def test_an_optional_pattern_keeps_every_endpoint_with_its_predicate() -> None:
    query = PREFIX + "SELECT * WHERE { ?u foaf:name ?n OPTIONAL { ?u foaf:familyName ?f } }"
    assert select(query, SETS) == {0: ["both", "either"], 1: ["both", "either"]}
    assert pairs(query, SETS) == 4


def test_the_controlled_federation() -> None:
    report = json.loads((Path(__file__).parents[1] / "report" / "charsets.json").read_text())
    assert {query: entry["pairs"] for query, entry in report.items()} == {
        "Q1": 18,
        "Q2": 12,
        "Q3": 18,
        "Q4": 36,
        "Q5": 36,
        "Q6": 24,
        "Q7": 12,
    }
