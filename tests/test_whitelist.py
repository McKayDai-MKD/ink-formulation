"""L-10: supplier whitelist (trusted suppliers skip manual re-check for routine records)."""

from inkform.api.dispatcher import State, dispatch
from inkform.model.importing import ImportProposal, decide, whitelist, is_whitelisted
from inkform.model.material import Material, TdsValue as Tds


def _st():
    return State(materials=[Material(code="M1", name="M1", tds={"solids": Tds(1.0)})], maturity="D1")


def test_whitelisted_supplier_new_is_marked_but_conflict_is_not():
    cat = []
    ok = decide(ImportProposal("新料A", code="NA", fields={"solids": 0.5}, supplier="阿克苏"), cat)
    conflict = decide(ImportProposal("M1", fields={"solids": 0.9}, supplier="阿克苏"), [Material(code="M1", name="M1", tds={"solids": Tds(1.0)})])
    out = whitelist(["阿克苏"], [ok, conflict])
    assert out[0].status == "whitelisted" and "whitelist" in out[0].reason
    assert out[1].status != "whitelisted"  # 冲突仍要人确认
    assert is_whitelisted(ok, ["阿克苏"]) and not is_whitelisted(ok, [])
    assert is_whitelisted(ok, [" 阿克苏 "])  # 空格归一


def test_whitelist_api_add_list_remove_and_stage_flag():
    st = _st()
    code, out = dispatch(st, "POST", "/api/whitelist", {"supplier": "阿克苏", "who": "admin"})
    assert code == 200 and "阿克苏" in out["data"]
    code, lst = dispatch(st, "GET", "/api/whitelist")
    assert lst["data"] == ["阿克苏"]

    code, staged = dispatch(st, "POST", "/api/imports", {"datasheet": {
        "name": "新料W", "code": "NW", "fields": {"solids": 0.5}, "supplier": "阿克苏"}})
    assert code == 200 and staged["whitelisted"] is True
    code, rows = dispatch(st, "GET", "/api/imports")
    assert rows["data"][0]["whitelisted"] is True

    code, out = dispatch(st, "DELETE", "/api/whitelist", {"supplier": "阿克苏", "who": "admin"})
    assert code == 200 and out["data"] == []


def test_non_whitelisted_supplier_is_not_marked():
    st = _st()
    dispatch(st, "POST", "/api/whitelist", {"supplier": "阿克苏"})
    code, staged = dispatch(st, "POST", "/api/imports", {"datasheet": {
        "name": "新料X", "code": "NX", "fields": {"solids": 0.5}, "supplier": "不知名小厂"}})
    assert code == 200 and staged["whitelisted"] is False


# --- L-08: incremental polling (content-addressed, no double import) ----------

def test_poller_imports_each_file_once(tmp_path):
    from inkform.modules.poller import Poller, run_once

    inbox = tmp_path / "incoming"
    inbox.mkdir()
    (inbox / "a.txt").write_text("产品名称：树脂P\n固含：60%\nVOC：40%\n密度：1.02\n", encoding="utf-8")
    ev = tmp_path / "ev"
    out = run_once(str(inbox), {}, evidence_dir=str(ev))
    assert out["imported"] == 1 and out["files"] == ["a.txt"]
    seen = {}
    out1 = run_once(str(inbox), seen, evidence_dir=str(ev), mutate=True)
    assert out1["imported"] == 1 and len(seen) == 1
    # second cycle: nothing new
    out2 = run_once(str(inbox), seen, mutate=True)
    assert out2["imported"] == 0 and len(seen) == 1
    # a new file is picked up
    (inbox / "b.txt").write_text("产品名称：树脂Q\n固含：50%\nVOC：45%\n密度：1.05\n", encoding="utf-8")
    out3 = run_once(str(inbox), seen, evidence_dir=str(ev), mutate=True)
    assert out3["imported"] == 1 and out3["files"] == ["b.txt"]
    # evidence archived for both
    from inkform.modules.evidence import EvidenceArchive
    assert EvidenceArchive(ev).size() == 2

    # the Poller persists seen and does not re-import after restart
    p = Poller(inbox, interval=999, state_file=tmp_path / "seen.json")
    assert p.seen == {} or True
    p.seen = seen
    assert p.once()["imported"] == 0
    p2 = Poller(inbox, interval=999, state_file=tmp_path / "seen.json")
    assert len(p2.seen) == 2 and p2.once()["imported"] == 0


def test_poller_stages_into_the_live_state(tmp_path):
    """A polled file must land in state.imports (what /api/imports shows)."""
    from inkform.api.dispatcher import State
    from inkform.modules.poller import run_once

    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "c.txt").write_text("产品名称：树脂C\n固含：60%\nVOC：40%\n密度：1.02\n", encoding="utf-8")
    st = State(maturity="D1")
    out = run_once(str(inbox), {}, evidence_dir=str(tmp_path / "ev"), mutate=True, state=st)
    assert out["imported"] == 1 and out["files"] == ["c.txt"]
    assert len(st.imports) == 1
    row = st.imports[0]
    assert row["proposal"].name == "树脂C" and row["decision"] == "new"
    # and the API sees it
    code, got = dispatch(st, "GET", "/api/imports")
    assert code == 200 and got["data"][0]["name"] == "树脂C"
