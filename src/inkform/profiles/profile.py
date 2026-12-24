"""D x G tiers + module assembly (docs/MODULES.md).

D (data maturity) and G (governance) are two independent axes:

    D0 sample -> D1 real materials -> D2 sourced rules -> D3 feedback loop
    G0 solo   -> G1 approval      -> G2 audit         -> G3 programmable

A Profile is a tiny config: it decides
  * what a verdict is watermarked as (D)
  * what may be written / must be audited (G)
  * which optional modules are loaded
"""

from __future__ import annotations

from dataclasses import dataclass, field

DATA_MATURITY = ("D0", "D1", "D2", "D3")
GOVERNANCE = ("G0", "G1", "G2", "G3")

# Modules that only make sense from a given tier upward (docs/MODULES.md §5).
# "at least D1" / "at least G3" — a module entry is (axis, tier)
MODULE_MIN_D = {"mod-import": "D1", "mod-eln": "D3", "mod-feedback": "D3",
                "mod-ai": "G3", "mod-mcp": "G3", "mod-bom": "D1", "mod-compliance": "D1"}
_MODULE_AXIS = {"mod-ai": "G", "mod-mcp": "G"}   # these are governance-gated


@dataclass
class Profile:
    data_maturity: str = "D0"
    governance: str = "G0"
    modules: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.data_maturity not in DATA_MATURITY:
            raise ValueError(f"unknown data_maturity {self.data_maturity!r}")
        if self.governance not in GOVERNANCE:
            raise ValueError(f"unknown governance {self.governance!r}")

    # -- what the D axis means --------------------------------------------
    @property
    def watermark(self) -> bool:
        """D0 -> every verdict is advisory and watermarked."""
        return self.data_maturity == "D0"

    @property
    def requires_sourced_rules(self) -> bool:
        """D2+ -> a rule without a source must not vote."""
        return self.data_maturity in ("D2", "D3")

    # -- what the G axis means --------------------------------------------
    @property
    def can_publish_directly(self) -> bool:
        """G1+ -> a pass may be published; G0 -> nothing may be published."""
        return self.governance in ("G1", "G2", "G3")

    @property
    def audit_required(self) -> bool:
        return self.governance in ("G2", "G3")

    @property
    def programmable(self) -> bool:
        return self.governance == "G3"

    @property
    def can_review(self) -> bool:
        """G1+ -> a human review step exists (a `warn` can be approved)."""
        return self.governance in ("G1", "G2", "G3")

    # -- module assembly ---------------------------------------------------
    def module_enabled(self, name: str) -> bool:
        if not self.modules.get(name, False):
            return False
        need = MODULE_MIN_D.get(name)
        if need is None:
            return True
        if _MODULE_AXIS.get(name) == "G":
            return self.meets_g(need)
        return self.meets_d(need)

    def meets_d(self, need: str) -> bool:
        return DATA_MATURITY.index(self.data_maturity) >= DATA_MATURITY.index(need)

    def meets_g(self, need: str) -> bool:
        return GOVERNANCE.index(self.governance) >= GOVERNANCE.index(need)

    @classmethod
    def from_dict(cls, raw: dict) -> "Profile":
        return cls(
            data_maturity=raw.get("data_maturity", "D0"),
            governance=raw.get("governance", "G0"),
            modules=dict(raw.get("modules") or {}),
        )


def default_profile() -> Profile:
    """Today's state of this repo: sample data, one person."""
    return Profile("D0", "G0", {})


# ---------------------------------------------------------------------------
# Default profiles (MODULES.md §2): the four typical shapes as code
# ---------------------------------------------------------------------------


def default_profiles() -> dict[str, Profile]:
    """试用 / 单厂 / 规范 / 开放 — in code, not only in yaml."""
    return {
        "trial": Profile("D0", "G0", {}),
        "single-factory": Profile("D1", "G1", {"mod-import": True}),
        "regulated": Profile("D2", "G2", {"mod-import": True, "mod-bom": True,
                                          "mod-compliance": True, "mod-feedback": True}),
        "open": Profile("D3", "G3", {"mod-import": True, "mod-bom": True, "mod-ai": True,
                                     "mod-mcp": True, "mod-eln": True, "mod-feedback": True,
                                     "mod-compliance": True}),
    }
