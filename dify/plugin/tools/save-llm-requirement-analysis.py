from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.strapi_client import post_entry


class SaveRequirementAnalysisTool(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        entry = post_entry(
            self.runtime.credentials["strapi_url"],
            self.runtime.credentials["strapi_token"],
            "/api/llm-requirement-analyses",
            {
                "SystemPrompts": tool_parameters.get("SystemPrompts"),
                "UserPrompts": tool_parameters.get("UserPrompts"),
                "LLMOutput": tool_parameters.get("llmResponseText"),
                "Requirement": tool_parameters.get("Requirement"),
            },
        )
        yield self.create_json_message({"result": "success", "documentId": entry.get("documentId")})
