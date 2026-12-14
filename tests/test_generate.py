from pathlib import Path

from controlled.generate import Config, data, endpoints, shex, violations

CONFIG = Config.load(Path(__file__).resolve().parents[1] / "config" / "federation.json")


def test_endpoints_are_conventions_times_age_groups() -> None:
    federation = endpoints(CONFIG)
    assert [(e.name, e.convention, e.ages, e.port) for e in federation[:2]] == [
        ("e01", "either", (0, 17), 8951),
        ("e02", "either", (18, 29), 8952),
    ]
    assert [(e.name, e.convention, e.ages, e.port) for e in federation[-1:]] == [("e12", "both", (75, 120), 8962)]
    assert len(federation) == 12


def test_shape_of_an_either_endpoint() -> None:
    assert shex(endpoints(CONFIG)[0]) == (
        "PREFIX foaf: <http://xmlns.com/foaf/0.1/>\nPREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n\n"
        "<http://example.org/shapes/e01/User> [<http://e01.social.example/user/>~] AND CLOSED {\n"
        "  <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> [<http://example.org/vocab#User>] ;\n"
        "  ( foaf:name xsd:string | foaf:givenName xsd:string ; foaf:familyName xsd:string ) ;\n"
        "  foaf:age xsd:integer MININCLUSIVE 0 MAXINCLUSIVE 17 ;\n"
        "  foaf:knows IRI {1,3}\n"
        "}\n"
    )


def test_data_is_deterministic_and_conforms() -> None:
    federation = endpoints(CONFIG)
    first = data(federation[0], federation, CONFIG)
    assert first == data(federation[0], federation, CONFIG)
    assert violations(federation[0], shex(federation[0]), first, CONFIG.users_per_endpoint) == []


def test_validation_rejects_both_names_in_an_either_endpoint() -> None:
    federation = endpoints(CONFIG)
    endpoint = federation[0]
    planted = data(endpoint, federation, CONFIG) + (
        f'<{endpoint.user(0)}> <http://xmlns.com/foaf/0.1/name> "X"^^<http://www.w3.org/2001/XMLSchema#string> .\n'
        f'<{endpoint.user(0)}> <http://xmlns.com/foaf/0.1/givenName> "X"^^<http://www.w3.org/2001/XMLSchema#string> .\n'
        f'<{endpoint.user(0)}> <http://xmlns.com/foaf/0.1/familyName> "X"^^<http://www.w3.org/2001/XMLSchema#string> .\n'
    )
    assert violations(endpoint, shex(endpoint), planted, CONFIG.users_per_endpoint) == [endpoint.user(0)]


def test_validation_rejects_an_age_outside_the_group() -> None:
    federation = endpoints(CONFIG)
    endpoint = federation[0]
    lines = [
        line
        for line in data(endpoint, federation, CONFIG).splitlines()
        if not (line.startswith(f"<{endpoint.user(1)}> ") and "/age>" in line)
    ]
    planted = "\n".join(lines) + (
        f'\n<{endpoint.user(1)}> <http://xmlns.com/foaf/0.1/age> "40"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
    )
    assert violations(endpoint, shex(endpoint), planted, CONFIG.users_per_endpoint) == [endpoint.user(1)]
