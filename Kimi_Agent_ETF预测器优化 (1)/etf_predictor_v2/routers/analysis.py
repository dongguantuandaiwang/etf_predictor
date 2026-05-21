"""API 路由 V2.1 — 数据诚信版

返回数据明确标注各维度可用性，绝不隐瞒数据缺失。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from core.cache import CacheSession
from core.config import get_config
from core.database import get_db
from models.schemas import (
    AnalysisRequest,
    AnalysisResponse,
    CacheStatsResponse,
    ConfigResponse,
    DataSourceStatus,
    DataSummaryResponse,
    DimensionScores,
    DimensionWeights,
    FullAnalysisRequest,
    HealthCheckResponse,
)
from services.analysis_service import AnalysisService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v2", tags=["analysis"])

# 服务实例（单例）
_service: AnalysisService | None = None

def get_service() -> AnalysisService:
    global _service
    if _service is None:
        _service = AnalysisService(get_config())
    return _service


def _build_response(result: dict) -> AnalysisResponse:
    """将服务层结果转换为 API 响应"""
    dim_scores = result.get("dimension_scores", {})
    dim_weights = result.get("dimension_weights", {})
    availability = result.get("availability", {})
    data_summary = result.get("data_summary", {})

    return AnalysisResponse(
        timestamp=datetime.now().isoformat(),
        risk_level=result["action_level"],
        total_score=result["total_score"],
        adjustment_probability=result["adjustment_probability"],
        action=result["action"],
        dimension_scores=DimensionScores(**dim_scores),
        dimension_weights=DimensionWeights(**dim_weights),
        availability=availability,
        available_count=result.get("available_count", 0),
        missing_count=result.get("missing_count", 0),
        available_dimensions=result.get("available_dimensions", []),
        missing_dimensions=result.get("missing_dimensions", []),
        reasons=result.get("reasons", []),
        disclaimer=result.get("disclaimer", ""),
        data_source=result["data_source"],
        data_summary={
            k: DataSourceStatus(**v) for k, v in data_summary.items()
        },
        db_saved=True,
    )


@router.post("/analyze", response_model=AnalysisResponse, summary="执行预警分析")
async def analyze(request: AnalysisRequest) -> AnalysisResponse:
    """执行 ETF 赎回预警分析

    获取实时数据，计算五维评分，返回风险评估结果。
    如果某些数据源不可用，对应维度将标记为缺失，权重动态重分配。
    """
    try:
        service = get_service()
        result = service.run_analysis(
            scenario=request.scenario,
            data_source=request.data_source,
            days=request.days,
            save_to_db=True,
        )
        return _build_response(result)
    except Exception as e:
        logger.error(f"Analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze/full", response_model=AnalysisResponse, summary="完整分析（含政策参数）")
async def analyze_full(request: FullAnalysisRequest) -> AnalysisResponse:
    """执行完整分析，支持自定义政策参数"""
    try:
        service = get_service()
        policy_scores = None
        if request.policy:
            policy_scores = {
                "monetary": request.policy.monetary_policy_score,
                "fiscal": request.policy.fiscal_policy_score,
                "regulatory": request.policy.regulatory_score,
                "liquidity": request.policy.liquidity_score,
            }

        result = service.run_analysis(
            scenario=request.scenario,
            data_source=request.data_source,
            days=request.days,
            policy_scores=policy_scores,
            save_to_db=request.save_to_db,
        )
        return _build_response(result)
    except Exception as e:
        logger.error(f"Full analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/dimensions", summary="获取评分维度说明")
async def get_dimensions() -> dict[str, Any]:
    """返回五维评分的详细说明和权重"""
    service = get_service()
    return service.get_dimension_details()


@router.get("/config", response_model=ConfigResponse, summary="获取系统配置")
async def get_app_config() -> ConfigResponse:
    """返回当前系统配置（脱敏）"""
    cfg = get_config()
    return ConfigResponse(
        data_source_provider=cfg.data_source.provider,
        database_url=cfg.database.url.split("://")[0] + "://***",
        scoring_weights=cfg.scoring.weights,
        thresholds={
            "danger": cfg.scoring.danger,
            "warning": cfg.scoring.warning,
            "caution": cfg.scoring.caution,
        },
        etf_watchlist=cfg.etf_watchlist,
        cache_enabled=cfg.data_source.cache_enabled,
        cache_ttl=cfg.data_source.cache_ttl,
    )


@router.get("/health", response_model=HealthCheckResponse, summary="健康检查")
async def health_check() -> HealthCheckResponse:
    """系统健康状态检查"""
    cfg = get_config()

    akshare_ok = False
    try:
        import akshare
        akshare_ok = True
    except ImportError:
        pass

    tushare_ok = False
    try:
        import tushare
        tushare_ok = bool(cfg.data_source.tushare_token)
    except ImportError:
        pass

    db_ok = False
    try:
        db = get_db()
        db.get_data_summary()
        db_ok = True
    except Exception:
        pass

    status = "healthy" if db_ok else "degraded"
    if not akshare_ok:
        status = "critical"

    return HealthCheckResponse(
        status=status,
        version="2.1.0",
        timestamp=datetime.now().isoformat(),
        akshare_available=akshare_ok,
        tushare_available=tushare_ok,
        database_connected=db_ok,
    )


@router.get("/cache/stats", response_model=CacheStatsResponse, summary="缓存统计")
async def cache_stats() -> CacheStatsResponse:
    """返回最新缓存会话的统计信息"""
    session = CacheSession()
    stats = session.stats
    return CacheStatsResponse(**stats)


@router.post("/cache/clear", summary="清空缓存")
async def cache_clear() -> dict[str, str]:
    """清空所有内存缓存"""
    session = CacheSession()
    session.clear()
    return {"status": "ok", "message": "Cache cleared"}


@router.get("/data/summary", response_model=DataSummaryResponse, summary="数据汇总")
async def data_summary() -> DataSummaryResponse:
    """返回数据库中各表的数据统计"""
    try:
        db = get_db()
        summary = db.get_data_summary()
        return DataSummaryResponse(
            etf_flow=summary.get("etf_flow", {}),
            index_data=summary.get("index_data", {}),
            northbound_flow=summary.get("northbound_flow", {}),
            margin_balance=summary.get("margin_balance", {}),
            analysis_result=summary.get("analysis_result", {}),
        )
    except Exception as e:
        logger.error(f"Data summary error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/data/history/analysis", summary="获取分析历史")
async def analysis_history(
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """获取历史分析结果"""
    try:
        db = get_db()
        df = db.get_analysis_history(limit=limit)
        if df.empty:
            return []
        return df.to_dict("records")
    except Exception as e:
        logger.error(f"History error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
