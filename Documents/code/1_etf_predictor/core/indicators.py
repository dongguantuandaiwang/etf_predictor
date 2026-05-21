# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

"""
指标计算引擎
实现四维预警指标体系的所有计算逻辑
"""

import logging

logger = logging.getLogger(__name__)


class ETFFlowMetrics:
    """ETF资金流向指标"""

    def __init__(
        self,
        daily_net_inflow,
        consecutive_outflow_days,
        weekly_share_change_pct,
        broad_vs_thematic,
        total_broad_outflow_5d,
        alert_level,
    ):
        self.daily_net_inflow = daily_net_inflow  # 单日净流入(亿元)
        self.consecutive_outflow_days = consecutive_outflow_days  # 连续净流出天数
        self.weekly_share_change_pct = weekly_share_change_pct  # 单周份额变化率
        self.broad_vs_thematic = broad_vs_thematic  # 宽基vs行业流向关系
        self.total_broad_outflow_5d = total_broad_outflow_5d  # 近5日宽基总流出
        self.alert_level = alert_level  # normal | yellow | red


class InvestorStructureMetrics:
    """投资者结构指标"""

    def __init__(
        self, institution_net, retail_net, big_household_net, signal_type, description
    ):
        self.institution_net = institution_net  # 机构净流入
        self.retail_net = retail_net  # 散户净流入
        self.big_household_net = big_household_net  # 大户净流入
        self.signal_type = signal_type  # danger | opportunity | neutral
        self.description = description


class MarketPositionMetrics:
    """市场位置指标"""

    def __init__(
        self,
        current_index,
        consecutive_rise_days,
        bias_rate,
        is_high_position,
        pe_ratio,
    ):
        self.current_index = current_index  # 当前指数点位
        self.consecutive_rise_days = consecutive_rise_days  # 连续上涨天数
        self.bias_rate = bias_rate  # 乖离率 (vs 20日均线)
        self.is_high_position = is_high_position  # 是否高位
        self.pe_ratio = pe_ratio  # 市盈率


class VolumePriceMetrics:
    """量价背离指标"""

    def __init__(self, divergence_type, volume_trend, price_trend, description):
        self.divergence_type = (
            divergence_type  # top_divergence | bottom_divergence | none
        )
        self.volume_trend = volume_trend  # increasing | decreasing | flat
        self.price_trend = price_trend  # rising | falling | flat
        self.description = description


class IndicatorCalculator:
    """指标计算器"""

    def __init__(self, thresholds):
        self.thresholds = thresholds

    def calc_etf_flow_metrics(self, broad_df, thematic_df=None):
        """
        计算ETF资金流向指标
        broad_df: 宽基ETF流向数据 (date, etf_code, net_inflow)
        thematic_df: 主题ETF流向数据 (可选)
        """
        # 处理空数据
        if broad_df.empty:
            logger.warning("ETF流向数据为空，返回默认值")
            return ETFFlowMetrics(
                daily_net_inflow=0.0,
                consecutive_outflow_days=0,
                weekly_share_change_pct=0.0,
                broad_vs_thematic="unknown",
                total_broad_outflow_5d=0.0,
                alert_level="normal",
            )

        # 按日期聚合所有宽基ETF
        daily_broad = broad_df.groupby("date")["net_inflow"].sum().reset_index()
        daily_broad = daily_broad.sort_values("date").reset_index(drop=True)

        latest = daily_broad.iloc[-1]
        daily_net = latest["net_inflow"]

        # 计算连续净流出天数
        consecutive = 0
        for i in range(len(daily_broad) - 1, -1, -1):
            if daily_broad.iloc[i]["net_inflow"] < 0:
                consecutive += 1
            else:
                break

        # 近5日总流出
        last5 = daily_broad.tail(5)["net_inflow"].sum()

        # 单周份额变化 (用近5日流向/估算总份额)
        # 假设宽基ETF总份额约2000亿份，每份约4元
        estimated_total = 2000 * 4  # 约8000亿
        weekly_change_pct = abs(last5) / estimated_total if estimated_total > 0 else 0

        # 宽基vs行业关系
        broad_vs_thematic = "unknown"
        if thematic_df is not None and not thematic_df.empty:
            latest_broad = daily_broad.tail(1)["net_inflow"].values[0]
            latest_thematic = thematic_df[
                thematic_df["date"] == thematic_df["date"].max()
            ]["net_inflow"].sum()

            if latest_broad < -50 and latest_thematic > 20:
                broad_vs_thematic = "broad_out_thematic_in"  # 结构迁移
            elif latest_broad < -50 and latest_thematic < -10:
                broad_vs_thematic = "all_outflow"  # 全面流出
            elif latest_broad > 50 and latest_thematic > 20:
                broad_vs_thematic = "all_inflow"  # 同步流入
            else:
                broad_vs_thematic = "mixed"

        # 预警等级
        th = self.thresholds["etf_outflow"]
        con_th = self.thresholds["consecutive_outflow"]
        wk_th = self.thresholds["weekly_decline"]

        alert = "normal"
        if (
            daily_net < -th["red"]
            or consecutive >= con_th["red"]
            or weekly_change_pct > wk_th["red"]
        ):
            alert = "red"
        elif (
            daily_net < -th["yellow"]
            or consecutive >= con_th["yellow"]
            or weekly_change_pct > wk_th["yellow"]
        ):
            alert = "yellow"

        return ETFFlowMetrics(
            daily_net_inflow=round(daily_net, 2),
            consecutive_outflow_days=consecutive,
            weekly_share_change_pct=round(weekly_change_pct * 100, 2),
            broad_vs_thematic=broad_vs_thematic,
            total_broad_outflow_5d=round(last5, 2),
            alert_level=alert,
        )

    def calc_investor_structure(self, investor_df):
        """计算投资者结构指标"""
        # 处理空数据
        if investor_df.empty:
            logger.warning("投资者结构数据为空，返回默认值")
            return InvestorStructureMetrics(
                institution_net=0.0,
                retail_net=0.0,
                big_household_net=0.0,
                signal_type="neutral",
                description="投资者结构数据暂缺",
            )

        latest = investor_df.iloc[-1]

        inst = latest["institution"]
        retail = latest["retail"]
        big = latest["big_household"]

        # 判断信号类型
        th = self.thresholds["institution_sell"]
        ret_th = self.thresholds["retail_buy"]

        signal = "neutral"
        desc = "资金流向平衡"

        if inst < -th["red"] and retail > ret_th["red"]:
            signal = "danger"
            desc = "机构大幅净卖出{:.0f}亿，散户净买入{:.0f}亿 → 典型顶部结构".format(
                abs(inst), retail
            )
        elif inst < -th["yellow"] and retail > ret_th["yellow"]:
            signal = "caution"
            desc = "机构净卖出{:.0f}亿，散户净买入{:.0f}亿 → 警惕".format(
                abs(inst), retail
            )
        elif inst > th["yellow"] and retail < -ret_th["yellow"]:
            signal = "opportunity"
            desc = "机构净买入{:.0f}亿，散户净卖出{:.0f}亿 → 机构低位吸筹".format(
                inst, abs(retail)
            )

        return InvestorStructureMetrics(
            institution_net=round(inst, 2),
            retail_net=round(retail, 2),
            big_household_net=round(big, 2),
            signal_type=signal,
            description=desc,
        )

    def calc_market_position(self, index_df, pe_ratio=None):
        """计算市场位置指标"""
        # 处理空数据
        if index_df.empty:
            logger.warning("指数数据为空，返回默认值")
            return MarketPositionMetrics(
                current_index=0.0,
                consecutive_rise_days=0,
                bias_rate=0.0,
                is_high_position=False,
                pe_ratio=pe_ratio,
            )

        df = index_df.sort_values("date").reset_index(drop=True)
        current = df.iloc[-1]["close"]

        # 计算连续上涨天数
        consecutive_rise = 0
        for i in range(len(df) - 1, 0, -1):
            if df.iloc[i]["close"] > df.iloc[i - 1]["close"]:
                consecutive_rise += 1
            else:
                break

        # 计算乖离率 (vs 20日均线)
        ma20 = df["close"].tail(20).mean()
        bias = (current - ma20) / ma20 if ma20 > 0 else 0

        # 是否高位 (基于配置阈值)
        is_high = current > self.thresholds.get("high_threshold", 4200) or bias > 0.05

        return MarketPositionMetrics(
            current_index=round(current, 2),
            consecutive_rise_days=consecutive_rise,
            bias_rate=round(bias * 100, 2),
            is_high_position=is_high,
            pe_ratio=pe_ratio,
        )

    def calc_volume_price_divergence(self, index_df):
        """计算量价背离指标"""
        df = index_df.sort_values("date").reset_index(drop=True)

        if len(df) < 10:
            return VolumePriceMetrics("none", "flat", "flat", "数据不足")

        # 近5日 vs 前5日
        recent = df.tail(5)
        previous = df.iloc[-10:-5]

        price_change = (
            recent["close"].iloc[-1] - previous["close"].iloc[-1]
        ) / previous["close"].iloc[-1]
        vol_change = (
            recent["volume"].mean() / previous["volume"].mean() - 1
            if previous["volume"].mean() > 0
            else 0
        )

        price_trend = (
            "rising"
            if price_change > 0.01
            else "falling"
            if price_change < -0.01
            else "flat"
        )
        vol_trend = (
            "increasing"
            if vol_change > 0.1
            else "decreasing"
            if vol_change < -0.1
            else "flat"
        )

        divergence = "none"
        desc = "量价形态正常"

        if price_trend == "rising" and vol_trend == "decreasing":
            divergence = "top_divergence"
            desc = "量价顶背离：指数上涨但成交量缩减，动能衰竭"
        elif price_trend == "falling" and vol_trend == "increasing":
            divergence = "bottom_panic"
            desc = "放量下跌：恐慌盘杀出，市场进入寻底阶段"
        elif price_trend == "rising" and vol_trend == "increasing":
            desc = "量增价涨：上涨趋势稳健"

        return VolumePriceMetrics(divergence, vol_trend, price_trend, desc)

    def calc_northbound_signal(self, north_df):
        """计算北向资金信号"""
        # 处理空数据
        if north_df.empty:
            logger.warning("北向资金数据为空，返回默认值")
            return {
                "latest": 0.0,
                "last5_sum": 0.0,
                "alert_level": "normal",
                "description": "北向资金数据暂缺",
            }

        latest = north_df.iloc[-1]["net_inflow"]
        last5_sum = north_df.tail(5)["net_inflow"].sum()

        th = self.thresholds["northbound_outflow"]

        alert = "normal"
        desc = "北向资金流入正常"

        if latest < -th["red"] or last5_sum < -th["red"] * 2:
            alert = "red"
            desc = "北向资金大幅撤离：单日{:.1f}亿，5日共{:.1f}亿".format(
                latest, last5_sum
            )
        elif latest < -th["yellow"] or last5_sum < -th["yellow"] * 2:
            alert = "yellow"
            desc = "北向资金持续流出：单日{:.1f}亿，5日共{:.1f}亿".format(
                latest, last5_sum
            )

        return {
            "latest": round(latest, 2),
            "last5_sum": round(last5_sum, 2),
            "alert_level": alert,
            "description": desc,
        }
