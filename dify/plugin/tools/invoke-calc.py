import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.formula_calc import check_formulas


class InvokeCalcTool(Tool):
    """Send the drafted formulas to calc-service and return the verdict for each."""

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        result = check_formulas(
            tool_parameters.get("FormulaData"),
            self.runtime.credentials["calc_service_url"],
        )
        yield self.create_text_message(json.dumps(result, ensure_ascii=False))
        yield self.create_json_message(result)
