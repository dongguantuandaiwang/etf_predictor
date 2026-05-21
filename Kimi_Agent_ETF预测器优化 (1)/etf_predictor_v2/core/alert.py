"""预警报告生成器 V2.2 — 龙虎榜数据 + 统一缺失提示

关键原则：
1. 数据缺失的维度明确标注，绝不使用假数据填充
2. 龙虎榜数据来源明确标注在投资者结构维度
3. 所有非全维度场景统一提示格式
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from core.config import AppConfig

logger = logging.getLogger(__name__)


class AlertGenerator:
    """预警报告生成器 — V2.2 龙虎榜版"""

    DIM_ICONS = {
        "danger": "🔴", "warning": "🟡",
        "caution": "🟠", "stable": "🟢", "unknown": "⚪",
    }

    DIM_NAMES = {
        "market_position": "市场位置",
        "policy_event": "政策事件",
        "etf_flow": "ETF资金流向",
        "investor_structure": "投资者结构",
        "volume_price": "量价关系",
    }

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config

    def generate_text_report(self, score_result: dict) -> str:
        """生成文本预警报告 — V2.2 龙虎榜版"""
        score = score_result["total_score"]
        prob = score_result["adjustment_probability"]
        action = score_result["action"]
        level = score_result["action_level"]
        reasons = score_result["reasons"]
        dims = score_result.get("dimension_scores", {})
        weights = score_result.get("dimension_weights", {})
        availability = score_result.get("availability", {})
        disclaimer = score_result.get("disclaimer", "")
        available_count = score_result.get("available_count", 0)
        investor_source = score_result.get("investor_source", "")

        icon = self.DIM_ICONS.get(level, "⚪")

        report = f"""
{'='*65}
{icon} ETF 赎回预警分析报告 V2.2
{'='*65}
综合风险评分: {score}/100
调整概率估算: {prob:.0f}%
行动建议: {action}
预警等级: {level.upper()}

{'='*65}
数据完整性声明
{'='*65}
可用维度: {available_count}/5
{disclaimer}

{'-'*65}
五维评分详情 (✓=可用 ✗=缺失)
{'-'*65}
"""
        for dim, s in dims.items():
            name = self.DIM_NAMES.get(dim, dim)
            avail = availability.get(dim, False)
            weight = weights.get(dim, 0.0)
            marker = "✓" if avail else "✗"

            # 投资者结构维度特殊标注数据来源
            source_note = ""
            if dim == "investor_structure" and avail and investor_source:
                source_note = f" [{investor_source}]"

            if avail and s is not None:
                bar = "█" * int(s / 5) + "░" * (20 - int(s / 5))
                report += f"  {marker} {name:<10} [{bar}] {s:.1f}  (权重:{weight:.1%}){source_note}\n"
            else:
                report += f"  {marker} {name:<10} [{' '*20}] --.-- (权重:0%)  [数据缺失]{source_note}\n"

        report += f"""
{'-'*65}
主要预警理由
{'-'*65}
"""
        for i, r in enumerate(reasons, 1):
            report += f"  {i}. {r}\n"

        report += f"""
{'-'*65}
数据源状态
{'-'*65}
"""
        data_summary = score_result.get("data_summary", {})
        for source_name, info in data_summary.items():
            status_icon = "✅" if info.get("status") == "ok" else "❌"
            records = info.get("records", 0)
            error = info.get("error")
            source_tag = f" [{info.get('source', '')}]" if info.get('source') else ""
            if error:
                report += f"  {status_icon} {source_name:<18} {records:>4} 条{source_tag}  [{error}]\n"
            else:
                report += f"  {status_icon} {source_name:<18} {records:>4} 条{source_tag}\n"

        report += f"""
{'='*65}
分析时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}
数据源: {score_result.get('data_source', 'unknown')}
版本: V2.2 龙虎榜数据诚信版
{'='*65}
"""
        return report

    def generate_json_report(self, score_result: dict) -> dict:
        from datetime import datetime
        return {
            "timestamp": datetime.now().isoformat(),
            "version": "2.2.0",
            "risk_level": score_result["action_level"],
            "total_score": score_result["total_score"],
            "adjustment_probability": score_result["adjustment_probability"],
            "action": score_result["action"],
            "dimension_scores": score_result.get("dimension_scores", {}),
            "dimension_weights": score_result.get("dimension_weights", {}),
            "availability": score_result.get("availability", {}),
            "available_count": score_result.get("available_count", 0),
            "missing_count": score_result.get("missing_count", 0),
            "disclaimer": score_result.get("disclaimer", ""),
            "investor_source": score_result.get("investor_source", ""),
            "reasons": score_result.get("reasons", []),
            "data_source": score_result.get("data_source", ""),
            "data_summary": score_result.get("data_summary", {}),
        }

    def save_report(
        self,
        score_result: dict,
        etf_flow: pd.DataFrame,
        index_data: pd.DataFrame,
        lhb_data: pd.DataFrame | None = None,
        output_dir: str = "./output",
        formats: list[str] | None = None,
        data_source: str = "hybrid",
    ) -> dict:
        if formats is None:
            formats = ["txt", "json"]

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        date_str = pd.Timestamp.now().strftime("%Y%m%d")
        results = {}

        if "txt" in formats:
            text_path = output_path / f"alert_{date_str}.txt"
            text_path.write_text(self.generate_text_report(score_result), encoding="utf-8")
            results["text"] = str(text_path)
            logger.info(f"文本报告已保存: {text_path}")

        if "html" in formats:
            from utils.chart_builder import ChartBuilder
            builder = ChartBuilder(output_dir=output_dir)
            html_path = builder.build_full_report(
                score_result=score_result,
                etf_flow=etf_flow,
                index_data=index_data,
                lhb_data=lhb_data,
                data_source=data_source,
            )
            results["html"] = html_path

        if "json" in formats:
            import json
            json_path = output_path / f"alert_{date_str}.json"
            json_path.write_text(
                json.dumps(self.generate_json_report(score_result), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            results["json"] = str(json_path)

        return results
