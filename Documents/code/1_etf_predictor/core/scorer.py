# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

"""
五步法评分决策系统
将四维指标综合为0-100分的调整概率评分
"""
import numpy as np


class ScoreResult:
    """评分结果"""

    def __init__(
        self,
        total_score,
        adjustment_probability,
        action,
        action_level,
        dimension_scores,
        reasons,
    ):
        self.total_score = total_score  # 0-100 总分
        self.adjustment_probability = adjustment_probability  # 调整概率 %
        self.action = action  # 建议动作
        self.action_level = action_level  # normal | caution | warning | danger
        self.dimension_scores = dimension_scores  # 各维度得分
        self.reasons = reasons  # 评分理由


class Scorer:
    """综合评分器"""

    def __init__(self, weights, thresholds):
        self.weights = weights
        self.thresholds = thresholds

    def score(
        self,
        etf_metrics,
        investor_metrics,
        market_metrics,
        vp_metrics,
        northbound,
        policy_events=None,
    ):
        """
        执行五维度评分
        每个维度 0-100分，分数越高越危险（调整概率越高）
        """
        if policy_events is None:
            policy_events = []
        reasons = []
        dim_scores = {}

        # ========== 维度1: 市场位置 (0-100) ==========
        score_pos = self._score_market_position(market_metrics)
        dim_scores["market_position"] = score_pos
        if market_metrics.is_high_position:
            reasons.append(
                "市场处于高位(点位{}, 乖离率{}%)".format(
                    market_metrics.current_index, market_metrics.bias_rate
                )
            )

        # ========== 维度2: 政策/事件 (0-100) ==========
        score_policy = self._score_policy(policy_events, market_metrics)
        dim_scores["policy_event"] = score_policy
        for event in policy_events:
            reasons.append("政策/事件风险: {}".format(event))

        # ========== 维度3: ETF流向 (0-100) 权重最高 ==========
        score_etf = self._score_etf_flow(etf_metrics)
        dim_scores["etf_flow"] = score_etf
        if etf_metrics.alert_level == "red":
            reasons.append(
                "宽基ETF红色预警: 单日净流出{:.1f}亿，连续{}日流出".format(
                    abs(etf_metrics.daily_net_inflow),
                    etf_metrics.consecutive_outflow_days,
                )
            )
        elif etf_metrics.alert_level == "yellow":
            reasons.append(
                "宽基ETF黄色预警: 连续{}日净流出".format(
                    etf_metrics.consecutive_outflow_days
                )
            )

        if etf_metrics.broad_vs_thematic == "broad_out_thematic_in":
            reasons.append("结构迁移: 宽基ETF流出但主题ETF流入 → 调仓非全面撤离")
            score_etf *= 0.7  # 结构迁移降低危险程度
        elif etf_metrics.broad_vs_thematic == "all_outflow":
            reasons.append("全面流出: 宽基+主题ETF同步净流出 → 资金离场")
            score_etf = min(100, score_etf * 1.2)

        # ========== 维度4: 投资者结构 (0-100) ==========
        score_inv = self._score_investor_structure(investor_metrics)
        dim_scores["investor_structure"] = score_inv
        reasons.append(investor_metrics.description)

        # 北向资金作为投资者结构的补充
        if northbound["alert_level"] == "red":
            score_inv = min(100, score_inv + 15)
            reasons.append("北向资金红色预警: {}".format(northbound["description"]))
        elif northbound["alert_level"] == "yellow":
            score_inv = min(100, score_inv + 8)
            reasons.append("北向资金黄色预警: {}".format(northbound["description"]))

        # ========== 维度5: 量价背离 (0-100) ==========
        score_vp = self._score_volume_price(vp_metrics)
        dim_scores["volume_price"] = score_vp
        if vp_metrics.divergence_type == "top_divergence":
            reasons.append("顶背离信号: {}".format(vp_metrics.description))
        elif vp_metrics.divergence_type == "bottom_divergence":
            reasons.append("底背离信号: {}".format(vp_metrics.description))
            score_vp = max(0, score_vp - 30)  # 底背离降低危险分
        elif vp_metrics.divergence_type == "heavy_volume_flat":
            reasons.append("变盘前兆: {}".format(vp_metrics.description))

        # ========== 加权总分 ==========
        total = 0
        for dim, weight in self.weights.items():
            total += dim_scores.get(dim, 50) * weight

        total = round(np.clip(total, 0, 100), 1)

        # ========== 调整概率映射 ==========
        # 使用Sigmoid映射，让分数更敏感于极端值
        prob = round(100 / (1 + np.exp(-0.08 * (total - 50))), 1)

        # ========== 决策建议 ==========
        action, level = self._decide_action(total, prob)

        return ScoreResult(
            total_score=total,
            adjustment_probability=prob,
            action=action,
            action_level=level,
            dimension_scores={k: round(v, 1) for k, v in dim_scores.items()},
            reasons=reasons,
        )

    def _score_market_position(self, m):
        """市场位置评分"""
        score = 30  # 基础分

        if m.is_high_position:
            score += 25
        if m.consecutive_rise_days >= 10:
            score += min(25, m.consecutive_rise_days * 2)
        if m.bias_rate > 5:
            score += 15
        elif m.bias_rate > 3:
            score += 8
        elif m.bias_rate < -3:
            score -= 10  # 低位扣分（降低危险度）

        if m.pe_ratio and m.pe_ratio > 14:
            score += 10

        return np.clip(score, 0, 100)

    def _score_policy(self, events, m):
        """政策事件评分"""
        score = 20  # 基础分

        # 根据事件关键词打分
        risk_keywords = ["收紧", "上调", "监管", "风险", "停牌", "限制", "降温"]
        support_keywords = ["宽松", "降准", "降息", "支持", "鼓励", "活跃"]

        for event in events:
            if any(kw in event for kw in risk_keywords):
                score += 20
            if any(kw in event for kw in support_keywords):
                score -= 15

        # 无事件时根据市场位置给分
        if not events:
            if m.is_high_position:
                score += 10  # 高位时默认风险较高

        return np.clip(score, 0, 100)

    def _score_etf_flow(self, e):
        """ETF流向评分"""
        score = 20

        # 单日流出量打分
        if e.daily_net_inflow < -300:
            score += 35
        elif e.daily_net_inflow < -100:
            score += 25
        elif e.daily_net_inflow < -50:
            score += 15
        elif e.daily_net_inflow > 100:
            score -= 10  # 流入降低危险

        # 连续性打分
        if e.consecutive_outflow_days >= 14:
            score += 25
        elif e.consecutive_outflow_days >= 7:
            score += 20
        elif e.consecutive_outflow_days >= 3:
            score += 10

        # 周份额降幅
        if e.weekly_share_change_pct > 15:
            score += 15
        elif e.weekly_share_change_pct > 10:
            score += 10

        # 5日累计流出
        if e.total_broad_outflow_5d < -500:
            score += 10

        return np.clip(score, 0, 100)

    def _score_investor_structure(self, inv):
        """投资者结构评分"""
        score = 30

        if inv.signal_type == "danger":
            score += 40
        elif inv.signal_type == "caution":
            score += 25
        elif inv.signal_type == "opportunity":
            score -= 20

        return np.clip(score, 0, 100)

    def _score_volume_price(self, vp):
        """量价背离评分"""
        score = 40

        if vp.divergence_type == "top_divergence":
            score += 40
        elif vp.divergence_type == "heavy_volume_flat":
            score += 20
        elif vp.divergence_type == "bottom_panic":
            score += 15

        if vp.volume_trend == "increasing" and vp.price_trend == "rising":
            score -= 20

        return np.clip(score, 0, 100)

    def _decide_action(self, score, prob):
        """决策引擎"""
        th = self.thresholds

        if score >= th["danger"]:
            return "立即执行赎回，保留极低仓位", "danger"
        elif score >= th["warning"]:
            return "建议分批赎回，显著降低风险敞口", "warning"
        elif score >= th["caution"]:
            return "谨慎持有，停止新增申购", "caution"
        else:
            return "正常持有，密切观察指标变化", "normal"
