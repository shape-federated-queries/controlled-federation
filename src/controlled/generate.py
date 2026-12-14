"""The controlled federation: one endpoint per naming convention and age group, each described by a hand-written,
closed ShEx shape that the generated data conforms to.

- A convention `either` endpoint records, for each user, a full name OR a given and a family name, which its shape
  states with a `OneOf`, so that no user of the endpoint has both kinds of name.
- A convention `both` endpoint records the three names for every user, in a shape with a single alternative.
- Every endpoint holds the users of one age group, which its shape states with `MININCLUSIVE` and `MAXINCLUSIVE`.
- Every user knows 1 to 3 users drawn uniformly from the whole federation, so the endpoints are linked.

Every endpoint has its own authority, so a summary of authorities and predicates, such as that of FedUP, describes
all endpoints alike, while the shapes tell them apart by the combinations of names and by the ages.
Every random choice comes from a `random.Random` seeded with the seed and the name of what it draws."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from pyrudof import RDFFormat, ReaderMode, Rudof, RudofConfig, ShExFormat

FOAF = "http://xmlns.com/foaf/0.1/"
XSD = "http://www.w3.org/2001/XMLSchema#"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
USER_CLASS = "http://example.org/vocab#User"

GIVEN_NAMES = [
    "Ada",
    "Alan",
    "Barbara",
    "Claude",
    "Donald",
    "Edsger",
    "Frances",
    "Grace",
    "John",
    "Katherine",
    "Leslie",
    "Margaret",
    "Niklaus",
    "Radia",
    "Shafi",
    "Tim",
    "Tony",
    "Vint",
    "Yoshua",
    "Zoe",
]
FAMILY_NAMES = [
    "Allen",
    "Babbage",
    "Berners-Lee",
    "Cerf",
    "Dijkstra",
    "Goldwasser",
    "Hamilton",
    "Hoare",
    "Hopper",
    "Johnson",
    "Knuth",
    "Lamport",
    "Liskov",
    "Lovelace",
    "McCarthy",
    "Perlman",
    "Shannon",
    "Turing",
    "Wirth",
    "Bengio",
]


@dataclass(frozen=True)
class Config:
    seed: int
    users_per_endpoint: int
    endpoint_base_port: int
    knows_min: int
    knows_max: int
    age_groups: list[tuple[int, int]]
    conventions: list[str]

    @staticmethod
    def load(path: Path) -> Config:
        raw = json.loads(path.read_text())
        return Config(
            seed=raw["seed"],
            users_per_endpoint=raw["users_per_endpoint"],
            endpoint_base_port=raw["endpoint_base_port"],
            knows_min=raw["knows"]["min"],
            knows_max=raw["knows"]["max"],
            age_groups=[(low, high) for low, high in raw["age_groups"]],
            conventions=raw["conventions"],
        )


@dataclass(frozen=True)
class Endpoint:
    name: str
    convention: str
    ages: tuple[int, int]
    port: int

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}/sparql"

    @property
    def stem(self) -> str:
        return f"http://{self.name}.social.example/user/"

    @property
    def shape(self) -> str:
        return f"http://example.org/shapes/{self.name}/User"

    def user(self, i: int) -> str:
        return f"{self.stem}{i}"


def endpoints(config: Config) -> list[Endpoint]:
    """The endpoints, conventions outermost, numbered from e01."""
    found: list[Endpoint] = []
    for convention in config.conventions:
        for ages in config.age_groups:
            index = len(found)
            found.append(Endpoint(f"e{index + 1:02d}", convention, ages, config.endpoint_base_port + index))
    return found


def shex(endpoint: Endpoint) -> str:
    """The hand-written shape of an endpoint, in ShExC."""
    low, high = endpoint.ages
    if endpoint.convention == "either":
        names = "( foaf:name xsd:string | foaf:givenName xsd:string ; foaf:familyName xsd:string )"
    else:
        names = "foaf:name xsd:string ; foaf:givenName xsd:string ; foaf:familyName xsd:string"
    return (
        f"PREFIX foaf: <{FOAF}>\nPREFIX xsd: <{XSD}>\n\n"
        f"<{endpoint.shape}> [<{endpoint.stem}>~] AND CLOSED {{\n"
        f"  <{RDF_TYPE}> [<{USER_CLASS}>] ;\n"
        f"  {names} ;\n"
        f"  foaf:age xsd:integer MININCLUSIVE {low} MAXINCLUSIVE {high} ;\n"
        f"  foaf:knows IRI {{1,3}}\n"
        f"}}\n"
    )


def targets(endpoint: Endpoint) -> dict[str, object]:
    """The target of the shape, as the shape generator writes it: the subjects of the endpoint's authority."""
    authority = endpoint.stem.removesuffix("/user/")
    selector = (
        "SELECT ?s WHERE { { SELECT DISTINCT ?s WHERE { ?s ?p ?o FILTER(isIRI(?s)) } } "
        'FILTER(REPLACE(STR(?s), "^([^:/?#]+:(//[^/?#]*)?).*$", "$1") = "' + authority + '") }'
    )
    return {"family": "authority", "targets": [{"label": endpoint.shape, "selector": selector}]}


def _literal(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + f'"^^<{XSD}string>'


def data(endpoint: Endpoint, federation: list[Endpoint], config: Config) -> str:
    """The N-Triples of an endpoint, sorted."""
    rng = random.Random(f"{config.seed}:{endpoint.name}")
    lines = []
    for i in range(config.users_per_endpoint):
        user = f"<{endpoint.user(i)}>"
        given, family = rng.choice(GIVEN_NAMES), rng.choice(FAMILY_NAMES)
        lines.append(f"{user} <{RDF_TYPE}> <{USER_CLASS}> .")
        full = endpoint.convention == "both" or rng.random() < 0.5
        split = endpoint.convention == "both" or not full
        if full:
            lines.append(f"{user} <{FOAF}name> {_literal(f'{given} {family}')} .")
        if split:
            lines.append(f"{user} <{FOAF}givenName> {_literal(given)} .")
            lines.append(f"{user} <{FOAF}familyName> {_literal(family)} .")
        lines.append(f'{user} <{FOAF}age> "{rng.randint(*endpoint.ages)}"^^<{XSD}integer> .')
        friends: set[str] = set()
        for _ in range(rng.randint(config.knows_min, config.knows_max)):
            other = rng.choice(federation)
            friends.add(other.user(rng.randrange(config.users_per_endpoint)))
        lines.extend(f"{user} <{FOAF}knows> <{friend}> ." for friend in sorted(friends))
    return "\n".join(sorted(lines)) + "\n"


def violations(endpoint: Endpoint, shapes: str, ntriples: str, users: int) -> list[str]:
    """The users of the endpoint that rudof finds not conforming to its shape (none expected)."""
    rudof = Rudof(RudofConfig())
    rudof.read_shex(shapes, format=ShExFormat.ShExC, reader_mode=ReaderMode.Strict)
    rudof.read_data(ntriples, format=RDFFormat.NTriples, reader_mode=ReaderMode.Strict)
    rudof.read_shapemap(",".join(f"<{endpoint.user(i)}>@<{endpoint.shape}>" for i in range(users)))
    report = rudof.validate_shex()
    if len(list(report)) != users:
        raise ValueError(f"{endpoint.name}: rudof reported {len(list(report))} results for {users} users")
    return sorted(str(entry.node) for entry in report.violations)


def generate(config: Config, out: Path) -> list[Endpoint]:
    """Writes shapes/, targets/, data/ and federation.json under `out`; raises if a user does not conform."""
    federation = endpoints(config)
    for folder in ("shapes", "targets", "data"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    datasets = []
    for endpoint in federation:
        shapes, ntriples = shex(endpoint), data(endpoint, federation, config)
        bad = violations(endpoint, shapes, ntriples, config.users_per_endpoint)
        if bad:
            raise ValueError(f"{endpoint.name}: {len(bad)} users do not conform, first {bad[0]}")
        (out / "shapes" / f"{endpoint.name}.shex").write_text(shapes)
        (out / "targets" / f"{endpoint.name}.targets.json").write_text(json.dumps(targets(endpoint), indent=2) + "\n")
        (out / "data" / f"{endpoint.name}.nt").write_text(ntriples)
        datasets.append(
            {
                "name": endpoint.name,
                "endpoint": endpoint.url,
                "shex": f"shapes/{endpoint.name}.shex",
                "targets": f"targets/{endpoint.name}.targets.json",
                "data": f"data/{endpoint.name}.nt",
            }
        )
    (out / "federation.json").write_text(json.dumps({"datasets": datasets}, indent=2) + "\n")
    return federation
