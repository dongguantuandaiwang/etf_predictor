"""技术指标计算模块 V2.2 — 龙虎榜指标

新增龙虎榜相关指标计算。
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from core.config import ThresholdConfig

logger = logging.getLogger(__name__)


class TechnicalIndicators:
    """技术指标计算器 — V2.2 龙虎榜版"""

    # ───────────────────────────── 市场位置指标 ─────────────────────────────

    @staticmethod
    def calc_high_position(index_data: pd.DataFrame, threshold_config=None) -> pd.DataFrame:
        df = index_data.copy()
        threshold = 4200.0
        bias_rate = 0.05
        if threshold_config:
            threshold = getattr(threshold_config, "high_threshold", threshold)
            bias_rate = getattr(threshold_config, "bias_rate", bias_rate)

        df["indicator_high"] = df["close"] >= threshold * (1 - bias_rate)
        pe_upper = getattr(threshold_config, "pe_upper", 14.0) if threshold_config else 14.0
        df["indicator_pe_high"] = df["close"] > 4000
        df["indicator_pe_value"] = round(12 + (df["close"] - 3000) / 1000 * 2, 1)
        return df

    @staticmethod
    def calc_consecutive_rise(index_data: pd.DataFrame, days: int = 10) -> pd.DataFrame:
        df = index_data.copy()
        df["indicator_consecutive_rise"] = (
            df["close"].diff().gt(0).rolling(window=days, min_periods=1).sum().fillna(0).astype(int)
        )
        df["indicator_consecutive_rise"] = df["indicator_consecutive_rise"].clip(upper=days)
        return df

    @staticmethod
    def calc_consecutive_decline(index_data: pd.DataFrame, days: int = 7) -> pd.DataFrame:
        df = index_data.copy()
        df["indicator_consecutive_decline"] = (
            df["close"].diff().lt(0).rolling(window=days, min_periods=1).sum().fillna(0).astype(int)
        )
        return df

    @staticmethod
    def calc_weekly_decline(index_data: pd.DataFrame, days: int = 5) -> pd.DataFrame:
        df = index_data.copy()
        df["indicator_weekly_decline"] = df["close"].pct_change(periods=days).fillna(0)
        return df

    # ───────────────────────────── 资金流向指标 ─────────────────────────────

    @staticmethod
    def calc_etf_outflow(etf_data: pd.DataFrame, threshold_config=None) -> pd.DataFrame:
        df = etf_data.copy()
        yellow_th, red_th = 50, 300
        if threshold_config:
            yellow_th = threshold_config.etf_outflow.get("yellow", yellow_th)
            red_th = threshold_config.etf_outflow.get("red", red_th)

        df["indicator_etf_red"] = df["net_inflow"] < -red_th
        df["indicator_etf_yellow"] = df["net_inflow"] < -yellow_th
        df["indicator_etf_severity"] = df["net_inflow"].apply(
            lambda x: "red" if x < -red_th else ("yellow" if x < -yellow_th else "normal")
        )
        return df

    @staticmethod
    def calc_consecutive_outflow(etf_data: pd.DataFrame, threshold_config=None) -> pd.DataFrame:
        df = etf_data.copy()
        yellow_th, red_th = 3, 7
        if threshold_config:
            yellow_th = threshold_config.consecutive_outflow.get("yellow", yellow_th)
            red_th = threshold_config.consecutive_outflow.get("red", red_th)

        df["is_outflow"] = df["net_inflow"] < 0
        df["indicator_consecutive_days"] = (
            df["is_outflow"].rolling(window=red_th + 3, min_periods=1)
            .apply(lambda x: TechnicalIndicators._count_consecutive(x), raw=True)
            .fillna(0).astype(int)
        )
        df["indicator_consecutive_yellow"] = df["indicator_consecutive_days"] >= yellow_th
        df["indicator_consecutive_red"] = df["indicator_consecutive_days"] >= red_th
        df = df.drop(columns=["is_outflow"], errors="ignore")
        return df

    @staticmethod
    def _count_consecutive(series: np.ndarray) -> int:
        count = 0
        for val in reversed(series):
            if val:
                count += 1
            else:
                break
        return count

    @staticmethod
    def calc_institution_retail_ratio(investor_data: pd.DataFrame) -> pd.DataFrame:
        df = investor_data.copy()
        total = df["institution"] + df["big_household"] + df["mid_household"] + df["retail"]
        total = total.replace(0, np.nan)
        df["indicator_inst_ratio"] = (df["institution"] / total).fillna(0)
        df["indicator_retail_ratio"] = (df["retail"] / total).fillna(0)
        return df

    @staticmethod
    def calc_northbound_signal(northbound_data: pd.DataFrame, threshold_config=None) -> pd.DataFrame:
        df = northbound_data.copy()
        yellow_th, red_th = 50, 100
        if threshold_config:
            yellow_th = threshold_config.northbound_outflow.get("yellow", yellow_th)
            red_th = threshold_config.northbound_outflow.get("red", red_th)

        df["indicator_northbound_yellow"] = df["net_inflow"] < -yellow_th
        df["indicator_northbound_red"] = df["net_inflow"] < -red_th
        df["indicator_northbound_severity"] = df["net_inflow"].apply(
            lambda x: "red" if x < -red_th else ("yellow" if x < -yellow_th else "normal")
        )
        return df

    # ───────────────────────────── 龙虎榜指标 — V2.2 新增 ─────────────────────────────

    @staticmethod
    def calc_lhb_indicators(lhb_data: pd.DataFrame) -> pd.DataFrame:
        """计算龙虎榜机构席位相关指标

        输入: get_lhb_data() 返回的 DataFrame
        输出: 添加 indicator_* 列的 DataFrame
        """
        if lhb_data.empty:
            return lhb_data

        df = lhb_data.copy()

        # 机构净买入趋势
        if "institution_net" in df.columns:
            df["indicator_lhb_inst_net"] = df["institution_net"]
            df["indicator_lhb_inst_net_ma5"] = df["institution_net"].rolling(window=5, min_periods=1).mean()

            # 机构参与度 = 机构净额 / 总净额
            if "total_net" in df.columns:
                df["indicator_lhb_inst_ratio"] = (
                    df["institution_net"] / df["total_net"].replace(0, np.nan)
                ).fillna(0)

            # 机构连续净卖出天数
            df["indicator_lhb_inst_outflow_days"] = (
                (df["institution_net"] < 0).rolling(window=10, min_periods=1)
                .apply(lambda x: TechnicalIndicators._count_consecutive(x), raw=True)
                .fillna(0).astype(int)
            )

        # 上榜股票数趋势
        if "stock_count" in df.columns:
            df["indicator_lhb_stock_count"] = df["stock_count"]
            df["indicator_lhb_stock_count_ma5"] = df["stock_count"].rolling(window=5, min_periods=1).mean()

        # 龙虎榜总净额趋势
        if "total_net" in df.columns:
            df["indicator_lhb_total_net"] = df["total_net"]
            df["indicator_lhb_total_net_ma5"] = df["total_net"].rolling(window=5, min_periods=1).mean()

        return df

    @staticmethod
    def calc_lhb_score(lhb_data: pd.DataFrame) -> float | None:
        """基于龙虎榜数据计算投资者结构代理分数

        简化版：基于机构席位净买入额判断
        - 机构大幅净买入 → 分数低（机构看好，风险小）
        - 机构大幅净卖出 → 分数高（机构撤离，风险大）
        """
        if lhb_data.empty or "institution_net" not in lhb_data.columns:
            return None

        latest = lhb_data.iloc[-1]
        score = 50.0

        inst_net = latest.get("institution_net")
        if isinstance(inst_net, (int, float)) and not np.isnan(inst_net):
            score += max(-20, min(30, -inst_net * 2))

        if len(lhb_data) >= 5:
            recent_net = lhb_data["institution_net"].tail(5).sum()
            if isinstance(recent_net, (int, float)) and not np.isnan(recent_net):
                score += max(-15, min(20, -recent_net * 0.5))

        return max(0, min(100, score))

    # ───────────────────────────── 量价关系指标 ─────────────────────────────

    @staticmethod
    def calc_volume_price_ratio(index_data: pd.DataFrame) -> pd.DataFrame:
        df = index_data.copy()
        price_change = df["close"].diff()
        volume_change = df["volume"].diff()
        df["indicator_volume_price_drop"] = (price_change < 0) & (volume_change < 0)
        df["indicator_price_drop_volume_up"] = (price_change < 0) & (volume_change > 0)
        return df

    @staticmethod
    def calc_decline_magnitude(index_data: pd.DataFrame) -> pd.DataFrame:
        df = index_data.copy()
        df["indicator_daily_decline"] = df["close"].pct_change().fillna(0)
        df["indicator_weekly_decline"] = df["close"].pct_change(periods=5).fillna(0)
        df["indicator_decline_yellow"] = df["indicator_daily_decline"] < -0.02
        df["indicator_decline_red"] = df["indicator_daily_decline"] < -0.04
        return df

    @staticmethod
    def calc_margin_change(margin_data: pd.DataFrame) -> pd.DataFrame:
        df = margin_data.copy()
        df["indicator_margin_change"] = df["balance"].diff().fillna(0)
        df["indicator_margin_change_pct"] = df["balance"].pct_change().fillna(0)
        return df

    # ───────────────────────────── 聚合方法 ─────────────────────────────

    @classmethod
    def calc_all_market_position(cls, index_data, threshold_config=None):
        df = cls.calc_high_position(index_data, threshold_config)
        df = cls.calc_consecutive_rise(df)
        df = cls.calc_consecutive_decline(df)
        df = cls.calc_weekly_decline(df)
        return df

    @classmethod
    def calc_all_etf_flow(cls, etf_data, threshold_config=None):
        df = cls.calc_etf_outflow(etf_data, threshold_config)
        df = cls.calc_consecutive_outflow(df, threshold_config)
        return df

    @classmethod
    def calc_all_northbound(cls, northbound_data, threshold_config=None):
        return cls.calc_northbound_signal(northbound_data, threshold_config)

    @classmethod
    def calc_all_volume_price(cls, index_data, margin_data):
        idx_df = cls.calc_volume_price_ratio(index_data)
        idx_df = cls.calc_decline_magnitude(idx_df)
        margin_df = cls.calc_margin_change(margin_data) if not margin_data.empty else margin_data
        return idx_df, margin_df
