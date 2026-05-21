"""五维评分系统 V2.2 — 龙虎榜数据 + 统一缺失提示

核心设计：
1. 每个维度独立评分 (0-100)，仅在数据可用时参与计算
2. 数据缺失的维度：score=None, weight=0
3. 可用维度权重按比例重新归一化
4. 所有非全维度可用的场景统一提示格式：
   "⚠️ 部分数据缺失（具体维度），基于 X/5 维度评分，参考价值有限/极有限"
5. 投资者结构维度支持传统数据 + 龙虎榜机构席位数据两种来源
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from core.config import ScoringConfig

logger = logging.getLogger(__name__)


class MarketScorer:
    """市场评分器 — V2.2 龙虎榜版

    五维评分体系，支持维度缺失时的动态权重重分配。
    缺失的维度权重归零，可用维度按比例重新归一化。
    """

    DIM_NAMES = {
        "market_position": "市场位置",
        "policy_event": "政策事件",
        "etf_flow": "ETF资金流向",
        "investor_structure": "投资者结构",
        "volume_price": "量价关系",
    }

    # 各维度的中文简称（用于提示）
    DIM_SHORT = {
        "market_position": "市场位置",
        "policy_event": "政策",
        "etf_flow": "ETF流向",
        "investor_structure": "投资者结构",
        "volume_price": "量价",
    }

    def __init__(self, config: ScoringConfig | None = None) -> None:
        self.config = config
        self.base_weights = {
            "market_position": 0.20,
            "policy_event": 0.15,
            "etf_flow": 0.30,
            "investor_structure": 0.20,
            "volume_price": 0.15,
        }

        if config and config.weights:
            self.base_weights.update(config.weights)

        total = sum(self.base_weights.values())
        if abs(total - 1.0) > 0.01:
            logger.warning(f"权重和为 {total:.3f}，自动归一化")
            factor = 1.0 / total
            self.base_weights = {k: round(v * factor, 4) for k, v in self.base_weights.items()}

        self.thresholds = {
            "danger": getattr(config, "danger", 80) if config else 80,
            "warning": getattr(config, "warning", 60) if config else 60,
            "caution": getattr(config, "caution", 40) if config else 40,
        }

    # ───────────────────────────── 各维度评分 ─────────────────────────────

    def score_market_position(self, index_data: pd.DataFrame) -> float | None:
        """市场位置评分 (0-100)，数据不足返回 None"""
        if index_data.empty or len(index_data) < 2:
            return None

        df = index_data.copy()
        latest = df.iloc[-1]
        score = 50.0

        if "indicator_high" in latest and latest["indicator_high"]:
            score += 20

        if "indicator_consecutive_rise" in latest:
            days = min(int(latest["indicator_consecutive_rise"]), 10)
            score += days * 2

        if "indicator_consecutive_decline" in latest:
            days = min(int(latest["indicator_consecutive_decline"]), 7)
            score -= days * 1.5

        if "indicator_weekly_decline" in latest:
            decline = latest["indicator_weekly_decline"]
            if isinstance(decline, (int, float)) and not np.isnan(decline):
                score += max(-10, min(20, decline * 200))

        return max(0, min(100, score))

    def score_policy_event(self, policy_scores: dict[str, float] | None = None) -> float | None:
        """政策事件评分 — 用户未输入则返回 None（不伪造）"""
        if not policy_scores:
            return None
        base = sum(policy_scores.values()) / len(policy_scores)
        return max(0, min(100, base))

    def score_etf_flow(self, etf_data: pd.DataFrame) -> float | None:
        """ETF 资金流向评分 (0-100)"""
        if etf_data.empty:
            return None

        df = etf_data.copy()
        score = 50.0

        latest = df.iloc[-1] if not df.empty else None
        if latest is not None and "net_inflow" in latest:
            flow = latest["net_inflow"]
            if isinstance(flow, (int, float)) and not np.isnan(flow):
                score += max(-15, min(30, -flow * 0.1))

        outflow_days = 0
        for val in reversed(df["net_inflow"].values):
            if val < 0:
                outflow_days += 1
            else:
                break
        score += outflow_days * 3

        if len(df) >= 5:
            weekly_sum = df["net_inflow"].tail(5).sum()
            if isinstance(weekly_sum, (int, float)) and not np.isnan(weekly_sum):
                score += max(-10, min(20, -weekly_sum * 0.02))

        return max(0, min(100, score))

    def score_investor_structure(
        self,
        investor_data: pd.DataFrame,
        lhb_data: pd.DataFrame | None = None,
    ) -> tuple[float | None, str]:
        """投资者结构评分 (0-100) — 支持传统数据或龙虎榜数据

        Returns:
            (score, source_note) — source_note 标注数据来源
        """
        # 优先使用传统投资者结构数据
        if not investor_data.empty:
            score = self._score_from_investor_df(investor_data)
            return score, "传统资金流向数据"

        # 次选：使用龙虎榜机构席位数据
        if lhb_data is not None and not lhb_data.empty:
            score = self._score_from_lhb_df(lhb_data)
            return score, "龙虎榜机构席位数据"

        return None, ""

    def _score_from_investor_df(self, df: pd.DataFrame) -> float | None:
        """从传统投资者结构 DataFrame 评分"""
        df = df.copy()
        score = 50.0
        latest = df.iloc[-1] if not df.empty else None
        if latest is None:
            return None

        if "institution" in latest:
            inst = latest["institution"]
            if isinstance(inst, (int, float)) and not np.isnan(inst):
                score += max(-10, min(25, -inst * 0.02))

        if "retail" in latest:
            retail = latest["retail"]
            if isinstance(retail, (int, float)) and not np.isnan(retail):
                score += max(-5, min(20, retail * 0.015))

        if "big_household" in latest:
            big = latest["big_household"]
            if isinstance(big, (int, float)) and not np.isnan(big):
                score += max(-5, min(15, -big * 0.01))

        if "indicator_retail_ratio" in latest and "indicator_inst_ratio" in latest:
            rr = latest["indicator_retail_ratio"]
            ir = latest["indicator_inst_ratio"]
            if isinstance(rr, (int, float)) and isinstance(ir, (int, float)) and ir > 0:
                score += min(15, (rr / ir) * 5)

        return max(0, min(100, score))

    def _score_from_lhb_df(self, df: pd.DataFrame) -> float | None:
        """从龙虎榜机构席位数据评分

        基于机构席位净买入额判断机构资金动向：
        - 机构大幅净买入 → 分数低（机构看好，风险小）
        - 机构大幅净卖出 → 分数高（机构撤离，风险大）
        """
        if df.empty or "institution_net" not in df.columns:
            return None

        score = 50.0
        latest = df.iloc[-1]

        # 最新机构净买入
        inst_net = latest.get("institution_net")
        if isinstance(inst_net, (int, float)) and not np.isnan(inst_net):
            # 机构净卖出越多，分数越高（风险越大）
            score += max(-20, min(30, -inst_net * 2))

        # 近5日机构净买入趋势
        if len(df) >= 5:
            recent_net = df["institution_net"].tail(5).sum()
            if isinstance(recent_net, (int, float)) and not np.isnan(recent_net):
                score += max(-15, min(20, -recent_net * 0.5))

        # 机构参与度（机构净额占总净额比例）
        if "total_net" in latest:
            total_net = latest["total_net"]
            if isinstance(total_net, (int, float)) and total_net != 0 and not np.isnan(total_net):
                inst_ratio = inst_net / total_net if isinstance(inst_net, (int, float)) else 0
                if isinstance(inst_ratio, (int, float)) and not np.isnan(inst_ratio):
                    # 机构占比越高且净卖出 → 分数越高
                    score += max(-10, min(15, -inst_ratio * 20))

        return max(0, min(100, score))

    def score_volume_price(
        self, index_data: pd.DataFrame, margin_data: pd.DataFrame | None = None,
    ) -> float | None:
        """量价关系评分 (0-100)"""
        if index_data.empty:
            return None

        df = index_data.copy()
        score = 50.0
        latest = df.iloc[-1] if not df.empty else None
        if latest is None:
            return None

        if "indicator_volume_price_drop" in latest and latest["indicator_volume_price_drop"]:
            score += 15

        if "indicator_price_drop_volume_up" in latest and latest["indicator_price_drop_volume_up"]:
            score -= 5

        if "indicator_daily_decline" in latest:
            decline = latest["indicator_daily_decline"]
            if isinstance(decline, (int, float)) and not np.isnan(decline):
                score += max(-10, min(25, -decline * 500))

        if margin_data is not None and not margin_data.empty:
            lm = margin_data.iloc[-1]
            if "indicator_margin_change" in lm:
                change = lm["indicator_margin_change"]
                if isinstance(change, (int, float)) and not np.isnan(change):
                    score += max(-10, min(20, -change * 0.01))

        return max(0, min(100, score))

    # ───────────────────────────── 动态权重重分配 ─────────────────────────────

    @staticmethod
    def redistribute_weights(
        weights: dict[str, float],
        availability: dict[str, bool],
    ) -> dict[str, float]:
        """根据数据可用性动态重分配权重"""
        available_weights = {
            k: v for k, v in weights.items() if availability.get(k, False)
        }

        if not available_weights:
            return {k: 0.0 for k in weights}

        total = sum(available_weights.values())
        if total == 0:
            return {k: 0.0 for k in weights}

        redistributed = {}
        for k in weights:
            if availability.get(k, False):
                redistributed[k] = round(weights[k] / total, 4)
            else:
                redistributed[k] = 0.0

        return redistributed

    # ───────────────────────────── 统一缺失提示生成 ─────────────────────────────

    def _build_disclaimer(
        self,
        availability: dict[str, bool],
        available_count: int,
        investor_source: str = "",
    ) -> str:
        """生成统一格式的数据完整性声明

        所有非场景A（5/5可用）都包含：
        "⚠️ 部分数据缺失（具体维度），基于 X/5 维度评分，参考价值有限/极有限"
        """
        available_dims = [self.DIM_NAMES[k] for k, v in availability.items() if v]
        missing_dims = [self.DIM_NAMES[k] for k, v in availability.items() if not v]

        if available_count == 5:
            investor_note = f"（投资者结构：{investor_source}）" if investor_source else ""
            return f"✅ 五维数据完整{investor_note}，评分基于全部可用指标，参考价值高"

        missing_str = "、".join(missing_dims) if missing_dims else "未知维度"

        if available_count >= 3:
            return (
                f"⚠️ 部分数据缺失（{missing_str}），"
                f"基于 {available_count}/5 个维度评分，参考价值有限"
            )
        elif available_count >= 1:
            return (
                f"⚠️ 大量数据缺失（{missing_str}），"
                f"仅基于 {available_count}/5 个维度评分，参考价值极有限，建议补充数据"
            )
        else:
            return "❌ 所有维度数据均缺失，无法进行评分"

    # ───────────────────────────── 汇总评分 ─────────────────────────────

    def calculate(
        self,
        index_data: pd.DataFrame,
        etf_data: pd.DataFrame,
        investor_data: pd.DataFrame,
        lhb_data: pd.DataFrame | None = None,
        policy_scores: dict | None = None,
        margin_data: pd.DataFrame | None = None,
    ) -> dict:
        """计算综合评分 — V2.2 龙虎榜版

        Returns:
            包含评分结果、数据可用性、数据来源标注的字典
        """
        # 1. 逐维度评分（投资者结构支持两种数据来源）
        raw_scores = {
            "market_position": self.score_market_position(index_data),
            "policy_event": self.score_policy_event(policy_scores),
            "etf_flow": self.score_etf_flow(etf_data),
            "investor_structure": None,
            "volume_price": self.score_volume_price(index_data, margin_data),
        }

        # 投资者结构评分（支持龙虎榜数据）
        investor_score, investor_source = self.score_investor_structure(
            investor_data, lhb_data
        )
        raw_scores["investor_structure"] = investor_score

        # 2. 确定可用性
        availability = {k: v is not None for k, v in raw_scores.items()}
        available_count = sum(availability.values())

        # 3. 动态权重重分配
        final_weights = self.redistribute_weights(self.base_weights, availability)

        # 4. 加权总分
        total_score = 0.0
        for dim, score in raw_scores.items():
            if score is not None:
                total_score += score * final_weights[dim]

        total_score = round(total_score, 1) if available_count > 0 else 0.0

        # 5. 调整概率（维度不足时打折）
        if available_count == 0:
            adjustment_probability = 0.0
        elif available_count < 3:
            discount = available_count / 5.0
            adjustment_probability = round(total_score * 1.2 * discount, 1)
        else:
            adjustment_probability = round(total_score * 1.2, 1)
        adjustment_probability = min(100, adjustment_probability)

        # 6. 生成行动建议
        action, action_level, reasons = self._generate_action(
            total_score, raw_scores, availability, available_count
        )

        # 7. 统一格式的免责声明（V2.2 核心改进）
        disclaimer = self._build_disclaimer(availability, available_count, investor_source)

        return {
            "total_score": total_score,
            "adjustment_probability": adjustment_probability,
            "dimension_scores": {k: round(v, 1) if v is not None else None for k, v in raw_scores.items()},
            "dimension_weights": final_weights,
            "base_weights": self.base_weights,
            "availability": availability,
            "available_count": available_count,
            "missing_count": 5 - available_count,
            "available_dimensions": [self.DIM_NAMES[k] for k, v in availability.items() if v],
            "missing_dimensions": [self.DIM_NAMES[k] for k, v in availability.items() if not v],
            "action": action,
            "action_level": action_level,
            "reasons": reasons,
            "disclaimer": disclaimer,
            "investor_source": investor_source,  # 标注投资者结构数据来源
        }

    def _generate_action(
        self,
        score: float,
        dimension_scores: dict[str, float | None],
        availability: dict[str, bool],
        available_count: int,
    ) -> tuple[str, str, list]:
        """生成行动建议"""
        reasons = []

        # 数据不足警告（统一提示）
        if available_count == 0:
            return (
                "所有数据源均不可用，无法进行风险评估。请检查网络连接和数据源配置",
                "unknown",
                ["❌ 无任何维度数据可用"],
            )

        if available_count < 3:
            missing_names = [
                self.DIM_SHORT[k] for k, v in availability.items() if not v
            ]
            reasons.append(
                f"⚠️ 仅 {available_count}/5 个维度有数据（缺失：{', '.join(missing_names)}），"
                f"评分参考价值有限"
            )

        # 各维度风险分析
        for dim, sc in dimension_scores.items():
            if sc is not None and sc >= 70:
                reasons.append(f"{self.DIM_NAMES[dim]} 维度触发高风险 ({sc:.0f}分)")

        if availability.get("etf_flow") and dimension_scores.get("etf_flow", 0) and dimension_scores["etf_flow"] >= 60:
            reasons.append("ETF 出现显著净流出")

        if availability.get("investor_structure") and dimension_scores.get("investor_structure", 0) and dimension_scores["investor_structure"] >= 60:
            reasons.append("机构/大户资金流出迹象")

        if availability.get("market_position") and dimension_scores.get("market_position", 0) and dimension_scores["market_position"] >= 70:
            reasons.append("市场处于高位区间")

        if availability.get("volume_price") and dimension_scores.get("volume_price", 0) and dimension_scores["volume_price"] >= 65:
            reasons.append("量价关系异常")

        # 分级建议
        if score >= self.thresholds["danger"]:
            return (
                "建议立即减少 ETF 持仓，设置止损",
                "danger",
                reasons or ["综合评分触发高危阈值"],
            )
        elif score >= self.thresholds["warning"]:
            return (
                "建议降低仓位，监控资金流向",
                "warning",
                reasons or ["综合评分触发预警阈值"],
            )
        elif score >= self.thresholds["caution"]:
            return (
                "建议保持关注，暂停加仓",
                "caution",
                reasons or ["综合评分触发关注阈值"],
            )
        else:
            return (
                "当前风险较低，可正常持有",
                "stable",
                reasons or ["综合评分处于安全区间"],
            )

    def get_dimension_details(self) -> dict:
        """获取各维度说明"""
        return {
            "market_position": {
                "name": "市场位置",
                "weight": self.base_weights["market_position"],
                "description": "市场处于高位/低位 + 连涨/连跌天数",
            },
            "policy_event": {
                "name": "政策事件",
                "weight": self.base_weights["policy_event"],
                "description": "宏观政策 + 流动性 + IPO/减持节奏（需手动输入）",
            },
            "etf_flow": {
                "name": "ETF 资金流向",
                "weight": self.base_weights["etf_flow"],
                "description": "ETF 净流出额 + 连续流出天数 + 周跌幅",
            },
            "investor_structure": {
                "name": "投资者结构",
                "weight": self.base_weights["investor_structure"],
                "description": "机构卖出 + 大户进出 + 散户买入（支持龙虎榜机构席位数据）",
            },
            "volume_price": {
                "name": "量价关系",
                "weight": self.base_weights["volume_price"],
                "description": "量价齐跌 + 量价背离 + 跌幅 + 两融变化",
            },
        }
