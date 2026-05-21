# -*- coding: utf-8 -*-
"""
API 路由定义
"""
from __future__ import print_function, unicode_literals

import io
import json
import os
import sys

import numpy as np
import yaml
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ConfigResponse,
    HealthResponse,
    MetricsBundle,
    ScoreResultResponse,
)
from services.analysis_service import AnalysisService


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


router = APIRouter()

# 加载配置
_config_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.yaml")
if os.path.exists(_config_path):
    with io.open(_config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
else:
    # 默认配置
    config = {
        "thresholds": {
            "etf_outflow": {"yellow": 50, "red": 300},
            "consecutive_outflow": {"yellow": 3, "red": 7},
            "weekly_decline": {"yellow": 0.05, "red": 0.15},
            "institution_sell": {"yellow": 200, "red": 500},
            "retail_buy": {"yellow": 200, "red": 500},
            "northbound_outflow": {"yellow": 50, "red": 100},
        },
        "scoring": {
            "weights": {
                "market_position": 0.20,
                "policy_event": 0.15,
                "etf_flow": 0.30,
                "investor_structure": 0.20,
                "volume_price": 0.15,
            },
            "danger": 80,
            "warning": 60,
            "caution": 40,
            "normal": 40,
        },
        "etf_watchlist": {
            "broad_based": {
                "510300": "华泰柏瑞沪深300ETF",
                "510310": "易方达沪深300ETF",
                "510050": "华夏上证50ETF",
                "510500": "南方中证500ETF",
                "512100": "南方中证1000ETF",
                "159915": "易方达创业板ETF",
            }
        },
    }

# 初始化服务
_service = None


def get_service():
    """获取服务实例（懒加载）"""
    global _service
    if _service is None:
        _service = AnalysisService(config)
    return _service


@router.post("/analyze")
async def analyze(request: AnalyzeRequest):
    """
    执行 ETF 预警分析

    - **mode**: 运行模式 (mock/live)
    - **scenario**: 模拟场景 (normal/crash_top/panic_bottom/structure_shift/mixed)
    """
    try:
        service = get_service()
        result = service.analyze(mode=request.mode.value, scenario=request.scenario.value)

        # 使用自定义编码器处理 numpy 类型
        return JSONResponse(
            content=json.loads(json.dumps(result, cls=NumpyEncoder))
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail="分析失败: {}".format(str(e)))


@router.get("/config", response_model=ConfigResponse)
async def get_config():
    """获取当前配置"""
    return ConfigResponse(**config)


@router.get("/health", response_model=HealthResponse)
async def health():
    """健康检查"""
    return HealthResponse(status="ok")
