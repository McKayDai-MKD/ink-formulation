# ink-formulation

A reference implementation of a coatings formulation tool: a calculation service, a headless
CMS to hold the raw-material catalogue and the formulas, and a container layout that wires them
together.

[![CI](https://github.com/McKayDai-MKD/ink-formulation/actions/workflows/ci.yml/badge.svg)](https://github.com/McKayDai-MKD/ink-formulation/actions/workflows/ci.yml)

The interesting part is the calculator — [calc-service](calc-service/), where VOC is computed
per litre rather than per kilogram, and where asking for a VOC target below the resin's own
floor gets an honest answer instead of a bad one.

```
calc-service/   the calculation engine and its HTTP API (Python, 15 tests)
infra/          docker compose: nginx + calculator + Strapi + MySQL + Redis
```

## How it fits together

```mermaid
flowchart LR
    A["POST /calc-formula<br/>lines: code + parts"] --> B["Formula.from_dict<br/>rejects unknown codes and duplicates"]
    B --> C["calculate<br/>solids · density · VOC · cost"]
    C --> D["validate<br/>Limits → blocker / warning"]
    C --> E["solvent_reduction_to_target<br/>closed form + floor check"]
    D --> F["verdict + findings"]
    E --> G["remove_parts ... or null"]
    H["data/materials.json<br/>11 materials"] -.-> B
    H -.-> C
```

Everything derived is computed in one pass and never stored, so the numbers in a response
can't drift from the inputs they came from.

`solvent_reduction_to_target` is the one worth reading: it solves `1000·(a+s)/(b+s/ρs) = target`
for the remaining solvent mass `s`, and if the root falls below zero it returns `null` with the
floor it can't cross instead of a number that doesn't work.

## What this is, and what it isn't

**It is** a working calculation core with a tested constraint model, plus the skeleton of a
larger system around it.

**It isn't** an AI that invents formulas. Formulation is a bench science: the solvent/resin/
additive interactions are non-linear, the performance targets conflict with each other by
design, and the regulatory limits vary by market and year. What software can usefully do is
compute quickly, check constraints before a batch is made, and keep the history straight.

The CMS half of this repository was scaffolded and never put into service. It's here because
the shape is worth showing — a catalogue in the CMS, arithmetic in a service, the two talking
over a thin API.

## Run the calculator only

```bash
cd calc-service
pip install -r requirements.txt
python app.py          # http://localhost:5000
pytest                 # 15 tests, all of them checking arithmetic by hand
```

## Run the whole thing

```bash
cd infra
cp .env.example .env   # fill in the values
docker compose up --build
```

See [infra/README.md](infra/README.md) for what the containers do and why the compose file
insists on real secrets.

## License

MIT.
