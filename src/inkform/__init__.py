"""inkform — ink formulation core.

Layering (see docs/ARCHITECTURE.md):
    model   -> data (materials, formulas, rules, validation result)
    engine  -> deterministic calculation + validation (never imports AI)
    gate    -> verdict, state machine, publish gate, audit
    profiles-> D x G tiers

Hard rule: AI never writes a verdict. Judgment comes from rules and arithmetic.
"""

__version__ = "0.1.0"
