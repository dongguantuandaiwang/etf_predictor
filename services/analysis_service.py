"""分析服务层 V2.2 — 龙虎榜数据诚信版

核心设计：
1. 逐维度获取数据，失败标记为不可用
2. 投资者结构维度：优先传统数据 → 次选龙虎榜机构席位数据
3. 绝不使用 Mock 数据
4. 所有结果标注数据来源和完整性
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pandas as pd

from core.cache import CacheSession, cache_key
from core.config import AppConfig, get_config
from core.data_source import (
    AkShareDataSource,
    DataSourceError,
    HybridDataSource,
    TushareDataSource,
)
from core.indicators import TechnicalIndicators
from core.scorer import MarketScorer
from core.database import get_db

if TYPE_CHECKING:
    from core.data_source import DataSource

logger = logging.getLogger(__name__)


class AnalysisService:
    """分析服务 — V2.2 龙虎榜版"""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or get_config()
        self.ds_config = self.config.data_source
        self._data_source: DataSource | None = None
        self._scorer = MarketScorer(self.config.scoring)

    def _get_data_source(self, provider: str | None = None) -> DataSource:
        if self._data_source is not None:
            return self._data_source
        provider = provider or self.ds_config.provider
        if provider == "akshare":
            self._data_source = AkShareDataSource(self.ds_config)
        elif provider == "tushare":
            self._data_source = TushareDataSource(self.ds_config.tushare_token, self.ds_config)
        else:
            self._data_source = HybridDataSource(self.ds_config)
        logger.info(f"数据源初始化: {provider}")
        return self._data_source

    def run_analysis(
        self,
        scenario: str = "mixed",
        data_source: str = "hybrid",
        days: int = 30,
        policy_scores: dict | None = None,
        save_to_db: bool = True,
    ) -> dict:
        """执行完整分析 — 逐维度捕获异常，龙虎榜作为投资者结构数据源"""
        logger.info(f"开始分析: scenario={scenario}, source={data_source}, days={days}")

        ds = self._get_data_source(data_source)
        cache_session = CacheSession()
        db = get_db() if save_to_db else None
        etf_codes = list(self.config.etf_watchlist.get("broad_based", {}).keys())

        data_results: dict[str, dict] = {}

        # ── 维度 3: ETF 资金流向 ──
        logger.info("获取 ETF 资金流向...")
        try:
            def _fetch_etf():
                return ds.get_etf_flow(etf_codes, days=days)
            key = cache_key("etf_flow", *etf_codes, days=days)
            etf_flow = cache_session.get_or_compute(key, _fetch_etf)
            data_results["etf_flow"] = {"status": "ok", "records": len(etf_flow), "error": None, "data": etf_flow}
            logger.info(f"✅ ETF 资金流向: {len(etf_flow)} 条")
        except DataSourceError as e:
            data_results["etf_flow"] = {"status": "failed", "records": 0, "error": str(e), "data": pd.DataFrame()}
            logger.warning(f"❌ ETF 资金流向: {e}")

        # ── 维度 1: 指数行情 ──
        logger.info("获取指数行情...")
        try:
            def _fetch_index():
                return ds.get_index_data(self.config.market.get("index_code", "000001"), days=days)
            key = cache_key("index_data", days=days)
            index_data = cache_session.get_or_compute(key, _fetch_index)
            data_results["index_data"] = {"status": "ok", "records": len(index_data), "error": None, "data": index_data}
            logger.info(f"✅ 指数行情: {len(index_data)} 条")
        except DataSourceError as e:
            data_results["index_data"] = {"status": "failed", "records": 0, "error": str(e), "data": pd.DataFrame()}
            logger.warning(f"❌ 指数行情: {e}")

        # ═══════════════════════════════════════════════════════════════
        # 维度 4: 投资者结构 — V2.2 核心改进：传统数据 + 龙虎榜
        # ═══════════════════════════════════════════════════════════════
        logger.info("获取投资者结构数据（尝试传统数据 → 龙虎榜）...")
        investor_data = pd.DataFrame()
        lhb_data = pd.DataFrame()
        investor_source_note = ""

        # 尝试 1: 传统投资者结构数据
        try:
            def _fetch_investor():
                return ds.get_investor_flow(days=days)
            key = cache_key("investor_flow", days=days)
            investor_data = cache_session.get_or_compute(key, _fetch_investor)
            if not investor_data.empty:
                data_results["investor_data"] = {
                    "status": "ok", "records": len(investor_data), "error": None,
                    "data": investor_data, "source": "传统资金流向"
                }
                investor_source_note = "传统资金流向数据"
                logger.info(f"✅ 投资者结构（传统数据）: {len(investor_data)} 条")
        except DataSourceError as e:
            logger.info(f"传统投资者结构不可用: {e}，尝试龙虎榜...")

        # 尝试 2: 龙虎榜机构席位数据
        if investor_data.empty:
            try:
                def _fetch_lhb():
                    return ds.get_lhb_data(days=days)
                key = cache_key("lhb_data", days=days)
                lhb_data = cache_session.get_or_compute(key, _fetch_lhb)
                if not lhb_data.empty:
                    data_results["investor_data"] = {
                        "status": "ok", "records": len(lhb_data), "error": None,
                        "data": lhb_data, "source": "龙虎榜机构席位",
                        "lhb_columns": list(lhb_data.columns),
                    }
                    investor_source_note = "龙虎榜机构席位数据"
                    logger.info(f"✅ 投资者结构（龙虎榜）: {len(lhb_data)} 条, 列: {list(lhb_data.columns)}")
                else:
                    data_results["investor_data"] = {
                        "status": "failed", "records": 0,
                        "error": "龙虎榜数据为空", "data": pd.DataFrame()
                    }
                    logger.warning("❌ 龙虎榜数据为空")
            except DataSourceError as e:
                data_results["investor_data"] = {
                    "status": "failed", "records": 0, "error": str(e), "data": pd.DataFrame()
                }
                logger.warning(f"❌ 投资者结构（龙虎榜）: {e}")

        # ── 北向资金 ──
        logger.info("获取北向资金...")
        try:
            def _fetch_north():
                return ds.get_northbound_flow(days=days)
            key = cache_key("northbound_flow", days=days)
            northbound_data = cache_session.get_or_compute(key, _fetch_north)
            data_results["northbound_data"] = {"status": "ok", "records": len(northbound_data), "error": None, "data": northbound_data}
            logger.info(f"✅ 北向资金: {len(northbound_data)} 条")
        except DataSourceError as e:
            data_results["northbound_data"] = {"status": "failed", "records": 0, "error": str(e), "data": pd.DataFrame()}
            logger.warning(f"❌ 北向资金: {e}")

        # ── 两融余额 ──
        logger.info("获取两融余额...")
        try:
            def _fetch_margin():
                return ds.get_margin_balance(days=days)
            key = cache_key("margin_balance", days=days)
            margin_data = cache_session.get_or_compute(key, _fetch_margin)
            data_results["margin_data"] = {"status": "ok", "records": len(margin_data), "error": None, "data": margin_data}
            logger.info(f"✅ 两融余额: {len(margin_data)} 条")
        except DataSourceError as e:
            data_results["margin_data"] = {"status": "failed", "records": 0, "error": str(e), "data": pd.DataFrame()}
            logger.warning(f"❌ 两融余额: {e}")

        # ═══════════════════════════════════════════════════════════════
        # 提取实际数据
        # ═══════════════════════════════════════════════════════════════
        etf_flow = data_results["etf_flow"]["data"]
        index_data = data_results["index_data"]["data"]
        investor_data = data_results["investor_data"].get("data", pd.DataFrame())
        # 注意：investor_data 可能是传统数据或龙虎榜数据，由 scorer 处理
        northbound_data = data_results["northbound_data"]["data"]
        margin_data = data_results["margin_data"]["data"]

        # ═══════════════════════════════════════════════════════════════
        # 保存原始数据到数据库
        # ═══════════════════════════════════════════════════════════════
        if db and save_to_db:
            saved_count = 0
            try:
                if not etf_flow.empty:
                    db.save_etf_flow(etf_flow); saved_count += 1
                if not index_data.empty:
                    db.save_index_data(index_data); saved_count += 1
                if not northbound_data.empty:
                    db.save_northbound_flow(northbound_data); saved_count += 1
                if not margin_data.empty:
                    db.save_margin_balance(margin_data); saved_count += 1
                # 保存龙虎榜数据（如果可用）
                if not lhb_data.empty:
                    logger.info("龙虎榜数据已获取（用于投资者结构评分）")
                logger.info(f"数据库保存完成: {saved_count}/4 类数据")
            except Exception as e:
                logger.error(f"数据库保存失败: {e}")

        # ═══════════════════════════════════════════════════════════════
        # 计算指标
        # ═══════════════════════════════════════════════════════════════
        logger.info("计算技术指标...")

        if not index_data.empty:
            index_data = TechnicalIndicators.calc_all_market_position(index_data, self.config.thresholds)

        if not etf_flow.empty:
            etf_flow = TechnicalIndicators.calc_all_etf_flow(etf_flow, self.config.thresholds)

        # 投资者结构指标：传统数据或龙虎榜数据
        if not investor_data.empty and "institution" in investor_data.columns:
            investor_data = TechnicalIndicators.calc_institution_retail_ratio(investor_data)
        elif not lhb_data.empty:
            lhb_data = TechnicalIndicators.calc_lhb_indicators(lhb_data)

        if not northbound_data.empty:
            northbound_data = TechnicalIndicators.calc_all_northbound(northbound_data, self.config.thresholds)

        if not index_data.empty:
            index_data, margin_data = TechnicalIndicators.calc_all_volume_price(index_data, margin_data)

        # ═══════════════════════════════════════════════════════════════
        # 评分 — V2.2: 传入 lhb_data 作为投资者结构备选
        # ═══════════════════════════════════════════════════════════════
        logger.info("计算综合评分...")
        result = self._scorer.calculate(
            index_data=index_data,
            etf_data=etf_flow,
            investor_data=investor_data if "institution" in investor_data.columns else pd.DataFrame(),
            lhb_data=lhb_data if not lhb_data.empty else None,
            policy_scores=policy_scores,
            margin_data=margin_data if not margin_data.empty else None,
        )
        result["data_source"] = data_source

        # ═══════════════════════════════════════════════════════════════
        # 保存分析结果
        # ═══════════════════════════════════════════════════════════════
        if db and save_to_db:
            try:
                db.save_analysis_result(
                    score=result["total_score"],
                    probability=result["adjustment_probability"],
                    action=result["action"],
                    action_level=result["action_level"],
                    dimension_scores=result.get("dimension_scores", {}),
                    reasons=result.get("reasons", []),
                    data_source=data_source,
                )
                logger.info("分析结果已保存到数据库")
            except Exception as e:
                logger.error(f"分析结果保存失败: {e}")

        # ═══════════════════════════════════════════════════════════════
        # 组装完整结果
        # ═══════════════════════════════════════════════════════════════
        result["data_summary"] = {
            "etf_flow": {
                "status": data_results["etf_flow"]["status"],
                "records": data_results["etf_flow"]["records"],
                "error": data_results["etf_flow"]["error"],
            },
            "index_data": {
                "status": data_results["index_data"]["status"],
                "records": data_results["index_data"]["records"],
                "error": data_results["index_data"]["error"],
            },
            "investor_data": {
                "status": data_results["investor_data"]["status"],
                "records": data_results["investor_data"]["records"],
                "error": data_results["investor_data"].get("error"),
                "source": data_results["investor_data"].get("source", ""),
            },
            "northbound_data": {
                "status": data_results["northbound_data"]["status"],
                "records": data_results["northbound_data"]["records"],
                "error": data_results["northbound_data"]["error"],
            },
            "margin_data": {
                "status": data_results["margin_data"]["status"],
                "records": data_results["margin_data"]["records"],
                "error": data_results["margin_data"]["error"],
            },
        }

        result["data_availability"] = {
            dim: info["status"] == "ok" for dim, info in result["data_summary"].items()
        }
        result["cache_stats"] = cache_session.stats

        logger.info(
            f"分析完成: 得分={result['total_score']}, 等级={result['action_level']}, "
            f"可用维度={result['available_count']}/5"
        )

        return result

    def get_dimension_details(self) -> dict:
        return self._scorer.get_dimension_details()
