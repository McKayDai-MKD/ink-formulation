"""Strapi (管理后台) -> inkform (计算内核) 适配层 —— 只读。

定死一条：**Strapi 是唯一写入口，inkform 只读它**。
判定权不在 Strapi：这里只把 Strapi 的内容转成 inkform 的 model 对象
（Material / RuleSet / Spec），交给 `validate()` / 门禁去判。

用法：

    from inkform.modules.strapi import StrapiClient
    c = StrapiClient("http://192.168.0.50:1338", token=...)
    mats = c.materials()          # -> list[Material]
    rs   = c.ruleset()            # -> RuleSet
    sps  = c.specs()              # -> list[Spec]
    state = c.state()             # -> dispatcher.State（含 materials/ruleset/specs）

零依赖（标准库 urllib）。没有地址/token 就不假装能读：抛 StrapiError。
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

from inkform.model.material import Material, TdsValue
from inkform.model.rule import Rule, RuleSet, Spec


class StrapiError(RuntimeError):
    pass


@dataclass
class StrapiClient:
    base: str = ""
    token: str = ""

    def __post_init__(self) -> None:
        self.base = (self.base or "").rstrip("/")
        if not self.base:
            raise StrapiError("StrapiError: no base url (set INKFORM_STRAPI_URL)")

    # -- low level ---------------------------------------------------------
    def _get(self, path: str, *, params: dict | None = None, page_size: int = 100) -> list[dict]:
        out: list[dict] = []
        page = 1
        while True:
            q = {"pagination[page]": page, "pagination[pageSize]": page_size}
            q.update(params or {})
            url = f"{self.base}{path}?{urllib.parse.urlencode(q)}"
            headers = {"Accept": "application/json"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = json.loads(r.read().decode("utf-8"))
            except Exception as e:  # noqa: BLE001 - surface the real cause
                raise StrapiError(f"StrapiError: GET {path} failed: {type(e).__name__}: {e}") from e
            data = body.get("data") or []
            meta = (body.get("meta") or {}).get("pagination") or {}
            out.extend(data)
            if not meta.get("pageCount") or page >= meta["pageCount"]:
                return out
            page += 1

    # -- model conversion --------------------------------------------------
    def materials(self) -> list[Material]:
        rows = self._get("/api/materials")
        out: list[Material] = []
        for d in rows:
            tds: dict[str, TdsValue] = {}
            raw_tds = d.get("tds") or {}
            if isinstance(raw_tds, dict):
                for k, v in raw_tds.items():
                    if isinstance(v, dict):
                        tds[k] = TdsValue(value=v.get("value"), unit=v.get("unit", ""),
                                          source_page=v.get("source_page", ""),
                                          audited_by=v.get("audited_by", ""),
                                          audited_at=v.get("audited_at", ""))
                    elif isinstance(v, (int, float)):
                        tds[k] = TdsValue(value=float(v))
            out.append(Material(
                code=d.get("code", ""), name=d.get("name", ""),
                supplier=d.get("supplier", "") or "",
                category=d.get("category", "") or "",
                tags=list(d.get("tags") or []),
                aliases=list(d.get("aliases") or []),
                tds=tds,
                tds_version=d.get("tds_version", "") or "",
                tds_doc=d.get("tds_doc", "") or "",
                evidence=d.get("evidence", "") or "",
                evidence_hash=d.get("evidence_hash", "") or "",
                status=d.get("lifecycle_status", "active") or "active",
                replaced_by=d.get("replaced_by", "") or "",
            ))
        return out

    def ruleset(self, version: str = "") -> RuleSet:
        rows = self._get("/api/rules")
        rules: list[Rule] = []
        for d in rows:
            try:
                rules.append(Rule(
                    rule_id=d.get("rule_id", ""), kind=d.get("kind", "quantity"),
                    when=d.get("when", "") or "", then=d.get("then", "") or "",
                    message=d.get("message", "") or "", source=d.get("source", "") or "",
                    version=d.get("version", "") or "",
                    severity=d.get("severity", "warning") or "warning",
                    limit=d.get("limit")))
            except ValueError as e:
                raise StrapiError(f"StrapiError: bad rule {d.get('rule_id')!r}: {e}") from e
        return RuleSet(version=version, rules=rules)

    def specs(self) -> list[Spec]:
        rows = self._get("/api/specs")
        out: list[Spec] = []
        for d in rows:
            out.append(Spec(
                metric=d.get("metric", ""), min=d.get("min"), max=d.get("max"),
                unit=d.get("unit", "") or "",
                scope_print_type=d.get("scope_print_type", "") or "",
                scope_substrate=d.get("scope_substrate", "") or "",
                source=d.get("source", "") or "",
                rule_version=d.get("rule_version", "") or ""))
        return out

    # -- dispatcher state --------------------------------------------------
    def state(self):
        """A dispatcher.State ready for validate / gate (materials + rules + specs)."""
        from inkform.api.dispatcher import State

        st = State(materials=self.materials(), ruleset=self.ruleset(), specs=self.specs())
        # 档位按 D×G 合同（MODULES.md）：D1 = 研究数据；G1 = 单厂可发布（G0 才是一律不可发布）
        from inkform.profiles.profile import Profile
        st.profile = Profile("D1", "G1", {"mod-import": True})
        return st


def from_env() -> StrapiClient:
    """Build a client from INKFORM_STRAPI_URL / INKFORM_STRAPI_TOKEN."""
    import os

    url = (os.environ.get("INKFORM_STRAPI_URL") or "").strip()
    tok = (os.environ.get("INKFORM_STRAPI_TOKEN") or "").strip()
    if not url:
        raise StrapiError("StrapiError: INKFORM_STRAPI_URL is not set")
    return StrapiClient(url, tok)
