"""可视化工具 V2

生成 Matplotlib 静态图表，用于报告和快速预览。
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib.pyplot as plt
import pandas as pd

if TYPE_CHECKING:
    from matplotlib.figure import Figure

logger = logging.getLogger(__name__)


class Visualizer:
    """静态图表生成器"""

    def __init__(self, output_dir: str = "./output", dpi: int = 150) -> None:
        self.output_path = Path(output_dir)
        self.output_path.mkdir(parents=True, exist_ok=True)
        self.dpi = dpi

    def _save_and_return(self, fig: Figure, filename: str) -> str:
        """保存图表并返回路径"""
        path = self.output_path / filename
        fig.savefig(path, dpi=self.dpi, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        logger.info(f"Chart saved: {path}")
        return str(path)

    def plot_etf_flow(
        self,
        etf_data: pd.DataFrame,
        title: str = "ETF 资金流向",
    ) -> str:
        """绘制 ETF 资金流向图"""
        if etf_data.empty:
            logger.warning("Empty ETF data, skipping plot")
            return ""
        
        fig, ax = plt.subplots(figsize=(12, 5))
        
        for code in etf_data["etf_code"].unique()[:5]:
            sub = etf_data[etf_data["etf_code"] == code]
            name = sub["etf_name"].iloc[0] if "etf_name" in sub.columns else code
            ax.plot(sub["date"], sub["net_inflow"], label=name, alpha=0.8, linewidth=1.5)
        
        ax.axhline(y=0, color="black", linestyle="-", alpha=0.3)
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xlabel("日期")
        ax.set_ylabel("净流入 (亿元)")
        ax.legend(loc="upper left", fontsize=8)
        ax.grid(True, alpha=0.3)
        
        date_str = pd.Timestamp.now().strftime("%Y%m%d")
        return self._save_and_return(fig, f"etf_flow_{date_str}.png")

    def plot_index_trend(
        self,
        index_data: pd.DataFrame,
        title: str = "指数走势",
    ) -> str:
        """绘制指数走势图"""
        if index_data.empty:
            logger.warning("Empty index data, skipping plot")
            return ""
        
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True,
                                       gridspec_kw={"height_ratios": [3, 1]})
        
        # 价格
        ax1.plot(index_data["date"], index_data["close"], color="#2E86AB", linewidth=1.5)
        ax1.set_title(title, fontsize=13, fontweight="bold")
        ax1.set_ylabel("收盘点位")
        ax1.grid(True, alpha=0.3)
        
        # 成交量
        if "volume" in index_data.columns:
            ax2.bar(index_data["date"], index_data["volume"], color="#A8DADC", alpha=0.7)
            ax2.set_ylabel("成交量")
        
        ax2.set_xlabel("日期")
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        date_str = pd.Timestamp.now().strftime("%Y%m%d")
        return self._save_and_return(fig, f"index_trend_{date_str}.png")

    def plot_score_radar(
        self,
        dimension_scores: dict,
        title: str = "五维评分",
    ) -> str:
        """绘制雷达图"""
        import numpy as np
        
        if not dimension_scores:
            return ""
        
        labels = list(dimension_scores.keys())
        values = list(dimension_scores.values())
        values += values[:1]
        
        angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
        angles += angles[:1]
        
        fig, ax = plt.subplots(figsize=(6, 6), subplot_kw=dict(polar=True))
        ax.fill(angles, values, alpha=0.25, color="#F18F01")
        ax.plot(angles, values, color="#F18F01", linewidth=2)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(labels, fontsize=9)
        ax.set_ylim(0, 100)
        ax.set_title(title, fontsize=13, fontweight="bold", pad=20)
        ax.grid(True)
        
        date_str = pd.Timestamp.now().strftime("%Y%m%d")
        return self._save_and_return(fig, f"radar_{date_str}.png")

    def plot_northbound(
        self,
        northbound_data: pd.DataFrame,
        title: str = "北向资金流向",
    ) -> str:
        """绘制北向资金图"""
        if northbound_data.empty:
            return ""
        
        fig, ax = plt.subplots(figsize=(12, 4))
        
        colors = ["#2E7D32" if x >= 0 else "#C62828" for x in northbound_data["net_inflow"]]
        ax.bar(northbound_data["date"], northbound_data["net_inflow"], color=colors, alpha=0.8)
        ax.axhline(y=0, color="black", linestyle="-", alpha=0.3)
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xlabel("日期")
        ax.set_ylabel("净买入 (亿元)")
        ax.grid(True, alpha=0.3, axis="y")
        
        date_str = pd.Timestamp.now().strftime("%Y%m%d")
        return self._save_and_return(fig, f"northbound_{date_str}.png")

    def plot_score_history(
        self,
        history_df: pd.DataFrame,
        title: str = "评分历史趋势",
    ) -> str:
        """绘制评分历史"""
        if history_df.empty:
            return ""
        
        fig, ax = plt.subplots(figsize=(12, 5))
        
        ax.plot(history_df["timestamp"], history_df["total_score"],
                color="#2E86AB", linewidth=2, marker="o", markersize=4)
        
        ax.axhline(y=80, color="red", linestyle="--", alpha=0.5, label="Danger (80)")
        ax.axhline(y=60, color="orange", linestyle="--", alpha=0.5, label="Warning (60)")
        ax.axhline(y=40, color="yellow", linestyle="--", alpha=0.5, label="Caution (40)")
        
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.set_xlabel("时间")
        ax.set_ylabel("综合评分")
        ax.set_ylim(0, 100)
        ax.legend(loc="upper right")
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        return self._save_and_return(fig, "score_history.png")
