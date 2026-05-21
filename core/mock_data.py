# -*- coding: utf-8 -*-
from __future__ import unicode_literals, print_function
"""
模拟数据生成器
用于演示系统功能，无需真实API Key
数据特征基于2026年实际市场事件校准
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


class MockDataSource:
    """基于真实市场特征的模拟数据源"""

    def __init__(self, seed=42):
        np.random.seed(seed)

    def get_etf_flow(self, etf_codes, days=30, scenario="mixed"):
        """
        生成ETF申赎模拟数据
        scenario: normal | crash_top | structure_shift | panic_bottom
        """
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")  # 工作日
        records = []

        for date in dates:
            # 根据日期注入特定事件特征
            flow = self._generate_daily_flow(date, scenario)

            for code in etf_codes:
                # 不同ETF有不同规模基数
                base = {"510300": 80, "510310": 60, "510050": 50, 
                        "510500": 40, "512100": 30, "159915": 35}.get(code, 40)

                # 叠加随机波动
                noise = np.random.normal(0, base * 0.3)
                daily_flow = flow * base + noise

                records.append({
                    "date": date,
                    "etf_code": code,
                    "etf_name": self._get_etf_name(code),
                    "net_inflow": round(daily_flow, 2),  # 正=流入，负=流出
                    "category": "broad_based"
                })

        df = pd.DataFrame(records)
        df["date"] = pd.to_datetime(df["date"])
        return df.sort_values(["date", "etf_code"]).reset_index(drop=True)

    def get_thematic_etf_flow(self, days=30, scenario="mixed"):
        """生成主题ETF流向 (用于判断结构迁移)"""
        thematic_codes = {
            "512480": "半导体ETF",
            "512690": "酒ETF", 
            "513130": "恒生科技ETF",
            "512400": "有色金属ETF"
        }
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")
        records = []

        for date in dates:
            # 结构迁移场景：宽基流出时主题流入
            if scenario == "structure_shift":
                base_flow = np.random.uniform(5, 20)  # 主题ETF持续流入
            elif scenario == "crash_top":
                base_flow = np.random.uniform(-10, 5)  # 全面流出
            else:
                base_flow = np.random.uniform(-5, 10)

            for code, name in thematic_codes.items():
                noise = np.random.normal(0, 3)
                records.append({
                    "date": date,
                    "etf_code": code,
                    "etf_name": name,
                    "net_inflow": round(base_flow + noise, 2),
                    "category": "thematic"
                })

        df = pd.DataFrame(records)
        df["date"] = pd.to_datetime(df["date"])
        return df

    def get_index_data(self, index_code="000001", days=60, scenario="mixed"):
        """生成上证指数模拟行情"""
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")

        # 基准走势
        base = 4100
        prices = [base]
        volumes = []

        for i, date in enumerate(dates[1:], 1):
            # 根据场景调整趋势
            if scenario == "crash_top" and i > days - 15:
                trend = -0.004  # 高位回落
            elif scenario == "panic_bottom" and i > days - 5:
                trend = -0.015  # 恐慌大跌
            elif scenario == "structure_shift":
                trend = -0.001  # 阴跌
            else:
                trend = 0.0005  # 微涨

            change = np.random.normal(trend, 0.008)
            new_price = prices[-1] * (1 + change)
            prices.append(new_price)

            # 成交量：高位放量滞涨，低位缩量或放量
            vol = np.random.normal(3500, 500)  # 亿元
            if scenario == "crash_top" and i > days - 10:
                vol *= 1.3  # 高位放量
            volumes.append(vol)

        volumes.insert(0, np.random.normal(3500, 500))

        df = pd.DataFrame({
            "date": dates,
            "close": np.round(prices, 2),
            "volume": np.round(volumes, 2),
            "index_code": index_code
        })
        df["date"] = pd.to_datetime(df["date"])
        return df

    def get_investor_flow(self, days=30, scenario="mixed"):
        """
        生成投资者结构资金流向
        单位：亿元，正=净流入，负=净流出
        """
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")
        records = []

        for date in dates:
            if scenario == "crash_top":
                # 高位：机构卖，散户买 (危险信号)
                inst = np.random.uniform(-800, -400)
                retail = np.random.uniform(300, 1200)
                big = np.random.uniform(-300, -100)
            elif scenario == "panic_bottom":
                # 低位：机构买，散户卖 (机会信号)
                inst = np.random.uniform(200, 600)
                retail = np.random.uniform(-500, -200)
                big = np.random.uniform(100, 300)
            elif scenario == "structure_shift":
                # 震荡：机构调仓
                inst = np.random.uniform(-200, 100)
                retail = np.random.uniform(-100, 200)
                big = np.random.uniform(-100, 50)
            else:
                inst = np.random.uniform(-100, 100)
                retail = np.random.uniform(-100, 100)
                big = np.random.uniform(-50, 50)

            mid = -(inst + retail + big) + np.random.normal(0, 50)  # 中户平衡

            records.append({
                "date": date,
                "institution": round(inst, 2),      # 机构
                "big_household": round(big, 2),     # 大户
                "mid_household": round(mid, 2),     # 中户
                "retail": round(retail, 2)            # 散户
            })

        df = pd.DataFrame(records)
        df["date"] = pd.to_datetime(df["date"])
        return df

    def get_northbound_flow(self, days=30, scenario="mixed"):
        """北向资金模拟"""
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")

        if scenario == "crash_top":
            flows = np.random.uniform(-120, -30, days)
        elif scenario == "panic_bottom":
            flows = np.random.uniform(20, 80, days)
        elif scenario == "structure_shift":
            flows = np.random.uniform(-60, 20, days)
        else:
            flows = np.random.uniform(-40, 40, days)

        df = pd.DataFrame({
            "date": dates,
            "net_inflow": np.round(flows, 2)
        })
        df["date"] = pd.to_datetime(df["date"])
        return df

    def get_margin_balance(self, days=30, scenario="mixed"):
        """两融余额模拟 (亿元)"""
        dates = pd.date_range(end=datetime.now(), periods=days, freq="B")
        base = 18000

        if scenario == "crash_top":
            changes = np.random.uniform(-200, -50, days)
        elif scenario == "panic_bottom":
            changes = np.random.uniform(-300, -100, days)  # 恐慌去杠杆
        else:
            changes = np.random.uniform(-100, 100, days)

        balances = np.cumsum(np.insert(changes, 0, base))[:days]

        df = pd.DataFrame({
            "date": dates,
            "balance": np.round(balances, 2)
        })
        df["date"] = pd.to_datetime(df["date"])
        return df

    def _generate_daily_flow(self, date, scenario):
        """生成单日宽基ETF整体流向系数"""
        # 模拟1月中旬赎回潮特征
        if scenario == "crash_top":
            # 前10天正常，后20天大幅流出
            if date.day > 10:
                return np.random.uniform(-5, -2)  # 强流出
            return np.random.uniform(-1, 1)

        elif scenario == "panic_bottom":
            # 大跌后抄底流入
            if date.day > 20:
                return np.random.uniform(2, 5)  # 强流入
            return np.random.uniform(-3, -1)

        elif scenario == "structure_shift":
            # 持续温和流出
            return np.random.uniform(-2, -0.5)

        else:  # mixed / normal
            return np.random.uniform(-1.5, 1.5)

    def _get_etf_name(self, code):
        names = {
            "510300": "华泰柏瑞沪深300ETF",
            "510310": "易方达沪深300ETF",
            "510050": "华夏上证50ETF",
            "510500": "南方中证500ETF",
            "512100": "南方中证1000ETF",
            "159915": "易方达创业板ETF"
        }
        return names.get(code, "未知ETF")
