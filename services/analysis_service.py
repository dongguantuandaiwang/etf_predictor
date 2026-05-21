# -*- coding: utf-8 -*-
"""
分析服务层
封装 ETF 预警系统的核心业务逻辑
支持 Mock 模式和 Live 模式
"""
from __future__ import print_function, unicode_literals

import logging
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.data_source import HybridDataSource
from core.indicators import IndicatorCalculator
from core.mock_data import MockDataSource
from core.scorer import Scorer
from utils.chart_builder import ChartBuilder

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AnalysisService:
    """分析服务类"""

    def __init__(self, config):
        self.config = config
        self.thresholds = config.get("thresholds", {})
        self.calc = IndicatorCalculator(self.thresholds)
        self.scorer = Scorer(
            config.get("scoring", {}).get("weights", {}),
            config.get("scoring", {})
        )
        self.chart_builder = ChartBuilder()
        self.etf_codes = list(config.get("etf_watchlist", {}).get("broad_based", {}).keys())

        # 数据源配置
        self.history_days = config.get("data_source", {}).get("history_days", 60)
        self.tushare_token = config.get("data_source", {}).get("tushare_token", "")
        self.source_config = config.get("data_source", {}).get("sources", {})

        # 初始化数据源
        self.mock = MockDataSource(seed=42)
        self._hybrid = None

    @property
    def hybrid(self):
        """延迟初始化混合数据源"""
        if self._hybrid is None and self.tushare_token:
            self._hybrid = HybridDataSource(self.tushare_token, self.source_config)
        return self._hybrid

    def analyze(self, mode="mock", scenario="mixed"):
        """
        执行分析

        Args:
            mode: 模式 (mock/live)
            scenario: 场景名称 (normal/crash_top/panic_bottom/structure_shift/mixed)

        Returns:
            dict: 包含 score、metrics、charts、data_source 的结果字典
        """
        logger.info("开始分析, mode={}, scenario={}".format(mode, scenario))

        # 选择数据源
        if mode == "live" and self.hybrid:
            data_source = self.hybrid
            data_source_name = "hybrid"
        else:
            data_source = self.mock
            data_source_name = "mock"

        # 1. 获取数据
        try:
            broad_df = data_source.get_etf_flow(self.etf_codes, days=self.history_days, scenario=scenario)
            thematic_df = data_source.get_thematic_etf_flow(days=30, scenario=scenario)
            index_df = data_source.get_index_data(days=self.history_days, scenario=scenario)
            investor_df = data_source.get_investor_flow(days=30, scenario=scenario)
            north_df = data_source.get_northbound_flow(days=30, scenario=scenario)
            margin_df = data_source.get_margin_balance(days=30, scenario=scenario)
        except Exception as e:
            logger.error("获取数据失败: {}".format(str(e)))
            # Live 模式下不回退到 mock，直接抛出异常
            if mode == "live":
                raise RuntimeError("实时数据获取失败: {}".format(str(e)))
            # Mock 模式下也不应该失败，但保留兼容性
            raise

        # 检查数据有效性
        if broad_df.empty or index_df.empty:
            logger.error("数据为空，无法分析")
            raise ValueError("获取数据失败，请检查数据源配置")

        # 2. 计算指标
        etf_metrics = self.calc.calc_etf_flow_metrics(broad_df, thematic_df)
        investor_metrics = self.calc.calc_investor_structure(investor_df)
        market_metrics = self.calc.calc_market_position(index_df)
        vp_metrics = self.calc.calc_volume_price_divergence(index_df)
        north_metrics = self.calc.calc_northbound_signal(north_df)

        # 3. 根据场景注入政策事件 (仅 mock 模式)
        policy_events = []
        if mode == "mock":
            policy_events = self._get_policy_events(scenario)

        # 4. 综合评分
        score_result = self.scorer.score(
            etf_metrics,
            investor_metrics,
            market_metrics,
            vp_metrics,
            north_metrics,
            policy_events,
        )

        # 5. 组装指标包
        metrics_bundle = {
            "etf": self._metrics_to_dict(etf_metrics),
            "investor": self._metrics_to_dict(investor_metrics),
            "market": self._metrics_to_dict(market_metrics),
            "volume_price": self._metrics_to_dict(vp_metrics),
            "northbound": north_metrics,
        }

        # 6. 生成历史回溯数据
        history_df = self._generate_history(score_result, broad_df, scenario)

        # 7. 生成图表
        charts = {
            "flow_chart": self.chart_builder.build_flow_chart(broad_df, index_df),
            "score_dashboard": self.chart_builder.build_score_dashboard(score_result),
            "backtest": self.chart_builder.build_backtest_chart(history_df, index_df),
        }

        # 8. 构建响应
        logger.info("分析完成, score={}, data_source={}".format(score_result.total_score, data_source_name))
        return {
            "score": {
                "total_score": score_result.total_score,
                "adjustment_probability": score_result.adjustment_probability,
                "action": score_result.action,
                "action_level": score_result.action_level,
                "dimension_scores": score_result.dimension_scores,
                "reasons": score_result.reasons,
            },
            "metrics": metrics_bundle,
            "charts": charts,
            "data_source": data_source_name,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    def _get_policy_events(self, scenario):
        """根据场景获取政策事件（仅用于 mock 模式）"""
        events_map = {
            "crash_top": ["融资保证金比例上调至100%", "监管会议定调防大起大落"],
            "panic_bottom": ["美国关税政策突袭", "市场恐慌情绪蔓延"],
            "structure_shift": ["地缘冲突升级压制风险偏好"],
        }
        return events_map.get(scenario, [])

    def _metrics_to_dict(self, metrics):
        """将 dataclass 转换为字典"""
        if hasattr(metrics, "__dict__"):
            return {k: v for k, v in metrics.__dict__.items() if not k.startswith("_")}
        return metrics

    def _generate_history(self, score_result, broad_df, scenario):
        """生成历史回溯数据"""
        import numpy as np
        import pandas as pd

        history = []
        base_score = score_result.total_score
        dates = broad_df["date"].unique()

        for i in range(min(30, len(dates))):
            noise = (i % 7 - 3) * 5
            if scenario == "crash_top":
                score = max(0, min(100, base_score + noise + (30 - i) * 2))
            elif scenario == "panic_bottom":
                score = max(0, min(100, base_score + noise - (30 - i) * 2))
            else:
                score = max(0, min(100, base_score + noise))

            history.append({
                "date": dates[i] if i < len(dates) else datetime.now(),
                "score": score,
            })

        return pd.DataFrame(history)
