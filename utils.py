#!/usr/bin/env python
# -*- coding: utf-8 -*-
'''
@File    :   utils.py
@Time    :   2025/07/17 20:24:50
@Desc    :   工具
'''

import os
from datetime import datetime
import pandas as pd
from openpyxl import load_workbook


class Utils:

    @staticmethod
    def formate_date(date_str):
        '''
        格式化日期
        '''
        date = datetime.strptime(date_str, '%Y%m%d')
        return date.strftime('%Y年%m月%d日')

    @staticmethod
    def get_now_date():
        '''
        获取当前日期，格式为YYYY/MM/DD
        '''
        return datetime.now().strftime('%Y/%m/%d')

    @staticmethod
    def save_data_to_new_sheet(xlsx_file, sheet_name, data_frame, is_overwrite=False):
        '''
        保存数据到新的sheet
        '''
        workbook = None
        if os.path.exists(xlsx_file):
            workbook = load_workbook(xlsx_file)
        with pd.ExcelWriter(xlsx_file, engine='openpyxl') as writer:
            if workbook and not is_overwrite:
                writer.book = workbook
                writer.sheets = {ws.title: ws for ws in workbook.worksheets}
            data_frame.to_excel(writer, sheet_name=sheet_name, index=False)
