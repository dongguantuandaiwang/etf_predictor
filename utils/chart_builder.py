# -*- coding: utf-8 -*-
"""
Plotly 图表生成器
生成交互式 Web 图表
"""
from __future__ import print_function, unicode_literals

import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


class ChartBuilder:
    """Plotly 图表构建器"""

    def build_flow_chart(self, broad_df, index_df):
        """
        ETF 资金流向图

        Args:
            broad_df: 宽基ETF流向数据
            index_df: 指数数据

        Returns:
            str: Plotly 图表 JSON
        """
        # 按日期聚合宽基ETF总流向
        daily_flow = broad_df.groupby("date")["net_inflow"].sum().reset_index()
        daily_flow = daily_flow.sort_values("date").tail(30)

        index_df = index_df.sort_values("date").tail(30)

        # 创建双Y轴图表
        fig = make_subplots(
            rows=2, cols=1,
            row_heights=[0.6, 0.4],
            vertical_spacing=0.1,
            subplot_titles=("上证指数走势", "宽基ETF净流入")
        )

        # 上图: 指数走势
        fig.add_trace(
            go.Scatter(
                x=index_df["date"],
                y=index_df["close"],
                mode="lines",
                name="上证指数",
                line=dict(color="#f57c00", width=2),
                fill="tozeroy",
                fillcolor="rgba(245, 124, 0, 0.1)",
                hovertemplate="%{x|%Y-%m-%d}<br>点位: %{y:.1f}<extra></extra>"
            ),
            row=1, col=1
        )

        # 下图: ETF 净流入柱状图
        colors = ["#ef5350" if x < 0 else "#66bb6a" for x in daily_flow["net_inflow"]]
        fig.add_trace(
            go.Bar(
                x=daily_flow["date"],
                y=daily_flow["net_inflow"],
                name="净流入",
                marker_color=colors,
                hovertemplate="%{x|%Y-%m-%d}<br>净流入: %{y:.1f}亿<extra></extra>"
            ),
            row=2, col=1
        )

        # 添加预警线
        fig.add_hline(
            y=-300, line_dash="dash", line_color="#c62828",
            annotation_text="红色预警线 (-300亿)",
            row=2, col=1
        )
        fig.add_hline(
            y=-50, line_dash="dash", line_color="#f9a825",
            annotation_text="黄色预警线 (-50亿)",
            row=2, col=1
        )

        fig.update_layout(
            height=600,
            showlegend=True,
            hovermode="x unified",
            margin=dict(l=60, r=60, t=60, b=60),
            paper_bgcolor="white",
            plot_bgcolor="rgba(245, 245, 245, 0.5)"
        )

        fig.update_xaxes(title_text="日期", row=2, col=1)
        fig.update_yaxes(title_text="指数点位", row=1, col=1)
        fig.update_yaxes(title_text="净流入 (亿元)", row=2, col=1)

        return fig.to_json()

    def build_score_dashboard(self, score_result):
        """
        评分仪表盘

        Args:
            score_result: 评分结果对象

        Returns:
            str: Plotly 图表 JSON
        """
        color_map = {
            "danger": "#c62828",
            "warning": "#f57f17",
            "caution": "#f9a825",
            "normal": "#2e7d32",
        }
        color = color_map.get(score_result.action_level, "#333333")
        score = score_result.total_score

        # 使用单图表布局
        fig = go.Figure()

        # 添加五维度条形图
        dims = list(score_result.dimension_scores.keys())
        vals = list(score_result.dimension_scores.values())
        dim_labels = [d.replace("_", " ").title() for d in dims]

        fig.add_trace(
            go.Bar(
                x=vals,
                y=dim_labels,
                orientation="h",
                marker_color=color,
                opacity=0.8,
                text=["{:.1f}".format(v) for v in vals],
                textposition="outside",
                hovertemplate="%{y}: %{x:.1f}<extra></extra>",
                name="维度得分"
            )
        )

        # 添加总分标注
        fig.add_annotation(
            xref="paper", yref="paper",
            x=0.95, y=0.95,
            text="<b>综合评分: {}/100</b>".format(int(score)),
            font_size=20,
            font_color=color,
            showarrow=False,
            align="right"
        )

        fig.update_layout(
            height=350,
            showlegend=False,
            margin=dict(l=150, r=60, t=60, b=40),
            xaxis=dict(range=[0, 110], title="得分 (越高越危险)"),
            paper_bgcolor="white",
            plot_bgcolor="rgba(245, 245, 245, 0.5)"
        )

        return fig.to_json()

    def build_backtest_chart(self, history_df, index_df):
        """
        历史回溯图

        Args:
            history_df: 历史评分数据
            index_df: 指数数据

        Returns:
            str: Plotly 图表 JSON
        """
        fig = make_subplots(specs=[[{"secondary_y": True}]])

        # 指数走势 (左轴)
        fig.add_trace(
            go.Scatter(
                x=index_df["date"],
                y=index_df["close"],
                mode="lines",
                name="上证指数",
                line=dict(color="#1976d2", width=2),
                hovertemplate="%{x|%Y-%m-%d}<br>点位: %{y:.1f}<extra></extra>"
            ),
            secondary_y=False
        )

        # 评分走势 (右轴)
        fig.add_trace(
            go.Scatter(
                x=history_df["date"],
                y=history_df["score"],
                mode="lines",
                fill="tozeroy",
                name="危险评分",
                line=dict(color="#c62828", width=1.5),
                fillcolor="rgba(198, 40, 40, 0.2)",
                hovertemplate="%{x|%Y-%m-%d}<br>评分: %{y:.1f}<extra></extra>"
            ),
            secondary_y=True
        )

        # 添加阈值线
        fig.add_hline(
            y=80, line_dash="dash", line_color="#c62828",
            opacity=0.5, annotation_text="减仓线(80)",
            secondary_y=True
        )
        fig.add_hline(
            y=60, line_dash="dash", line_color="#f57f17",
            opacity=0.5, annotation_text="警惕线(60)",
            secondary_y=True
        )

        fig.update_layout(
            height=400,
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(l=60, r=60, t=40, b=60),
            yaxis=dict(title="指数点位", color="#1976d2"),
            yaxis2=dict(title="危险评分", color="#c62828", range=[0, 100])
        )

        return fig.to_json()
