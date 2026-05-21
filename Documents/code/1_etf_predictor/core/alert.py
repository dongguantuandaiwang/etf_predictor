# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

"""
预警输出模块
生成文本报告、JSON数据、HTML页面
"""
import json
from datetime import datetime

import numpy as np


class NumpyEncoder(json.JSONEncoder):
    """处理 numpy 类型的 JSON 编码器"""

    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.bool_):
            return bool(obj)
        return super().default(obj)


class AlertReporter:
    """预警报告生成器"""

    def __init__(self, score_result, metrics_bundle):
        self.score = score_result
        self.metrics = metrics_bundle
        self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def to_console(self):
        """生成控制台彩色文本报告"""
        lines = []
        lines.append("=" * 60)
        lines.append("📊 宽基ETF赎回预警报告  |  " + self.timestamp)
        lines.append("=" * 60)

        s = self.score
        lines.append("")
        lines.append("🎯 综合评分: " + str(s.total_score) + "/100")
        lines.append("📉 调整概率: " + str(s.adjustment_probability) + "%")
        lines.append("💡 操作建议: " + s.action)
        sep = "─" * 60
        lines.append(sep)

        lines.append("")
        lines.append("📐 五维度得分明细:")
        for dim, val in s.dimension_scores.items():
            bar = "█" * int(val / 5) + "░" * (20 - int(val / 5))
            lines.append(
                "   " + dim.ljust(20) + " " + bar + " " + str(round(val, 1)).rjust(5)
            )

        lines.append(sep)
        lines.append("")
        lines.append("🔍 关键指标快照:")

        etf = self.metrics["etf"]
        lines.append(
            "   宽基ETF单日净流入: " + ("{:+.1f}".format(etf.daily_net_inflow)) + " 亿"
        )
        lines.append(
            "   连续净流出天数:    " + str(etf.consecutive_outflow_days) + " 天"
        )
        lines.append(
            "   近5日宽基总流出:   "
            + ("{:+.1f}".format(etf.total_broad_outflow_5d))
            + " 亿"
        )
        lines.append(
            "   单周份额降幅:      "
            + ("{:.2f}".format(etf.weekly_share_change_pct))
            + "%"
        )
        lines.append("   宽基vs行业:        " + etf.broad_vs_thematic)

        inv = self.metrics["investor"]
        lines.append("")
        lines.append(
            "   机构净流入:        " + ("{:+.1f}".format(inv.institution_net)) + " 亿"
        )
        lines.append(
            "   散户净流入:        " + ("{:+.1f}".format(inv.retail_net)) + " 亿"
        )
        lines.append(
            "   大户净流入:        " + ("{:+.1f}".format(inv.big_household_net)) + " 亿"
        )

        mkt = self.metrics["market"]
        lines.append("")
        lines.append("   当前指数:          " + ("{:.1f}".format(mkt.current_index)))
        lines.append("   连续上涨天数:      " + str(mkt.consecutive_rise_days) + " 天")
        lines.append("   乖离率:            " + ("{:.2f}".format(mkt.bias_rate)) + "%")
        lines.append(
            "   是否高位:          " + ("是" if mkt.is_high_position else "否")
        )

        nb = self.metrics["northbound"]
        lines.append("")
        lines.append(
            "   北向资金单日:      " + ("{:+.1f}".format(nb["latest"])) + " 亿"
        )
        lines.append(
            "   北向近5日:         " + ("{:+.1f}".format(nb["last5_sum"])) + " 亿"
        )

        vp = self.metrics["volume_price"]
        lines.append("")
        lines.append("   量价关系:          " + vp.divergence_type)
        lines.append("   量价描述:          " + vp.description)

        lines.append(sep)
        lines.append("")
        lines.append("📝 评分理由:")
        for i, reason in enumerate(s.reasons, 1):
            lines.append("   " + str(i) + ". " + reason)

        lines.append("")
        lines.append("=" * 60)
        return "\n".join(lines)

    def to_json(self):
        """生成JSON格式报告"""
        data = {
            "timestamp": self.timestamp,
            "score": vars(self.score),
            "metrics": {
                "etf": vars(self.metrics["etf"]),
                "investor": vars(self.metrics["investor"]),
                "market": vars(self.metrics["market"]),
                "northbound": self.metrics["northbound"],
                "volume_price": vars(self.metrics["volume_price"]),
            },
        }
        return json.dumps(data, ensure_ascii=False, indent=2, cls=NumpyEncoder)

    def to_html(self):
        """生成HTML报告"""
        s = self.score
        color_map = {
            "danger": "#c62828",
            "warning": "#f57f17",
            "caution": "#f9a825",
            "normal": "#2e7d32",
        }
        color = color_map.get(s.action_level, "#333")

        # 构建维度得分条
        dim_bars = ""
        for dim, val in s.dimension_scores.items():
            width = val
            dim_bars += '<div style="margin:8px 0;">'
            dim_bars += '<div style="font-size:12px;color:#666;">' + dim + "</div>"
            dim_bars += (
                '<div style="background:#e0e0e0;border-radius:4px;height:20px;">'
            )
            dim_bars += (
                '<div style="background:'
                + color
                + ";width:"
                + str(width)
                + '%;height:100%;border-radius:4px;"></div>'
            )
            dim_bars += "</div>"
            dim_bars += (
                '<div style="font-size:12px;text-align:right;">'
                + str(round(val, 1))
                + "/100</div>"
            )
            dim_bars += "</div>"

        # 构建评分理由
        reasons_html = ""
        for i, r in enumerate(s.reasons):
            reasons_html += '<div class="reason">' + str(i + 1) + ". " + r + "</div>"

        # HTML模板
        html = '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        html += "<title>ETF赎回预警报告</title>"
        html += "<style>"
        html += 'body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width:800px; margin:40px auto; padding:20px; background:#f5f5f5; }'
        html += ".card { background:white; border-radius:12px; padding:24px; margin-bottom:20px; box-shadow:0 2px 8px rgba(0,0,0,0.1); }"
        html += ".header { font-size:24px; font-weight:bold; color:#333; margin-bottom:8px; }"
        html += ".sub { color:#999; font-size:14px; }"
        html += (
            ".score-box { background:"
            + color
            + "; color:white; border-radius:12px; padding:24px; text-align:center; margin:20px 0; }"
        )
        html += ".score-num { font-size:48px; font-weight:bold; }"
        html += ".score-label { font-size:18px; margin-top:8px; }"
        html += ".prob { font-size:20px; margin-top:12px; }"
        html += ".action { font-size:22px; font-weight:bold; margin-top:16px; padding:12px; background:rgba(255,255,255,0.2); border-radius:8px; }"
        html += (
            ".section-title { font-size:16px; font-weight:bold; color:#333; margin:16px 0 8px; border-left:4px solid "
            + color
            + "; padding-left:8px; }"
        )
        html += ".metric-row { display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #f0f0f0; font-size:14px; }"
        html += ".metric-label { color:#666; }"
        html += ".metric-value { font-weight:600; color:#333; }"
        html += ".reason { padding:6px 0; font-size:14px; color:#555; }"
        html += "</style></head><body>"

        # 评分卡片
        html += '<div class="card">'
        html += '<div class="header">📊 宽基ETF赎回预警报告</div>'
        html += '<div class="sub">生成时间: ' + self.timestamp + "</div>"
        html += '<div class="score-box">'
        html += '<div class="score-num">' + str(s.total_score) + "</div>"
        html += '<div class="score-label">综合评分 / 100</div>'
        html += (
            '<div class="prob">调整概率: ' + str(s.adjustment_probability) + "%</div>"
        )
        html += '<div class="action">' + s.action + "</div>"
        html += "</div></div>"

        # 五维度得分
        html += '<div class="card">'
        html += '<div class="section-title">五维度得分</div>'
        html += dim_bars
        html += "</div>"

        # 关键指标
        html += '<div class="card">'
        html += '<div class="section-title">关键指标</div>'
        html += (
            '<div class="metric-row"><span class="metric-label">宽基ETF单日净流入</span><span class="metric-value">'
            + ("{:+.1f}".format(self.metrics["etf"].daily_net_inflow))
            + " 亿</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">连续净流出天数</span><span class="metric-value">'
            + str(self.metrics["etf"].consecutive_outflow_days)
            + " 天</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">近5日宽基总流出</span><span class="metric-value">'
            + ("{:+.1f}".format(self.metrics["etf"].total_broad_outflow_5d))
            + " 亿</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">机构净流入</span><span class="metric-value">'
            + ("{:+.1f}".format(self.metrics["investor"].institution_net))
            + " 亿</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">散户净流入</span><span class="metric-value">'
            + ("{:+.1f}".format(self.metrics["investor"].retail_net))
            + " 亿</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">当前指数</span><span class="metric-value">'
            + ("{:.1f}".format(self.metrics["market"].current_index))
            + "</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">乖离率</span><span class="metric-value">'
            + ("{:.2f}".format(self.metrics["market"].bias_rate))
            + "%</span></div>"
        )
        html += (
            '<div class="metric-row"><span class="metric-label">北向资金单日</span><span class="metric-value">'
            + ("{:+.1f}".format(self.metrics["northbound"]["latest"]))
            + " 亿</span></div>"
        )
        html += "</div>"

        # 评分理由
        html += '<div class="card">'
        html += '<div class="section-title">评分理由</div>'
        html += reasons_html
        html += "</div>"

        html += "</body></html>"
        return html
