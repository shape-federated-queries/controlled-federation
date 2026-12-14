# Controlled federation for shape-aware source selection

A small federation of 12 SPARQL endpoints whose **hand-written** shapes use what automatically extracted shapes do
not: alternatives (`OneOf`) and value ranges (`MININCLUSIVE`, `MAXINCLUSIVE`). It measures the second and third
stages of SASS, which the LargeRDFBench and FedShop shapes extracted by sheXer never exercise, against FedUP in the
same engine.

## The federation (`src/controlled/generate.py`, `config/federation.json`)

Each endpoint holds 100 users of one **age group** and one **naming convention**:

| Endpoints | Convention | Shape |
|-----------|------------|-------|
| e01–e06 | `either` | a user has a `foaf:name` **or** a `foaf:givenName` and a `foaf:familyName` (`OneOf`) |
| e07–e12 | `both` | a user has the three names (one alternative) |

The age groups are 0–17, 18–29, 30–44, 45–59, 60–74 and 75–120, in that order within each convention (e01 and e07
hold the minors, e06 and e12 the users aged 75 or more). The shape of an endpoint states its age group with
`foaf:age xsd:integer MININCLUSIVE <low> MAXINCLUSIVE <high>`. Every user is of type `ex:User` and knows 1 to 3
users drawn uniformly from the whole federation, so the endpoints are linked. Every endpoint has its own authority
(`http://eNN.social.example/`), which is the shape's IRI stem `C_E` and its target.

A summary of authorities and predicates, such as FedUP's, describes the 12 endpoints alike: each has the same
predicates and links to every other. The shapes tell them apart by the combinations of names and by the ages.

The data is correct by construction and validated: rudof (pyrudof 0.3.40) checks every user against the closed shape
of its endpoint (`controlled generate` fails if one does not conform). Every random choice comes from a
`random.Random` seeded with the seed and the endpoint name, so two runs produce byte-identical data.

## Queries (`queries/`)

| Query | Exercises | What it asks |
|-------|-----------|--------------|
| Q1 | alternatives | users with a full name and a given and family name, which only the `both` endpoints hold |
| Q2 | values | users aged 65 or more, which only the two oldest age groups hold |
| Q3 | alternatives, values | minors with a full name and a given name, which only e07 holds |
| Q4 | values, join | minors who know someone aged 75 or more |
| Q5 | alternatives, join | the given names of the acquaintances that also have a full name |
| Q6 | control, OPTIONAL | users with a full name and their optional given name: no endpoint may be pruned |
| Q7 | control | a filter every age satisfies: no endpoint may be pruned |

The ground truth (`build/ground_truth/<query>.json`) holds the answers over the union of the endpoints and, for each
triple pattern, its relevant sources, computed with the ground-truth code of the mini LargeRDFBench
(`minibench.queries`).

## Pipeline

```sh
uv sync
uv run controlled generate   # build/{shapes,targets,data}/, build/federation.json, validated with rudof
uv run controlled truth      # build/ground_truth/
scripts/endpoints.sh up      # one QLever per endpoint, ports 8951-8962 (scripts/endpoints.sh down)
scripts/summaries.sh         # FedUP summary, shape index and its ASK reach, against the endpoints
uv run controlled run        # every engine, 10 repetitions, 120 s timeout, with fedbench
uv run controlled report     # report/report.json, answers checked against the ground truth
```

The engines are those of the wall: Comunica (`stock`), FedUP (`fedup`), and SASS after its first stage
(`sass-s1`), after its first two stages (`sass-s12`) and complete (`sass`), all with the ASK reach.
`result-analysis` reads `report/report.json`, `build/results/run.json` and `build/ground_truth/` (`make extract`)
and writes the table of the paper (`artifacts/table_controlled.*`).

## Provenance

- Comunica fork, `sass` branch, commit `bfed7c8`, with the `shex-to-summary` submodule at `245c9ca` (the run records
  `+uncommitted changes` because the submodule pointer is ahead of the commit).
- fedbench at `0337e26`, Node.js 24.17.0, QLever image pinned by digest in `scripts/endpoints.sh`.
- Run on a laptop (Intel, 16 GB), endpoints and engines on the same machine; the times are therefore only compared
  between engines of the same run, and the selection counters (pairs, assignments) are deterministic.
