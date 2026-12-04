import json
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

import requests
from datetime import datetime

class saveLLMFormulaResultTool(Tool):
    def remove_surrounding_chars(self, input_str):
        # 1. 查找第一个左花括号{
        start_idx = input_str.find('{')
        if start_idx == -1:
            raise ValueError("未找到JSON起始标记'{'")

        # 2. 从末尾开始查找第一个右花括号}
        end_idx = input_str.rfind('}')
        if end_idx == -1:
            raise ValueError("未找到JSON结束标记'}'")

        # 确保结束位置在开始位置之后
        if end_idx <= start_idx:
            raise ValueError("JSON结束标记在开始标记之前")

        # 3. 提取JSON部分
        json_str = input_str[start_idx:end_idx + 1]

        return json_str

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:

        strapi_token = self.runtime.credentials["strapi_token"]
        strapi_url = self.runtime.credentials["strapi_url"]
        strapi_url = strapi_url.strip().rstrip('/')

        url = strapi_url + "/api/formula-histories"

        print('------------LLMOutput---------------')
        print(tool_parameters.get('LLMOutput'))
        print('------------Requirement---------------')
        print(tool_parameters.get('Requirement'))
        print('------------FormulaData---------------')
        print(tool_parameters.get('FormulaData'))
        print('--------------CONVERTED JSON-----------------')
        processedFormulaDataStr=self.remove_surrounding_chars(tool_parameters.get('FormulaData'))
        print(processedFormulaDataStr)
        print('json--->')
        formulaData=json.loads(processedFormulaDataStr)
        formatted_json = json.dumps(
            formulaData,
            indent=4,  # 缩进空格数（常用2或4）
            ensure_ascii=False  # 确保中文正常显示
        )
        print(formatted_json)

        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        formulaData['LLMOutput']=tool_parameters.get('LLMOutput')
        formulaData['Formula_ID'] = tool_parameters.get('Requirement') + ' - ' + time_str

        payload={
            "data": formulaData
        }

        payloadStr = json.dumps(payload, indent=4, ensure_ascii=False)

        headers = {
            'Authorization': 'Bearer ' + strapi_token,
            'Content-Type': 'application/json'
        }

        print('-----------------PAYLOAD------------------')
        print(payloadStr)

        response = requests.request("POST", url, headers=headers, data=payloadStr)

        print(response.text)

        yield self.create_json_message({
            "result": "success"
        })
