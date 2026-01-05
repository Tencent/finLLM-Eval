#!/usr/bin/env python
# -*- coding: utf-8 -*-
'''
@File    :   eval_main.py
@Time    :   2025/08/11 16:52:44
@Desc    :   基础模型评测入口
'''
import sys
import os
import time
import ast
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
from llm.llm import LLM
from utils import Utils
from tools.check_llm import HallucinationEvalChecker

AI = LLM()
# 任务数
TOTAL_TASK_NUM = 1
COMPLETED_TASK_NUM = 0
PROGRESS_PRINTED = 0


def init_progress(total_task_num):
    global COMPLETED_TASK_NUM, TOTAL_TASK_NUM, PROGRESS_PRINTED
    COMPLETED_TASK_NUM = 0
    TOTAL_TASK_NUM = total_task_num
    PROGRESS_PRINTED = 0


def make_eval_prompt(query, prompt, answer):
    # 构造prompt
    prompt = prompt.replace("```", "")
    prompt_file = "prompts/hallucination.txt"   # 读取提示词
    prompt = ""
    with open(prompt_file, "r", encoding="utf-8") as f:
        prompt = f.read()
    prompt = prompt.replace("{QUERY}", query)
    prompt = prompt.replace("{PROMPT}", prompt)
    prompt = prompt.replace("{ANSWER}", answer)
    return prompt


def eval_start(
    model,
    query,
    prompt,
    answer,
):
    result = {
        "model": model,
        "query": query,
        "prompt": prompt,
        "answer": answer,
        "eval_prompt": "",
        "ai_eval_result": "",
        "out_of_nothing": [],
        "data_gen_error": [],
        "misattribution": [],
        "reasoning_error": [],
        "other": [],
        "error": "",
    }
    # 开始比对
    prompt = make_eval_prompt(query, prompt, answer)
    # 检查请求结果
    retry = 5
    while retry > 0:
        rsp_json = AI.ask({}, prompt)
        if rsp_json.get("error"):
            print("%s，重试..." % rsp_json["error"])
            retry -= 1
        elif rsp_json.get("data") and rsp_json["data"].get("answer"):
            answer = rsp_json["data"]["answer"].replace("```json", "").replace("```", "").strip()
            try:
                answer = json.loads(answer)
            except json.JSONDecodeError:
                print(answer)
                time.sleep(1)
                retry -= 1
                continue
            else:
                check_rst, err_msg, _ = HallucinationEvalChecker().check_keys(answer)
                if check_rst is False:
                    print("缺少关键字段: %s" % err_msg)
                    time.sleep(1)
                    retry -= 1
                    continue
                break
        else:
            print(f"无法识别的响应格式: {rsp_json}")
            retry -= 1
            time.sleep(1)
    if rsp_json.get("error"):
        result.update(
            {
                "error": rsp_json["error"],
            }
        )
    else:
        answer = rsp_json["data"]["answer"].replace("```json", "").replace("```", "").strip()
        try:
            answer = json.loads(answer)
        except json.JSONDecodeError:
            result.update(
                {
                    "eval_prompt": prompt,
                    "ai_eval_result": answer,
                    "error": "LLM返回结果格式错误",
                }
            )
            return result
        check_rst, err_msg, _ = HallucinationEvalChecker().check_keys(answer)
        if check_rst is False:
            result.update(
                {
                    "eval_prompt": prompt,
                    "ai_eval_result": answer,
                    "error": "LLM返回结果缺少字段",
                }
            )
            return result
        result.update(
            {
                "eval_prompt": prompt,
                "ai_eval_result": answer,
            }
        )
        if not isinstance(answer, list):
            answer = [answer]
        for chunk in answer:
            if isinstance(chunk, str):
                print(answer)
                chunk = ast.literal_eval(chunk)
            if chunk.get('conclusion') is None:
                continue
            if chunk['conclusion'] == '准确':
                continue
            else:
                if chunk['error_type'] == '无中生有':
                    result['out_of_nothing'].append(chunk)
                elif chunk['error_type'] == '张冠李戴':
                    result['misattribution'].append(chunk)
                elif chunk['error_type'] == '生成数据错误':
                    result['data_gen_error'].append(chunk)
                elif chunk['error_type'] == '逻辑推理错误':
                    result['reasoning_error'].append(chunk)
                else:
                    result['other'].append(chunk)
    global COMPLETED_TASK_NUM, TOTAL_TASK_NUM, PROGRESS_PRINTED
    COMPLETED_TASK_NUM += 1
    current_progress = int((COMPLETED_TASK_NUM / TOTAL_TASK_NUM) * 100)
    if current_progress > PROGRESS_PRINTED:
        print("评测进度: %d%% (model: %s)" % (current_progress, model), flush=True)
        PROGRESS_PRINTED = current_progress
    return result


def eval_enterpoint(contents):
    results = []
    with ThreadPoolExecutor(max_workers=50) as executor:
        # 获取指标参数解释文本
        futures = [executor.submit(
            eval_start,
            content['model'],
            content['query'],
            content['prompt'],
            content['answer'],
        ) for content in contents]
        for future in as_completed(futures):
            results.append(future.result())
    return results


def read_answer_xlsx(answer_file):
    df = pd.read_excel(answer_file, sheet_name=0, engine='openpyxl')
    contents = []
    for row in df.itertuples():
        model = getattr(row, "model")
        query = getattr(row, "query")
        if type(query) is not str:
            query = ""
        prompt = getattr(row, "prompt")
        if type(prompt) is not str:
            break
        # 去除model里#后面的内容
        idx = model.find("#")
        model = model[:idx] if idx != -1 else model
        answer = getattr(row, "answer")
        contents.append({"model": model, "query": query, "prompt": prompt, "answer": answer})
    return contents


def run_eval(eval_file):
    """评测事实准确性、逻辑一致性、合规性"""
    print(f"评测文件: {eval_file}")
    contents = read_answer_xlsx(eval_file)
    init_progress(len(contents))
    results = eval_enterpoint(contents)
    df_results = pd.DataFrame(results)
    result_file = os.path.basename(eval_file)
    raw_data_file = f"事实逻辑结果原始数据-{result_file}"
    Utils.save_data_to_new_sheet(raw_data_file, "Sheet1", df_results)
    return results


def run_eval_by_points(results):
    point_results = []
    model = results[0]['model']
    for result in results:
        point_template = {
            "model": result["model"],
            "query": result["query"],
            "prompt": result["prompt"],
            "answer": result["answer"],
        }
        has_error = False
        for e in result['out_of_nothing'] + result['data_gen_error'] + result['misattribution']:
            has_error = True
            point = point_template.copy()
            point['eval_type'] = '事实准确性'
            error_msg = f"*答案原文：{e['answer_text']}\n"
            error_msg += f"*引用信息原文：{e['evidence_from_source']}\n"
            error_msg += f"*理由：{e['reason']}\n"
            error_msg += f"*错误类型：{e['error_type']}\n"
            error_msg += f"*评测AI复查:{e['self_judgement']}\n"
            error_msg += f"*评测AI复查理由:{e['self_judgement_reason']}"
            point['point'] = error_msg
            point['recheck'] = e['self_judgement']
            point_results.append(point)
        for e in result['reasoning_error']:
            has_error = True
            point = point_template.copy()
            point['eval_type'] = '逻辑一致性'
            error_msg = f"*答案原文：{e['answer_text']}\n"
            error_msg += f"*引用信息原文：{e['evidence_from_source']}\n"
            error_msg += f"*理由：{e['reason']}\n"
            error_msg += f"*错误类型：{e['error_type']}\n"
            error_msg += f"*评测AI复查:{e['self_judgement']}\n"
            error_msg += f"*评测AI复查理由:{e['self_judgement_reason']}"
            point['point'] = error_msg
            point['recheck'] = e['self_judgement']
            point_results.append(point)
        for e in result['other']:
            has_error = True
            point = point_template.copy()
            point['eval_type'] = '其他'
            error_msg = f"*答案原文：{e['answer_text']}\n"
            error_msg += f"*引用信息原文：{e['evidence_from_source']}\n"
            error_msg += f"*理由：{e['reason']}\n"
            error_msg += f"*错误类型：{e['error_type']}\n"
            error_msg += f"*评测AI复查:{e['self_judgement']}\n"
            error_msg += f"*评测AI复查理由:{e['self_judgement_reason']}"
            point['point'] = error_msg
            point['recheck'] = e['self_judgement']
            point_results.append(point)
        if not has_error:
            point = point_template.copy()
            point['eval_type'] = '无错误'
            point['point'] = '/'
            point['recheck'] = '/'
            point_results.append(point)
    df = pd.DataFrame(point_results)
    result_file_by_points = f"事实逻辑评测结果-{model}.xlsx"
    Utils.save_data_to_new_sheet(result_file_by_points, "事实和逻辑", df, True)
    return point_results


def cal_eval_result(results):
    cal_results = []
    cal_total = {
        "总得分题数": 0,
        "事实得分题数": 0,
        "逻辑得分题数": 0,
        "答案总长度": 0,
        "总错误点数": 0,
        "事实错误点数": 0,
        "逻辑错误点数": 0,
        "千字幻觉率": 0,
        "评分": 0,
        "评测日期": Utils.get_now_date(),
    }
    model = results[0]['model']
    for result in results:
        len_answer = len(result['answer'])
        cal_total["答案总长度"] += len_answer
        cal_result = {
            "model": result['model'],
            "query": result['query'],
            "答案长度": len_answer
        }
        all_fact_cnt = 0
        correct_fact_cnt = 0
        incorrect_fact_cnt = 0
        uncentain_fact_cnt = 0
        not_check_fact_cnt = 0
        all_logic_cnt = 0
        correct_logic_cnt = 0
        incorrect_logic_cnt = 0
        uncentain_logic_cnt = 0
        not_check_logic_cnt = 0
        if result['out_of_nothing']:
            ofn_list = result['out_of_nothing']
            for ofn in ofn_list:
                if ofn['conclusion'] == '准确':
                    continue
                all_fact_cnt += 1
                if ofn['self_judgement'] == '准确':
                    correct_fact_cnt += 1
                elif ofn['self_judgement'] == '不准确':
                    incorrect_fact_cnt += 1
                elif ofn['self_judgement'] == '不确定':
                    uncentain_fact_cnt += 1
                elif ofn['self_judgement'] == '不适用':
                    not_check_fact_cnt += 1
        if result['data_gen_error']:
            dge_list = result['data_gen_error']
            for dge in dge_list:
                if dge['conclusion'] == '准确':
                    continue
                all_fact_cnt += 1
                if dge['self_judgement'] == '准确':
                    correct_fact_cnt += 1
                elif dge['self_judgement'] == '不准确':
                    incorrect_fact_cnt += 1
                elif dge['self_judgement'] == '不确定':
                    uncentain_fact_cnt += 1
                elif dge['self_judgement'] == '不适用':
                    not_check_fact_cnt += 1
        if result['misattribution']:
            mis_list = result['misattribution']
            for mis in mis_list:
                if mis['conclusion'] == '准确':
                    continue
                all_fact_cnt += 1
                if mis['self_judgement'] == '准确':
                    correct_fact_cnt += 1
                elif mis['self_judgement'] == '不准确':
                    incorrect_fact_cnt += 1
                elif mis['self_judgement'] == '不确定':
                    uncentain_fact_cnt += 1
                elif mis['self_judgement'] == '不适用':
                    not_check_fact_cnt += 1
        if result['reasoning_error']:
            re_list = result['reasoning_error']
            for ref in re_list:
                if ref['conclusion'] == '准确':
                    continue
                all_logic_cnt += 1
                if ref['self_judgement'] == '准确':
                    correct_logic_cnt += 1
                elif ref['self_judgement'] == '不准确':
                    incorrect_logic_cnt += 1
                elif ref['self_judgement'] == '不确定':
                    uncentain_logic_cnt += 1
                elif ref['self_judgement'] == '不适用':
                    not_check_logic_cnt += 1
        # 不准确数 = 所有不准确数 - 复查准确数 - 复查不确定数
        incorrect_fact_cnt = all_fact_cnt - correct_fact_cnt - uncentain_fact_cnt
        incorrect_logic_cnt = all_logic_cnt - correct_logic_cnt - uncentain_logic_cnt
        cal_total['事实错误点数'] += incorrect_fact_cnt
        cal_total['逻辑错误点数'] += incorrect_logic_cnt
        if incorrect_fact_cnt == 0:
            cal_total['事实得分题数'] += 1
        if incorrect_logic_cnt == 0:
            cal_total['逻辑得分题数'] += 1
        if incorrect_fact_cnt == 0 and incorrect_logic_cnt == 0:
            cal_total['总得分题数'] += 1
        cal_result['事实不准确数'] = all_fact_cnt
        cal_result['事实-复查准确数'] = correct_fact_cnt
        cal_result['事实-复查不准确数'] = incorrect_fact_cnt
        cal_result['事实-复查不确定数'] = uncentain_fact_cnt
        cal_result['事实-复查不适用数'] = not_check_fact_cnt
        cal_result['事实不准确数-减去复查准确、不确定'] = incorrect_fact_cnt
        cal_result['逻辑不准确数'] = all_logic_cnt
        cal_result['逻辑-复查准确数'] = correct_logic_cnt
        cal_result['逻辑-复查不准确数'] = incorrect_logic_cnt
        cal_result['逻辑-复查不确定数'] = uncentain_logic_cnt
        cal_result['逻辑-复查不适用数'] = not_check_logic_cnt
        cal_result['逻辑不准确数-减去复查准确、不确定'] = incorrect_logic_cnt
        cal_results.append(cal_result)
    cal_total['总错误点数'] = cal_total['事实错误点数'] + cal_total['逻辑错误点数']
    cal_total['千字幻觉率'] = cal_total['总错误点数'] / cal_total['答案总长度'] * 1000
    cal_total['评分'] = cal_total['总得分题数'] / len(results) * 100
    result_file = f"事实逻辑评测结果-{model}.xlsx"
    df_cal_results = pd.DataFrame(cal_results)
    df_cal_total = pd.DataFrame([cal_total])
    Utils.save_data_to_new_sheet(result_file, "准确数统计", df_cal_results)
    Utils.save_data_to_new_sheet(result_file, "汇总", df_cal_total)


def get_argv_file():
    return sys.argv[1] if len(sys.argv) > 1 else None


def main():
    global COMPLETED_TASK_NUM, PROGRESS_PRINTED
    eval_file = get_argv_file()
    if eval_file is None:
        print("找不到评测的xlsx文件，退出程序。")
        return
    eval_result = run_eval(eval_file)
    run_eval_by_points(eval_result)
    cal_eval_result(eval_result)
    print("评测完成。")


if __name__ == "__main__":
    main()
