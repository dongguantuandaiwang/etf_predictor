"""图表构建器 V2.2 — 龙虎榜数据诚信版

关键原则：
1. 数据不可用的图表区域显示 "数据缺失" 提示
2. 龙虎榜数据在投资者结构子图中显示机构净买入趋势
3. 仅在数据真实可用时才绘制图表
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

logger = logging.getLogger(__name__)


class ChartBuilder:
    """图表构建器 — V2.2 龙虎榜版"""

    def __init__(self, output_dir: str = "./output") -> None:
        self.output_path = Path(output_dir)
        self.output_path.mkdir(parents=True, exist_ok=True)

    def build_full_report(
        self,
        score_result: dict,
        etf_flow: pd.DataFrame,
        index_data: pd.DataFrame,
        northbound: pd.DataFrame | None = None,
        investor: pd.DataFrame | None = None,
        lhb_data: pd.DataFrame | None = None,
        margin: pd.DataFrame | None = None,
        data_source: str = "hybrid",
    ) -> str:
        """构建完整 HTML 报告 — V2.2 含龙虎榜"""

        availability = score_result.get("availability", {})
        dim_scores = score_result.get("dimension_scores", {})
        disclaimer = score_result.get("disclaimer", "")
        investor_source = score_result.get("investor_source", "")

        fig = make_subplots(
            rows=3, cols=2,
            subplot_titles=(
                "ETF 资金流向 (亿元)",
                "指数走势",
                "北向资金流向",
                f"投资者结构{(' (' + investor_source + ')') if investor_source else ''}",
                "五维评分雷达图",
                "综合评分",
            ),
            specs=[
                [{"type": "xy"}, {"type": "xy"}],
                [{"type": "xy"}, {"type": "xy"}],
                [{"type": "polar"}, {"type": "indicator"}],
            ],
            vertical_spacing=0.12,
            horizontal_spacing=0.1,
        )

        # 1. ETF 资金流向
        if not etf_flow.empty and "etf_code" in etf_flow.columns:
            for code in etf_flow["etf_code"].unique()[:5]:
                sub = etf_flow[etf_flow["etf_code"] == code]
                name = sub["etf_name"].iloc[0] if "etf_name" in sub.columns else code
                fig.add_trace(
                    go.Bar(x=sub["date"], y=sub["net_inflow"], name=name,
                           opacity=0.7, showlegend=False),
                    row=1, col=1,
                )
        else:
            fig.add_annotation(
                text="<b>数据不可用</b><br>ETF 资金流向数据获取失败",
                showarrow=False, font={"size": 14, "color": "#999"},
                xref="x", yref="y", x=0.5, y=0.5, row=1, col=1,
            )

        # 2. 指数走势
        if not index_data.empty and "close" in index_data.columns:
            fig.add_trace(
                go.Scatter(x=index_data["date"], y=index_data["close"],
                           mode="lines", name="收盘价",
                           line=dict(color="#2E86AB", width=2), showlegend=False),
                row=1, col=2,
            )
            if "volume" in index_data.columns:
                fig.add_trace(
                    go.Bar(x=index_data["date"], y=index_data["volume"],
                           name="成交量", marker_color="rgba(168, 218, 220, 0.5)",
                           yaxis="y2", showlegend=False),
                    row=1, col=2,
                )
        else:
            fig.add_annotation(
                text="<b>数据不可用</b><br>指数行情数据获取失败",
                showarrow=False, font={"size": 14, "color": "#999"},
                xref="x2", yref="y2", x=0.5, y=0.5, row=1, col=2,
            )

        # 3. 北向资金
        if northbound is not None and not northbound.empty:
            colors = ["#2E7D32" if x >= 0 else "#C62828" for x in northbound["net_inflow"]]
            fig.add_trace(
                go.Bar(x=northbound["date"], y=northbound["net_inflow"],
                       name="北向资金", marker_color=colors, showlegend=False),
                row=2, col=1,
            )
        else:
            fig.add_annotation(
                text="<b>数据不可用</b><br>北向资金数据获取失败",
                showarrow=False, font={"size": 14, "color": "#999"},
                xref="x3", yref="y3", x=0.5, y=0.5, row=2, col=1,
            )

        # 4. 投资者结构 — V2.2 核心改进：优先显示龙虎榜数据
        investor_avail = availability.get("investor_structure", False)

        if investor_avail and lhb_data is not None and not lhb_data.empty and "institution_net" in lhb_data.columns:
            # 显示龙虎榜机构净买入数据
            colors = ["#2E7D32" if x >= 0 else "#C62828" for x in lhb_data["institution_net"]]
            fig.add_trace(
                go.Bar(
                    x=lhb_data["date"], y=lhb_data["institution_net"],
                    name="机构席位净买入", marker_color=colors,
                    showlegend=False,
                ),
                row=2, col=2,
            )
            # 添加 0 线
            fig.add_hline(y=0, line_dash="dash", line_color="gray", opacity=0.5, row=2, col=2)

        elif investor_avail and investor is not None and not investor.empty:
            # 显示传统投资者结构数据
            for col_name in ["institution", "retail", "big_household"]:
                if col_name in investor.columns:
                    label = {"institution": "机构", "retail": "散户", "big_household": "大户"}.get(col_name, col_name)
                    fig.add_trace(
                        go.Scatter(x=investor["date"], y=investor[col_name],
                                   mode="lines", name=label, showlegend=False),
                        row=2, col=2,
                    )
        else:
            missing_text = "<b>数据不可用</b><br>"
            if investor_source:
                missing_text += f"投资者结构数据获取失败<br>({investor_source})"
            else:
                missing_text += "投资者结构数据暂不支持"
            fig.add_annotation(
                text=missing_text, showarrow=False,
                font={"size": 13, "color": "#999"},
                xref="x4", yref="y4", x=0.5, y=0.5, row=2, col=2,
            )

        # 5. 雷达图
        available_dims = []
        available_scores = []
        available_labels = []
        dim_name_map = {
            "market_position": "市场位置", "policy_event": "政策事件",
            "etf_flow": "ETF资金流向", "investor_structure": "投资者结构",
            "volume_price": "量价关系",
        }

        for dim, sc in dim_scores.items():
            if sc is not None:
                available_dims.append(dim)
                available_scores.append(sc)
                available_labels.append(dim_name_map.get(dim, dim))

        if available_scores:
            values = available_scores + [available_scores[0]]
            theta = available_labels + [available_labels[0]]
            fig.add_trace(
                go.Scatterpolar(
                    r=values, theta=theta, fill="toself", name="评分",
                    line=dict(color="#F18F01"), fillcolor="rgba(241, 143, 1, 0.3)",
                ),
                row=3, col=1,
            )
        else:
            fig.add_annotation(
                text="<b>无可用数据</b><br>所有维度均缺失",
                showarrow=False, font={"size": 14, "color": "#999"},
                row=3, col=1,
            )

        # 6. 综合评分仪表盘
        score = score_result.get("total_score", 0)
        color = "#C62828" if score >= 80 else ("#F9A825" if score >= 60 else "#2E7D32")
        avail_count = score_result.get("available_count", 0)

        fig.add_trace(
            go.Indicator(
                mode="gauge+number",
                value=score,
                title={
                    "text": f"综合评分<br><span style='font-size:12px;color:#666'>基于 {avail_count}/5 维度</span>"
                },
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": color},
                    "steps": [
                        {"range": [0, 40], "color": "#E8F5E9"},
                        {"range": [40, 60], "color": "#FFF9C4"},
                        {"range": [60, 80], "color": "#FFECB3"},
                        {"range": [80, 100], "color": "#FFCDD2"},
                    ],
                },
            ),
            row=3, col=2,
        )

        fig.update_layout(
            title_text=(
                f"ETF 赎回预警分析报告 V2.2 | 数据源: {data_source}<br>"
                f"<span style='font-size:12px;color:#666'>{disclaimer}</span>"
            ),
            title_x=0.5, height=1100, showlegend=False,
            template="plotly_white", margin=dict(t=100, b=50),
        )

        date_str = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
        html_path = self.output_path / f"report_{date_str}.html"
        fig.write_html(str(html_path))
        logger.info(f"HTML 报告已保存: {html_path}")
        return str(html_path)

    def build_simple_gauge(self, score: float, title: str = "风险评分") -> str:
        color = "#C62828" if score >= 80 else ("#F9A825" if score >= 60 else "#2E7D32")
        fig = go.Figure(go.Indicator(
            mode="gauge+number", value=score, title={"text": title},
            gauge={
                "axis": {"range": [0, 100]}, "bar": {"color": color},
                "steps": [
                    {"range": [0, 40], "color": "#E8F5E9"},
                    {"range": [40, 60], "color": "#FFF9C4"},
                    {"range": [60, 80], "color": "#FFECB3"},
                    {"range": [80, 100], "color": "#FFCDD2"},
                ],
            },
        ))
        fig.update_layout(height=400, template="plotly_white")
        path = self.output_path / "gauge_score.html"
        fig.write_html(str(path))
        return str(path)
