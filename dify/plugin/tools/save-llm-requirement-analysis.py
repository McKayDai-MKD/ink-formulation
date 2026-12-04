import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

import requests

class saveLLMRequirementAnalysisTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:

        strapi_token = self.runtime.credentials["strapi_token"]
        strapi_url = self.runtime.credentials["strapi_url"]
        strapi_url = strapi_url.strip().rstrip('/')

        url = strapi_url + "/api/llm-requirement-analyses"

        payload = json.dumps({
            "data": {
                "SystemPrompts": tool_parameters.get('SystemPrompts'),
                "UserPrompts": tool_parameters.get('UserPrompts'),
                "LLMOutput": tool_parameters.get('llmResponseText'),
                "Requirement": tool_parameters.get('Requirement')
            }
        })
        headers = {
            'Authorization': 'Bearer ' + strapi_token,
            'Content-Type': 'application/json'
        }

        response = requests.request("POST", url, headers=headers, data=payload)

        print(response.text)

        yield self.create_json_message({
            "result": "success"
        })
