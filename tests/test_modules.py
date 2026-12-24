"""Module loader: profiles + datasheet loader + standard MCP server wiring."""

from pathlib import Path

from inkform.api.dispatcher import State
from inkform.model.importing import ImportProposal, decide
from inkform.modules import load_material_imports, load_profile, standard_tools

ROOT = Path(__file__).resolve().parent.parent


def test_json_profile_loads_and_has_the_right_axes():
    p = load_profile(ROOT / "profiles" / "single-factory.json")
    assert (p.data_maturity, p.governance) == ("D1", "G1")
    assert p.watermark is False and p.can_publish_directly is True
    assert p.module_enabled("mod-import") is True


def test_yaml_profile_loads():
    p = load_profile(ROOT / "profiles" / "solo.yaml")
    assert (p.data_maturity, p.governance) == ("D0", "G0")
    assert p.watermark is True
    assert p.module_enabled("mod-import") is False


def test_datasheet_json_loads_into_proposals_and_stages():
    ds = load_material_imports(ROOT / "fixtures" / "imports" / "datasheets.json")
    assert len(ds) == 2
    assert ds[0].fields["solids"] == 0.6
    assert ds[0].source_page == "p.2"
    # the staging decision works on a loaded proposal
    st = decide(ds[1], [])
    assert st.decision == "new"


def test_standard_mcp_server_is_read_open_write_gated():
    st = State()
    srv = standard_tools(st, allow_write=False)
    assert srv.call("list_materials")[0] == 200
    assert srv.call("create_experiment", {"experiment": {}})[0] == 403
    srv2 = standard_tools(st, allow_write=True)
    assert srv2.call("create_experiment", {"experiment": {}})[0] == 200
