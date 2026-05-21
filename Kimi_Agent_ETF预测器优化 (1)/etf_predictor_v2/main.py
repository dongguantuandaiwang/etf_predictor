#!/usr/bin/env python3
"""ETF 赎回预警系统 V2.2 - CLI 入口（龙虎榜数据诚信版）

核心原则：
- 实时数据获取失败时，明确标注数据缺失
- 绝不使用 Mock 假数据填充
- 投资者结构支持龙虎榜机构席位数据
- 评分基于真实可用维度，权重动态重分配
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

Path("./logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("./logs/etf_predictor.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)
console = Console()


def print_banner() -> None:
    banner = """
    ╔══════════════════════════════════════════════╗
    ║     ETF 赎回预警系统 V2.2                    ║
    ║     龙虎榜数据 | 数据诚信 | 多维分析         ║
    ╚══════════════════════════════════════════════╝
    """
    console.print(Panel(banner, border_style="blue", title="ETF Predictor V2.2"))


def create_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ETF 赎回预警分析系统 V2.2 — 龙虎榜数据诚信版",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                              # 快速分析
  python main.py --scenario crash_top         # 顶部回落场景分析
  python main.py --source akshare --days 60   # 使用 AkShare，60天历史
  python main.py --web                        # 启动 Web API 服务
  python main.py --db-summary                 # 查看数据库统计

V2.2 新特性:
  - 接入 AkShare 龙虎榜机构席位数据作为投资者结构数据源
  - 所有非全维度场景统一提示: "部分数据缺失(X)，参考价值有限"
  - 数据诚信: 失败即标记，绝不使用假数据
        """,
    )
    parser.add_argument("--scenario", choices=["mixed", "crash_top", "panic_bottom", "structure_shift"],
                        default="mixed", help="分析场景 (默认: mixed)")
    parser.add_argument("--source", choices=["akshare", "tushare", "hybrid"], default="hybrid",
                        help="数据源类型 (默认: hybrid)")
    parser.add_argument("--days", type=int, default=30, help="历史数据天数 (默认: 30)")
    parser.add_argument("--output", default="./output", help="输出目录")
    parser.add_argument("--report-only", action="store_true", help="仅生成报告（不保存到数据库）")
    parser.add_argument("--web", action="store_true", help="启动 Web API 服务")
    parser.add_argument("--web-host", default="0.0.0.0", help="Web 服务主机")
    parser.add_argument("--web-port", type=int, default=8000, help="Web 服务端口")
    parser.add_argument("--db-summary", action="store_true", help="查看数据库统计")
    parser.add_argument("--no-charts", action="store_true", help="不生成图表")
    return parser


def _print_data_availability_table(result: dict) -> None:
    data_summary = result.get("data_summary", {})
    table = Table(title="数据源状态", box=box.SIMPLE_HEAVY, show_header=True, header_style="bold cyan")
    table.add_column("数据类型", style="bold")
    table.add_column("状态", justify="center")
    table.add_column("记录数", justify="right")
    table.add_column("来源/错误", style="dim")

    for source_name, info in data_summary.items():
        status = info.get("status", "unknown")
        records = info.get("records", 0)
        error = info.get("error") or ""
        src = info.get("source", "")

        if status == "ok":
            status_text = Text("✓ 可用", style="green")
            detail = f"[{src}]" if src else ""
        else:
            status_text = Text("✗ 缺失", style="red")
            detail = error[:40] if error else ""

        table.add_row(source_name, status_text, str(records), detail)

    console.print(table)


def _print_dimension_scores(result: dict) -> None:
    dim_scores = result.get("dimension_scores", {})
    dim_weights = result.get("dimension_weights", {})
    availability = result.get("availability", {})
    investor_source = result.get("investor_source", "")
    dim_names = {
        "market_position": "市场位置", "policy_event": "政策事件",
        "etf_flow": "ETF资金流向", "investor_structure": "投资者结构",
        "volume_price": "量价关系",
    }

    console.print("\n[bold]五维评分 (✓=可用 ✗=缺失)[/bold]")
    table = Table(box=box.SIMPLE)
    table.add_column("维度")
    table.add_column("分数", justify="right")
    table.add_column("原始权重", justify="right")
    table.add_column("有效权重", justify="right")
    table.add_column("可视化")

    for dim, score in dim_scores.items():
        name = dim_names.get(dim, dim)
        avail = availability.get(dim, False)
        base_w = result.get("base_weights", {}).get(dim, 0)
        final_w = dim_weights.get(dim, 0)

        # 投资者结构维度特殊标注
        if dim == "investor_structure" and avail and investor_source:
            name += f" ({investor_source})"

        if avail and score is not None:
            bar = "█" * int(score / 5) + "░" * (20 - int(score / 5))
            bar_color = "red" if score >= 70 else ("yellow" if score >= 50 else "green")
            table.add_row(name, f"{score:.1f}", f"{base_w:.0%}", f"{final_w:.1%}", Text(bar, style=bar_color))
        else:
            table.add_row(name, "--", f"{base_w:.0%}", "0%", Text("[数据缺失]", style="dim"))

    console.print(table)


def run_analysis(args: argparse.Namespace) -> int:
    print_banner()
    console.print(f"\n[bold cyan]配置信息[/bold cyan]")
    console.print(f"  场景: {args.scenario}")
    console.print(f"  数据源: {args.source}")
    console.print(f"  历史天数: {args.days}")
    console.print(f"  输出目录: {args.output}")
    console.print(f"\n[dim]V2.2 新特性: 龙虎榜机构席位数据 → 投资者结构维度[/dim]")
    console.print(f"[dim]数据诚信: 数据缺失将明确标注，绝不使用假数据[/dim]\n")

    try:
        from core.config import get_config
        from services.analysis_service import AnalysisService
        from core.alert import AlertGenerator

        config = get_config()
        service = AnalysisService(config)

        with console.status("[bold green]正在执行分析..."):
            result = service.run_analysis(
                scenario=args.scenario, data_source=args.source,
                days=args.days, save_to_db=not args.report_only,
            )

        # 打印结果
        console.print("\n" + "=" * 65)
        available_count = result.get("available_count", 0)

        if available_count < 5:
            missing_count = result.get("missing_count", 0)
            missing_dims = result.get("missing_dimensions", [])
            console.print(
                f"[bold yellow]⚠️ {available_count}/5 维度可用，"
                f"缺失 {missing_count} 个维度"
                f"({', '.join(missing_dims) if missing_dims else ''})[/bold yellow]"
            )

        level_colors = {"danger": "red", "warning": "yellow",
                        "caution": "orange3", "stable": "green", "unknown": "white"}
        level_color = level_colors.get(result["action_level"], "white")

        console.print(f"\n[bold {level_color}]综合风险评分: {result['total_score']}/100[/bold {level_color}]")
        console.print(f"调整概率: {result['adjustment_probability']:.0f}%")
        console.print(f"行动建议: [bold]{result['action']}[/bold]")
        console.print(f"预警等级: {result['action_level'].upper()}")

        # 数据可用性
        console.print("")
        _print_data_availability_table(result)

        # 五维评分
        _print_dimension_scores(result)

        # 预警理由
        console.print("\n[bold]预警理由[/bold]")
        for i, reason in enumerate(result.get("reasons", []), 1):
            console.print(f"  {i}. {reason}")

        # 免责声明
        console.print(f"\n[dim]{result.get('disclaimer', '')}[/dim]")

        # 缓存统计
        cache_stats = result.get("cache_stats", {})
        console.print(f"\n[dim]缓存命中率: {cache_stats.get('hit_rate', 'N/A')}[/dim]")

        # 保存报告
        generator = AlertGenerator(config)
        # 获取原始数据用于图表
        lhb_data = None  # 简化处理，实际使用时从 service 传递
        report_paths = generator.save_report(
            score_result=result, etf_flow=pd.DataFrame(),
            index_data=pd.DataFrame(), lhb_data=lhb_data,
            output_dir=args.output, formats=["txt", "json"],
            data_source=args.source,
        )

        console.print(f"\n[bold green]报告已保存:[/bold green]")
        for fmt, path in report_paths.items():
            console.print(f"  [{fmt}] {path}")

        # 数据库统计
        if not args.report_only:
            try:
                from core.database import get_db
                db = get_db()
                summary = db.get_data_summary()
                console.print(f"\n[bold]数据库统计[/bold]")
                for table, info in summary.items():
                    console.print(f"  {table}: {info['count']} 条, 最新: {info['latest'] or 'N/A'}")
            except Exception as e:
                console.print(f"[yellow]数据库统计获取失败: {e}[/yellow]")

        console.print("\n[bold green]分析完成！[/bold green]")
        return 0

    except Exception as e:
        console.print(f"\n[bold red]分析失败: {e}[/bold red]")
        logger.exception("Analysis failed")
        return 1


def run_web_server(args: argparse.Namespace) -> int:
    print_banner()
    console.print(f"\n[bold green]启动 Web API 服务...[/bold green]")
    console.print(f"  地址: http://{args.web_host}:{args.web_port}")
    console.print(f"  文档: http://{args.web_host}:{args.web_port}/docs")
    console.print(f"\n[dim]V2.2: 接入龙虎榜机构席位数据[/dim]\n")

    import uvicorn
    from app import create_app
    uvicorn.run(create_app(), host=args.web_host, port=args.web_port, log_level="info")
    return 0


def show_db_summary() -> int:
    console.print("\n[bold cyan]数据库数据汇总[/bold cyan]\n")
    try:
        from core.database import get_db
        db = get_db()
        summary = db.get_data_summary()
        table = Table(show_header=True, header_style="bold", box=box.SIMPLE_HEAVY)
        table.add_column("表名")
        table.add_column("记录数", justify="right")
        table.add_column("最新日期")
        for name, info in summary.items():
            table.add_row(name, str(info["count"]), str(info["latest"]) if info["latest"] else "N/A")
        console.print(table)
        return 0
    except Exception as e:
        console.print(f"[bold red]数据库访问失败: {e}[/bold red]")
        return 1


def main() -> int:
    parser = create_argument_parser()
    args = parser.parse_args()
    if args.db_summary:
        return show_db_summary()
    if args.web:
        return run_web_server(args)
    return run_analysis(args)


if __name__ == "__main__":
    sys.exit(main())
