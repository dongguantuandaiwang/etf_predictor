"""Pydantic 数据模型 V2.2 — 龙虎榜数据诚信版
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "example": {"scenario": "mixed", "data_source": "hybrid", "days": 30}
    })
    scenario: str = Field(default="mixed")
    data_source: str = Field(default="hybrid")
    days: int = Field(default=30, ge=5, le=365)

    @field_validator("scenario")
    @classmethod
    def _v_scenario(cls, v: str) -> str:
        if v not in {"mixed", "crash_top", "panic_bottom", "structure_shift"}:
            raise ValueError("invalid scenario")
        return v

    @field_validator("data_source")
    @classmethod
    def _v_source(cls, v: str) -> str:
        if v not in {"akshare", "tushare", "hybrid"}:
            raise ValueError("invalid data_source")
        return v


class PolicyInput(BaseModel):
    monetary_policy_score: float = Field(default=50, ge=0, le=100)
    fiscal_policy_score: float = Field(default=50, ge=0, le=100)
    regulatory_score: float = Field(default=50, ge=0, le=100)
    liquidity_score: float = Field(default=50, ge=0, le=100)


class FullAnalysisRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "scenario": "mixed", "data_source": "hybrid", "days": 30,
            "policy": {"monetary_policy_score": 70, "fiscal_policy_score": 60,
                       "regulatory_score": 80, "liquidity_score": 65}
        }
    })
    scenario: str = "mixed"
    data_source: str = "hybrid"
    days: int = Field(default=30, ge=5, le=365)
    policy: PolicyInput | None = None
    save_to_db: bool = Field(default=True)
    generate_charts: bool = Field(default=True)


class DimensionScores(BaseModel):
    market_position: float | None = Field(None)
    policy_event: float | None = Field(None)
    etf_flow: float | None = Field(None)
    investor_structure: float | None = Field(None)
    volume_price: float | None = Field(None)


class DimensionWeights(BaseModel):
    market_position: float
    policy_event: float
    etf_flow: float
    investor_structure: float
    volume_price: float


class DataSourceStatus(BaseModel):
    status: str
    records: int = 0
    error: str | None = None
    source: str | None = None  # V2.2: 标注数据来源（如"龙虎榜机构席位"）


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "timestamp": "2025-05-21T10:30:00",
            "risk_level": "caution",
            "total_score": 58.2,
            "adjustment_probability": 70.0,
            "action": "建议保持关注，暂停加仓",
            "dimension_scores": {
                "market_position": 60.5, "policy_event": None,
                "etf_flow": 75.0, "investor_structure": 55.0, "volume_price": 48.3
            },
            "dimension_weights": {
                "market_position": 0.308, "policy_event": 0.0,
                "etf_flow": 0.462, "investor_structure": 0.308, "volume_price": 0.231
            },
            "availability": {
                "market_position": True, "policy_event": False,
                "etf_flow": True, "investor_structure": True, "volume_price": True
            },
            "available_count": 4,
            "missing_count": 1,
            "available_dimensions": ["市场位置", "ETF资金流向", "投资者结构", "量价关系"],
            "missing_dimensions": ["政策事件"],
            "reasons": ["ETF 出现显著净流出"],
            "disclaimer": "⚠️ 部分数据缺失（政策事件），基于 4/5 个维度评分，参考价值有限",
            "investor_source": "龙虎榜机构席位数据",
            "data_source": "hybrid",
            "data_summary": {
                "etf_flow": {"status": "ok", "records": 30, "error": None},
                "index_data": {"status": "ok", "records": 60, "error": None},
                "investor_data": {"status": "ok", "records": 10, "error": None, "source": "龙虎榜机构席位"},
            },
            "db_saved": True,
        }
    })
    timestamp: str
    risk_level: str
    total_score: float = Field(..., ge=0, le=100)
    adjustment_probability: float = Field(..., ge=0, le=100)
    action: str
    dimension_scores: DimensionScores
    dimension_weights: DimensionWeights
    availability: dict[str, bool]
    available_count: int = Field(..., ge=0, le=5)
    missing_count: int = Field(..., ge=0, le=5)
    available_dimensions: list[str]
    missing_dimensions: list[str]
    reasons: list[str]
    disclaimer: str
    investor_source: str = ""  # V2.2: 投资者结构数据来源标注
    data_source: str
    data_summary: dict[str, DataSourceStatus]
    db_saved: bool = False
    chart_paths: dict[str, str] | None = None


class HealthCheckResponse(BaseModel):
    status: str
    version: str = "2.2.0"
    timestamp: str
    akshare_available: bool
    tushare_available: bool
    database_connected: bool


class ConfigResponse(BaseModel):
    data_source_provider: str
    database_url: str
    scoring_weights: dict[str, float]
    thresholds: dict[str, int]
    etf_watchlist: dict[str, dict[str, str]]
    cache_enabled: bool
    cache_ttl: int


class DataSummaryResponse(BaseModel):
    etf_flow: dict[str, Any]
    index_data: dict[str, Any]
    northbound_flow: dict[str, Any]
    margin_balance: dict[str, Any]
    analysis_result: dict[str, Any]
