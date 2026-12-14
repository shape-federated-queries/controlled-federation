"""The runtime selection by ASK queries on stars with their filters."""

import pytest

from controlled.askstars import asks, conjuncts, select

FOAF = "http://xmlns.com/foaf/0.1/"
PREFIX = f"PREFIX foaf: <{FOAF}>\n"


def test_filters_split_into_their_top_level_conjuncts() -> None:
    query = "SELECT * WHERE { ?u <p> ?a . FILTER(?a < 18 && (?b >= 75 || ?b < 0)) FILTER(?c = 1) }"
    assert conjuncts(query) == ["?a < 18", "(?b >= 75 || ?b < 0)", "?c = 1"]


def test_an_unbalanced_filter_is_rejected() -> None:
    with pytest.raises(ValueError, match="unbalanced"):
        conjuncts("SELECT * WHERE { FILTER(?a < (1 }")


def test_each_star_is_asked_with_the_conjuncts_it_binds() -> None:
    # rdflib orders the triple patterns of a basic graph pattern, and the indexes follow its order.
    query = PREFIX + (
        "SELECT * WHERE { ?u foaf:age ?a . ?u foaf:knows ?v . ?v foaf:age ?b . FILTER(?a < 18 && ?b >= 75) }"
    )
    found = asks(query)
    assert [one.patterns for one in found] == [(0, 1), (2,)]
    assert found[0].query == PREFIX + (f"ASK {{ ?u <{FOAF}knows> ?v . ?u <{FOAF}age> ?a . FILTER(?a < 18) }}")
    assert found[1].query == PREFIX + f"ASK {{ ?v <{FOAF}age> ?b . FILTER(?b >= 75) }}"


def test_an_optional_pattern_is_asked_alone() -> None:
    query = PREFIX + "SELECT * WHERE { ?u foaf:name ?n OPTIONAL { ?u foaf:givenName ?g } }"
    found = asks(query)
    assert [one.patterns for one in found] == [(0,), (1,)]
    assert found[0].query == PREFIX + f"ASK {{ ?u <{FOAF}name> ?n . }}"
    assert found[1].query == PREFIX + f"ASK {{ ?u <{FOAF}givenName> ?g . }}"


def test_the_endpoints_answering_true_are_selected_for_the_whole_star() -> None:
    query = PREFIX + (
        "SELECT * WHERE { ?u foaf:age ?a . ?u foaf:knows ?v . ?v foaf:age ?b . FILTER(?a < 18 && ?b >= 75) }"
    )
    true = {("e1", "?a < 18"), ("e3", "?b >= 75"), ("e2", "?b >= 75")}

    def ask(endpoint: str, ask_query: str) -> bool:
        return any(endpoint == e and condition in ask_query for e, condition in true)

    selection = select(query, ["e1", "e2", "e3"], ask)
    assert selection.patterns == {0: ["e1"], 1: ["e1"], 2: ["e2", "e3"]}
    assert selection.requests == 6
    assert selection.pairs == 4
