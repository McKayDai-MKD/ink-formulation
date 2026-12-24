"""REST API surface (H-01/H-02): a thin, dependency-free dispatcher.

Endpoints (all JSON):
    GET  /api/materials                 list the catalogue
    GET  /api/materials/<code>          one material + its TDS
    GET  /api/rules                     the rule library as ruleset records
    POST /api/validate                  {formula, maturity?, coverage_threshold?, ruleset?} -> verdict
    GET  /api/ruleset/version           the ruleset version currently loaded
    POST /api/publish                   {verdict} -> allowed? (the gate)
    GET  /api/audit                     audit trail

The dispatcher is deliberately plain (no Flask): it can be served by anything,
including the existing calc-service.
"""

from inkform.api.dispatcher import dispatch  # noqa: F401
