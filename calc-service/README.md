# calc-engine — ink formulation calculator

A small HTTP service that answers the three questions a coatings formulator actually asks:

1. **What does this formula come out to?** — solids, density, VOC, cost, from parts-by-weight.
2. **Will it pass?** — VOC limits, cost ceilings, minimum solids, restricted materials.
3. **How much solvent do I strip to hit the VOC target — and is it even possible?**

No database, no model, no "AI-generated formula". Just arithmetic a formulator can check by
hand, plus the constraint checks that catch a bad batch before anyone makes it.

```bash
pip install -r requirements.txt
python app.py          # http://localhost:5000
pytest                 # 15 tests
```

---

## Why not just a spreadsheet

Because the three interesting calculations are the ones spreadsheets get wrong.

**VOC is per litre, not per kilogram.** Two formulas with the same solvent *weight fraction*
can differ by 150 g/L of VOC, purely because one uses a denser resin. You cannot compute
VOC without computing density first, and density is volume-weighted, not mass-weighted.

**Adding thinner does not lower VOC.** This is the one that catches people. In a solvent-borne
system, VOC in g/L converges to `density × 1000` as you add solvent — the numerator and
denominator grow together. Diluting a 700 g/L formula makes it *worse*, not better. Only water
(or another VOC-exempt diluent) moves it down.

**There is a floor you can't cross.** A resin supplied at 50% solids carries its own solvent.
Strip every drop of free solvent and VOC still sits at that resin's contribution. Below that,
the answer isn't "add more thinner" — it's "change resin", and the service says so.

## A worked example

Real output, not a mock-up — `python app.py` then two requests:

![calc-service answering two requests](../docs/calc.png)

The second response is the point. `"remove_parts": null` with a `floor_g_per_l` of 461 — the
calculator looked for the solvent mass that would hit 420 g/L, found the root was negative, and
said so instead of returning a number.


```jsonc
POST /calc-formula
{
  "name": "clear acrylic, solvent-rich",
  "lines": [
    {"code": "ACR50", "parts": 50},   // thermoplastic acrylic, 50% in xylene
    {"code": "XYL",   "parts": 50}
  ],
  "limits": {"voc_g_per_l": 420}
}
```

```jsonc
{
  "properties": {
    "solids_pct": 25.0,
    "density": 0.944,
    "voc_g_per_l": 707.9,
    "voc_pct": 75.0,
    "cost_per_kg": 14.65,
    "category_shares_pct": {"solvent": 50.0, "resin": 50.0, "pigment": 0.0, "additive": 0.0}
  },
  "verdict": "VOC 708 g/L exceeds the limit of 420 g/L",
  "findings": [{"rule": "voc_limit", "severity": "blocker", ...}]
}
```

Now ask what it takes to reach 500 g/L:

```jsonc
POST /reduce-solvent  {"name": "clear acrylic, solvent-rich", "lines": [...], "target_voc_g_per_l": 500}
```

```jsonc
{
  "current_g_per_l": 707.9,
  "floor_g_per_l": 520.0,
  "needed": true,
  "remove_parts": null,
  "note": "unreachable by removing free solvent — even at zero free solvent VOC stays at
           520 g/L, because the resin solution itself carries volatiles.
           Reformulate on a higher-solids resin.",
  "suggested_min_solids_pct": 35.4
}
```

That `null` is the whole point. A tool that had cheerfully answered "add 12 parts thinner"
would have sent someone into the lab to make a worse batch.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | liveness + catalogue size |
| `GET` | `/materials` | the raw-material catalogue |
| `POST` | `/calc-formula` | properties + constraint findings |
| `POST` | `/reduce-solvent` | solvent to strip, or why it's impossible |

Catalogue lives in `data/materials.json` — 11 materials, deliberately small. Swap it for yours;
the codes are what the request bodies reference.

## What's deliberately missing

**No optimisation solver.** "Given these five target properties, find me a formula" is a
research project, and every product that promised it disappointed. What works in practice is
narrower: compute fast, check constraints, and stop a bad batch early.

**No property prediction from structure.** No Hansen parameters, no glass transition estimates.
Those need measured data per resin, and without it any model is a plausible-looking guess.

**No experiment log.** A real deployment wants one — predicted vs measured, tracked over time,
so you learn when the model drifts. That's the next thing to build, and it belongs in the CMS
that sits in front of this service, not inside it.

## Status

The calculation core is real and tested. The CMS integration in `../infra` is a reference
deployment, not a product — it was scaffolded and never put into service.

MIT.
