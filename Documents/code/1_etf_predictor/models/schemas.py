# -*- coding: utf-8 -*-
"""
Pydantic 模型定义
用于 API 请求/响应验证和 OpenAPI 文档生成
"""
from __future__ import print_function, unicode_literals

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel


class ScenarioEnum(str, Enum):
    """模拟场景枚举"""
    normal = "normal"
    crash_top = "crash_top"
    panic_bottom = "panic_bottom"
    structure_shift = "structure_shift"
    mixed = "mixed"


class ModeEnum(str, Enum):
    """运行模式枚举"""
    mock = "mock"
    live = "live"


class AnalyzeRequest(BaseModel):
    """分析请求模型"""
    mode: ModeEnum = ModeEnum.mock
    scenario: ScenarioEnum = ScenarioEnum.mixed


class ETFFlowMetricsResponse(BaseModel):
    """ETF 流向指标响应"""
    daily_net_inflow: float
    consecutive_outflow_days: int
    weekly_share_change_pct: float
    broad_vs_thematic: str
    total_broad_outflow_5d: float
    alert_level: str


class InvestorStructureResponse(BaseModel):
    """投资者结构指标响应"""
    institution_net: float
    retail_net: float
    big_household_net: float
    signal_type: str
    description: str


class MarketPositionResponse(BaseModel):
    """市场位置指标响应"""
    current_index: float
    consecutive_rise_days: int
    bias_rate: float
    is_high_position: bool
    pe_ratio: Optional[float] = None


class VolumePriceResponse(BaseModel):
    """量价背离指标响应"""
    divergence_type: str
    volume_trend: str
    price_trend: str
    description: str


class NorthboundResponse(BaseModel):
    """北向资金指标响应"""
    latest: float
    last5_sum: float
    alert_level: str
    description: str


class ScoreResultResponse(BaseModel):
    """评分结果响应"""
    total_score: float
    adjustment_probability: float
    action: str
    action_level: str
    dimension_scores: Dict[str, float]
    reasons: List[str]


class MetricsBundle(BaseModel):
    """指标包"""
    etf: Dict
    investor: Dict
    market: Dict
    volume_price: Dict
    northbound: Dict


class AnalyzeResponse(BaseModel):
    """分析响应模型"""
    score: ScoreResultResponse
    metrics: MetricsBundle
    charts: Dict[str, str]


class ConfigResponse(BaseModel):
    """配置响应模型"""
    thresholds: Dict
    scoring: Dict
    etf_watchlist: Dict
    market: Optional[Dict] = None
    output: Optional[Dict] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
