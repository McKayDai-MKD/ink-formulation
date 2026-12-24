"""Optional modules (docs/MODULES.md §5) — the thin glue that ties the core to the outside."""

from inkform.modules.loader import load_profile, apply_profile
from inkform.modules.mcp_server import standard_tools
from inkform.modules.import_loader import load_material_imports, load_fixture

__all__ = ["load_profile", "apply_profile", "standard_tools", "load_material_imports", "load_fixture"]
