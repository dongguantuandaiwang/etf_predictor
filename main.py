#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

import io

"""
宽基ETF赎回预警系统 - 主程序
支持: mock演示模式 / akshare实时模式 / tushare实时模式

用法:
    python main.py --mode mock --scenario crash_top
    python main.py --mode mock --scenario structure_shift
    python main.py --mode live --config config.yaml
"""
import argparse
import os
import sys
from datetime import datetime

import yaml

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.alert import AlertReporter
from core.indicators import IndicatorCalculator
from core.mock_data import MockDataSource
from core.scorer import Scorer
from utils.visualizer import Visualizer


def load_config(path="config.yaml"):
    """加载配置文件"""
    with io.open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_mock_mode(scenario, config, output_dir):
    """模拟数据演示模式"""
    print("\n" + "=" * 60)
    print("🚀 启动模拟模式 | 场景: {}".format(scenario))
    print("=" * 60 + "\n")

    # 1. 生成模拟数据
    mock = MockDataSource(seed=42)
    etf_codes = list(config["etf_watchlist"]["broad_based"].keys())

    broad_df = mock.get_etf_flow(etf_codes, days=30, scenario=scenario)
    thematic_df = mock.get_thematic_etf_flow(days=30, scenario=scenario)
    index_df = mock.get_index_data(days=60, scenario=scenario)
    investor_df = mock.get_investor_flow(days=30, scenario=scenario)
    north_df = mock.get_northbound_flow(days=30, scenario=scenario)
    margin_df = mock.get_margin_balance(days=30, scenario=scenario)

    # 2. 计算指标
    thresholds = config["thresholds"]
    calc = IndicatorCalculator(thresholds)

    etf_metrics = calc.calc_etf_flow_metrics(broad_df, thematic_df)
    investor_metrics = calc.calc_investor_structure(investor_df)
    market_metrics = calc.calc_market_position(index_df)
    vp_metrics = calc.calc_volume_price_divergence(index_df)
    north_metrics = calc.calc_northbound_signal(north_df)

    # 3. 综合评分
    scorer = Scorer(config["scoring"]["weights"], config["scoring"])

    # 根据场景注入政策事件
    policy_events = []
    if scenario == "crash_top":
        policy_events = ["融资保证金比例上调至100%", "监管会议定调防大起大落"]
    elif scenario == "panic_bottom":
        policy_events = ["美国关税政策突袭", "市场恐慌情绪蔓延"]
    elif scenario == "structure_shift":
        policy_events = ["地缘冲突升级压制风险偏好"]

    score_result = scorer.score(
        etf_metrics,
        investor_metrics,
        market_metrics,
        vp_metrics,
        north_metrics,
        policy_events,
    )

    # 4. 组装指标包
    metrics_bundle = {
        "etf": etf_metrics,
        "investor": investor_metrics,
        "market": market_metrics,
        "volume_price": vp_metrics,
        "northbound": north_metrics,
    }

    # 5. 生成报告
    reporter = AlertReporter(score_result, metrics_bundle)

    # 控制台输出
    print(reporter.to_console())

    # 文件输出
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    with io.open(os.path.join(output_dir, "report.json"), "w", encoding="utf-8") as f:
        f.write(reporter.to_json())

    with io.open(os.path.join(output_dir, "report.html"), "w", encoding="utf-8") as f:
        f.write(reporter.to_html())

    # 6. 可视化
    viz = Visualizer(output_dir)

    flow_path = viz.plot_etf_flow_bars(broad_df, index_df)
    print("\n📊 ETF资金流向图已保存: {}".format(flow_path))

    dash_path = viz.plot_score_dashboard(score_result)
    print("📊 评分仪表盘已保存: {}".format(dash_path))

    # 生成历史回溯数据 (模拟近30日评分)
    history = []
    for i in range(30):
        # 模拟历史评分 (实际应从历史数据回算)
        base_score = score_result.total_score
        noise = (i % 7 - 3) * 5  # 周期性波动
        history.append(
            {
                "date": broad_df["date"].unique()[i]
                if i < len(broad_df["date"].unique())
                else datetime.now(),
                "score": max(
                    0,
                    min(
                        100,
                        base_score + noise + (30 - i) * 2
                        if scenario == "crash_top"
                        else noise,
                    ),
                ),
            }
        )
    import pandas as pd

    history_df = pd.DataFrame(history)

    back_path = viz.plot_backtest(history_df, index_df)
    print("📊 历史回溯图已保存: {}".format(back_path))

    print("\n✅ 所有输出已保存至: {}".format(os.path.abspath(output_dir)))
    print("=" * 60 + "\n")


def run_live_mode(config, output_dir):
    """实时数据模式 (需配置API)"""
    provider = config["data_source"]["provider"]

    if provider == "akshare":
        print("📡 正在连接 AkShare 数据源...")
        # 实际接入 akshare 接口
        # from core.data_source import AkShareDataSource
        # ds = AkShareDataSource()
        raise NotImplementedError(
            "实时模式需自行接入akshare具体接口，或先用mock模式测试"
        )

    elif provider == "tushare":
        token = config["data_source"]["tushare_token"]
        if not token:
            raise ValueError("请在config.yaml中配置 tushare_token")
        print("📡 正在连接 Tushare Pro 数据源...")
        # from core.data_source import TushareDataSource
        # ds = TushareDataSource(token)
        raise NotImplementedError(
            "实时模式需自行接入tushare具体接口，或先用mock模式测试"
        )

    else:
        raise ValueError("不支持的数据源: {}".format(provider))


def main():
    parser = argparse.ArgumentParser(description="宽基ETF赎回预警系统")
    parser.add_argument(
        "--mode",
        choices=["mock", "live"],
        default="mock",
        help="运行模式: mock=模拟演示, live=实时数据",
    )
    parser.add_argument(
        "--scenario",
        choices=["normal", "crash_top", "panic_bottom", "structure_shift", "mixed"],
        default="mixed",
        help="模拟场景 (仅mock模式有效)",
    )
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--output", default="./output", help="输出目录")

    args = parser.parse_args()

    # 加载配置
    if not os.path.exists(args.config):
        # 如果找不到配置文件，使用默认配置
        print("⚠️ 未找到配置文件 {}，使用内置默认配置".format(args.config))
        config = {
            "thresholds": {
                "etf_outflow": {"yellow": 50, "red": 300},
                "consecutive_outflow": {"yellow": 3, "red": 7},
                "weekly_decline": {"yellow": 0.05, "red": 0.15},
                "institution_sell": {"yellow": 200, "red": 500},
                "retail_buy": {"yellow": 200, "red": 500},
                "northbound_outflow": {"yellow": 50, "red": 100},
                "scoring": {"danger": 80, "warning": 60, "caution": 40, "normal": 40},
            },
            "scoring": {
                "weights": {
                    "market_position": 0.20,
                    "policy_event": 0.15,
                    "etf_flow": 0.30,
                    "investor_structure": 0.20,
                    "volume_price": 0.15,
                }
            },
            "etf_watchlist": {
                "broad_based": {
                    "510300": "华泰柏瑞沪深300ETF",
                    "510310": "易方达沪深300ETF",
                    "510050": "华夏上证50ETF",
                    "510500": "南方中证500ETF",
                    "512100": "南方中证1000ETF",
                    "159915": "易方达创业板ETF",
                }
            },
        }
    else:
        config = load_config(args.config)

    # 执行
    if args.mode == "mock":
        run_mock_mode(args.scenario, config, args.output)
    else:
        run_live_mode(config, args.output)


if __name__ == "__main__":
    main()
