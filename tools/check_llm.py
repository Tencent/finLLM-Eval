#!/usr/bin/env python
# -*- coding: utf-8 -*-
'''
@File    :   check_llm.py
@Time    :   2025/11/20 11:46:09
@Desc    :   检查大模型是否结构化返回
'''
from __future__ import annotations
from pydantic import BaseModel, ValidationError


class HallucinationEvalChecker:
    class Answer(BaseModel):
        text_type: str
        answer_text: str
        evidence_from_source: str
        conclusion: str
        error_type: str
        reason: str
        self_judgement: str
        self_judgement_reason: str

    def check_keys(self, answer):
        for sub_answer in answer:
            try:
                sub_answer = self.Answer(**sub_answer)
            except ValidationError as e:
                errors = []
                for error in e.errors():
                    field = " -> ".join(str(loc) for loc in error['loc'])
                    errors.append(f"{field}: {error['msg']}")
                return False, "; ".join(errors), None
        return True, "验证通过", answer.model_dump()
