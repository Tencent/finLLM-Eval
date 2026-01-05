#!/usr/bin/env python
# -*- coding: utf-8 -*-
'''
@File    :   llm.py
@Time    :   2025/09/16 10:29:15
@Desc    :   大模型接口请求
'''
import requests
from config.config import llm_config


class LLM:
    def __init__(self):
        self.url = llm_config["url"]
        self.access_token = llm_config["access_token"]

    def ask(self, user_headers, user_prompt):
        timeout = 360
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + self.access_token
        }
        headers.update(user_headers)
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": user_prompt
                        }
                    ]
                }
            ]
        }
        try:
            response = requests.post(self.url, json=payload, headers=headers, timeout=timeout)
            try:
                rsp_json = response.json()
            except ValueError as ve:
                return {'error': str(ve)}
            return rsp_json
        except requests.exceptions.RequestException as e:
            # 处理请求异常
            error_message = f"请求失败: {str(e)}"
            if hasattr(e, 'response') and e.response is not None:
                error_message += f" | 状态码: {e.response.status_code}"
            return {'error': error_message}
        except ValueError as ve:
            return {'error': str(ve)}
