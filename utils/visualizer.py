# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

"""
可视化模块
生成同花顺风格红绿柱图、评分仪表盘、历史回溯图
"""
import os

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch


# 配置中文字体 (macOS)
def _get_chinese_font():
    paths = [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/Library/Fonts/STHeiti Light.ttc",
    ]
    for p in paths:
        if os.path.exists(p):
            return fm.FontProperties(fname=p)
    return None


CHINESE_FONT = _get_chinese_font()
if CHINESE_FONT:
    plt.rcParams["font.sans-serif"] = [CHINESE_FONT.get_name()]
    plt.rcParams["axes.unicode_minus"] = False


class Visualizer:
    """ETF预警可视化器"""

    def __init__(self, output_dir="./output"):
        self.output_dir = output_dir
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

    def plot_etf_flow_bars(self, broad_df, index_df, save_path=None):
        """
        绘制同花顺风格的宽基ETF净流入红绿柱图
        叠加指数走势
        """
        # 按日期聚合宽基ETF总流向
        daily_flow = broad_df.groupby("date")["net_inflow"].sum().reset_index()
        daily_flow = daily_flow.sort_values("date").tail(30)  # 近30日

        # 对齐指数数据
        index_df = index_df.sort_values("date").tail(30)

        fig, axes = plt.subplots(
            2, 1, figsize=(14, 8), gridspec_kw={"height_ratios": [2, 1]}
        )

        # 上图: 指数走势
        ax1 = axes[0]
        ax1.plot(
            index_df["date"],
            index_df["close"],
            color=str("#f57c00"),
            linewidth=2,
            label="上证指数",
        )
        ax1.fill_between(
            index_df["date"], index_df["close"], alpha=0.1, color=str("#f57c00")
        )
        ax1.set_ylabel("指数点位", fontsize=12, fontproperties=CHINESE_FONT)
        ax1.set_title(
            "宽基ETF资金流向与指数走势",
            fontsize=16,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )
        leg = ax1.legend(loc="upper left")
        if CHINESE_FONT:
            for text in leg.get_texts():
                text.set_fontproperties(CHINESE_FONT)
        ax1.grid(True, alpha=0.3)

        # 下图: ETF净流入红绿柱
        ax2 = axes[1]
        colors = [
            str("#ef5350") if x < 0 else str("#66bb6a")
            for x in daily_flow["net_inflow"]
        ]
        ax2.bar(
            daily_flow["date"],
            daily_flow["net_inflow"],
            color=colors,
            width=0.8,
            alpha=0.85,
        )
        ax2.axhline(y=0, color=str("#333333"), linewidth=0.8)
        ax2.axhline(
            y=-300,
            color=str("#c62828"),
            linestyle="--",
            linewidth=1,
            alpha=0.7,
            label="红色预警线 (-300亿)",
        )
        ax2.axhline(
            y=-50,
            color=str("#f9a825"),
            linestyle="--",
            linewidth=1,
            alpha=0.7,
            label="黄色预警线 (-50亿)",
        )
        ax2.set_ylabel("净流入 (亿元)", fontsize=12, fontproperties=CHINESE_FONT)
        ax2.set_xlabel("日期", fontsize=12, fontproperties=CHINESE_FONT)
        leg2 = ax2.legend(loc="lower left", fontsize=9)
        if CHINESE_FONT:
            for text in leg2.get_texts():
                text.set_fontproperties(CHINESE_FONT)
        ax2.grid(True, alpha=0.3, axis="y")

        plt.tight_layout()

        if save_path is None:
            save_path = os.path.join(self.output_dir, "etf_flow_bars.png")
        plt.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close()
        return save_path

    def plot_score_dashboard(self, score_result, save_path=None):
        """
        绘制评分仪表盘
        包含: 总评分圆环、五维度雷达图、决策矩阵
        """
        fig = plt.figure(figsize=(16, 10))

        # 颜色映射
        color_map = {
            "danger": str("#c62828"),
            "warning": str("#f57f17"),
            "caution": str("#f9a825"),
            "normal": str("#2e7d32"),
        }
        color = color_map.get(score_result.action_level, str("#333333"))

        # ========== 左侧: 总评分圆环 ==========
        ax1 = fig.add_subplot(2, 2, 1)
        score = score_result.total_score
        prob = score_result.adjustment_probability

        # 外环: 总分
        theta = np.linspace(0, 2 * np.pi, 100)
        r = 1.0
        ax1.plot(
            r * np.cos(theta), r * np.sin(theta), color=str("#e0e0e0"), linewidth=15
        )

        # 进度弧
        end_angle = -np.pi / 2 + (score / 100) * 2 * np.pi
        theta_fill = np.linspace(-np.pi / 2, end_angle, 100)
        ax1.plot(
            0.95 * np.cos(theta_fill),
            0.95 * np.sin(theta_fill),
            color=color,
            linewidth=15,
        )

        ax1.text(
            0,
            0.15,
            "{}".format(score),
            fontsize=48,
            ha="center",
            va="center",
            fontweight="bold",
            color=color,
        )
        ax1.text(
            0,
            -0.15,
            "/ 100",
            fontsize=14,
            ha="center",
            va="center",
            color=str("#999999"),
        )
        ax1.text(
            0,
            -0.35,
            "调整概率 {}%".format(prob),
            fontsize=14,
            ha="center",
            va="center",
            color=str("#666666"),
            fontproperties=CHINESE_FONT,
        )
        ax1.set_xlim(-1.3, 1.3)
        ax1.set_ylim(-1.3, 1.3)
        ax1.axis("off")
        ax1.set_title(
            "综合评分",
            fontsize=14,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )

        # ========== 右上: 五维度条形图 ==========
        ax2 = fig.add_subplot(2, 2, 2)
        dims = list(score_result.dimension_scores.keys())
        vals = list(score_result.dimension_scores.values())

        y_pos = np.arange(len(dims))
        bars = ax2.barh(y_pos, vals, color=[color] * len(dims), alpha=0.7, height=0.6)
        ax2.set_yticks(y_pos)
        ax2.set_yticklabels([d.replace("_", " ").title() for d in dims], fontsize=11)
        ax2.set_xlim(0, 100)
        ax2.set_xlabel("得分 (越高越危险)", fontsize=11, fontproperties=CHINESE_FONT)
        ax2.set_title(
            "五维度得分",
            fontsize=14,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )
        ax2.grid(True, alpha=0.3, axis="x")

        # 添加数值标签
        for bar, val in zip(bars, vals):
            ax2.text(
                val + 2,
                bar.get_y() + bar.get_height() / 2,
                "{:.1f}".format(val),
                va="center",
                fontsize=10,
                color=str("#333333"),
            )

        # ========== 左下: 决策矩阵 ==========
        ax3 = fig.add_subplot(2, 2, 3)
        ax3.set_xlim(0, 10)
        ax3.set_ylim(0, 10)
        ax3.axis("off")
        ax3.set_title(
            "决策矩阵",
            fontsize=14,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )

        decisions = [
            ("[RED] >80分", "减仓避险，降至半仓以下", str("#c62828")),
            ("[ORG] 60-80分", "停止加仓，收紧止损", str("#f57f17")),
            ("[YLW] 40-60分", "提高警惕，观察为主", str("#f9a825")),
            ("[GRN] <40分", "正常持仓，逢低布局", str("#2e7d32")),
        ]

        for i, (label, action, c) in enumerate(decisions):
            y = 8 - i * 2
            box = FancyBboxPatch(
                (0.5, y - 0.6),
                9,
                1.2,
                boxstyle="round,pad=0.1",
                facecolor=c,
                alpha=0.15,
                edgecolor=c,
                linewidth=2,
            )
            ax3.add_patch(box)
            ax3.text(
                1.0,
                y + 0.1,
                label,
                fontsize=12,
                fontweight="bold",
                color=c,
                va="center",
                fontproperties=CHINESE_FONT,
            )
            ax3.text(
                5.0,
                y + 0.1,
                action,
                fontsize=11,
                color=str("#333333"),
                va="center",
                fontproperties=CHINESE_FONT,
            )

        # 当前位置标记
        cur_y = 8 - self._get_decision_row(score) * 2
        ax3.annotate(
            "当前",
            xy=(0.3, cur_y),
            fontsize=12,
            fontweight="bold",
            color=color,
            ha="center",
            va="center",
            fontproperties=CHINESE_FONT,
            bbox=dict(
                boxstyle="circle", facecolor=str("white"), edgecolor=color, linewidth=2
            ),
        )

        # ========== 右下: 操作建议卡片 ==========
        ax4 = fig.add_subplot(2, 2, 4)
        ax4.set_xlim(0, 10)
        ax4.set_ylim(0, 10)
        ax4.axis("off")
        ax4.set_title(
            "今日操作建议",
            fontsize=14,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )

        card = FancyBboxPatch(
            (0.5, 1),
            9,
            7.5,
            boxstyle="round,pad=0.2",
            facecolor=color,
            alpha=0.1,
            edgecolor=color,
            linewidth=3,
        )
        ax4.add_patch(card)
        ax4.text(
            5,
            6.5,
            score_result.action,
            fontsize=16,
            fontweight="bold",
            color=color,
            ha="center",
            va="center",
            fontproperties=CHINESE_FONT,
        )
        ax4.text(
            5,
            4.5,
            "调整概率: {}%".format(prob),
            fontsize=14,
            color=str("#333333"),
            ha="center",
            va="center",
            fontproperties=CHINESE_FONT,
        )
        ax4.text(
            5,
            3.0,
            "评分理由摘要:",
            fontsize=12,
            fontweight="bold",
            color=str("#666666"),
            ha="center",
            fontproperties=CHINESE_FONT,
        )

        for i, reason in enumerate(score_result.reasons[:3]):
            ax4.text(
                5,
                2.2 - i * 0.6,
                "• {}...".format(reason[:40]),
                fontsize=10,
                color=str("#555555"),
                ha="center",
                va="center",
                fontproperties=CHINESE_FONT,
            )

        plt.tight_layout()
        if save_path is None:
            save_path = os.path.join(self.output_dir, "score_dashboard.png")
        plt.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close()
        return save_path

    def plot_backtest(self, history_scores, index_df, save_path=None):
        """
        历史回溯图: 评分与指数走势对比
        验证评分系统的有效性
        """
        fig, ax1 = plt.subplots(figsize=(14, 6))

        # 指数走势
        ax1.plot(
            index_df["date"],
            index_df["close"],
            color=str("#1976d2"),
            linewidth=2,
            label="上证指数",
        )
        ax1.set_ylabel(
            "指数点位", color=str("#1976d2"), fontsize=12, fontproperties=CHINESE_FONT
        )
        ax1.tick_params(axis="y", labelcolor=str("#1976d2"))
        ax1.grid(True, alpha=0.3)

        # 评分走势
        ax2 = ax1.twinx()
        ax2.fill_between(
            history_scores["date"],
            history_scores["score"],
            alpha=0.3,
            color=str("#c62828"),
            label="危险评分",
        )
        ax2.plot(
            history_scores["date"],
            history_scores["score"],
            color=str("#c62828"),
            linewidth=1.5,
        )
        ax2.axhline(
            y=80, color=str("#c62828"), linestyle="--", alpha=0.5, label="减仓线(80)"
        )
        ax2.axhline(
            y=60, color=str("#f57f17"), linestyle="--", alpha=0.5, label="警惕线(60)"
        )
        ax2.set_ylabel(
            "危险评分", color=str("#c62828"), fontsize=12, fontproperties=CHINESE_FONT
        )
        ax2.tick_params(axis="y", labelcolor=str("#c62828"))
        ax2.set_ylim(0, 100)

        # 标注高风险区域
        high_risk = history_scores[history_scores["score"] >= 80]
        if not high_risk.empty:
            ax2.scatter(
                high_risk["date"],
                high_risk["score"],
                color=str("#c62828"),
                s=80,
                zorder=5,
                label="高风险信号",
            )

        leg = fig.legend(loc="upper left", bbox_to_anchor=(0.1, 0.95))
        if CHINESE_FONT:
            for text in leg.get_texts():
                text.set_fontproperties(CHINESE_FONT)
        plt.title(
            "历史回溯: 危险评分 vs 指数走势",
            fontsize=16,
            fontweight="bold",
            pad=20,
            fontproperties=CHINESE_FONT,
        )

        if save_path is None:
            save_path = os.path.join(self.output_dir, "backtest.png")
        plt.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close()
        return save_path

    def _get_decision_row(self, score):
        """根据分数确定决策矩阵行号"""
        if score >= 80:
            return 0
        elif score >= 60:
            return 1
        elif score >= 40:
            return 2
        else:
            return 3
