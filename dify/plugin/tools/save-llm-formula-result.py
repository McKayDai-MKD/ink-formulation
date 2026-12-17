import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.strapi_client import post_entry


from datetime import datetime


def _parse_formula_data(raw: Any) -> dict:
    """Pull the JSON object out of the model's answer, or say why it cannot be done."""
    text = str(raw or "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("FormulaData contains no JSON object, so there is no formula to save")
    try:
        return json.loads(text[start : end + 1])
    except ValueError as exc:
        raise ValueError(f"FormulaData is not valid JSON: {exc}") from exc


class SaveFormulaResultTool(Tool):
    """Store the structured formula in `formula-histories` together with the raw answer."""

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        data = _parse_formula_data(tool_parameters.get("FormulaData"))
        requirement = str(tool_parameters.get("Requirement") or "")
        data["LLMOutput"] = tool_parameters.get("LLMOutput")
        data["Formula_ID"] = f"{requirement} - {datetime.now():%Y-%m-%d %H:%M:%S}"
        entry = post_entry(
            self.runtime.credentials["strapi_url"],
            self.runtime.credentials["strapi_token"],
            "/api/formula-histories",
            data,
        )
        yield self.create_json_message({"result": "success", "documentId": entry.get("documentId")})
