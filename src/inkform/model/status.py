"""Material lifecycle (A-04): active <-> retired, replaced by another code.

A retired material cannot be used in a new formula (the engine already
refuses non-active materials). Replacement must say who/why/when, so that a
material "disappearing" from the catalogue is always explainable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from inkform.model.material import STATUS_ACTIVE, STATUS_REPLACED, STATUS_RETIRED, Material


@dataclass
class LifecycleEvent:
    code: str
    action: str            # retire | replace | reinstate
    who: str = ""
    reason: str = ""
    replaced_by: str = ""
    at: str = ""


@dataclass
class Lifecycle:
    events: list[LifecycleEvent] = field(default_factory=list)

    def transition(self, materials: list[Material], code: str, action: str, *,
                   who: str = "", reason: str = "", replaced_by: str = "") -> Material:
        if not who:
            raise ValueError("lifecycle changes need a named person")
        mat = next((m for m in materials if m.code == code), None)
        if mat is None:
            raise ValueError(f"unknown material {code}")
        if action == "retire":
            mat.status = STATUS_RETIRED
        elif action == "reinstate":
            mat.status = STATUS_ACTIVE
            mat.replaced_by = ""
        elif action == "replace":
            if not replaced_by:
                raise ValueError("replace needs replaced_by")
            if not any(m.code == replaced_by for m in materials):
                raise ValueError(f"replacement code unknown: {replaced_by}")
            mat.status = STATUS_REPLACED
            mat.replaced_by = replaced_by
        else:
            raise ValueError(f"unknown lifecycle action {action}")
        self.events.append(LifecycleEvent(code, action, who, reason, replaced_by))
        return mat
