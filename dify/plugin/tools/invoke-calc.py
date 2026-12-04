import json
import logging
from collections.abc import Generator
from typing import Any
import  requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

class InvokeCalcTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:

        calc_service_url = self.runtime.credentials["calc_service_url"]

        payload = json.dumps({
            "parameters": tool_parameters.get("targetParameter")
        })
        headers = {
            'Content-Type': 'application/json'
        }

        response = requests.request("POST", calc_service_url, headers=headers, data=payload)

        print(response.text)

        yield self.create_json_message({
            "result": "success"
        })
