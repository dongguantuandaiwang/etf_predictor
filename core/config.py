"""统一配置管理模块

支持从 YAML 配置文件和环境变量加载配置，
并提供配置验证和默认值。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()


@dataclass
class DatabaseConfig:
    """数据库配置"""
    url: str = "sqlite:///data/etf_predictor.db"
    echo: bool = False
    pool_size: int = 5
    max_overflow: int = 10

    @classmethod
    def from_dict(cls, data: dict) -> DatabaseConfig:
        return cls(
            url=data.get("url", cls.url),
            echo=data.get("echo", cls.echo),
            pool_size=data.get("pool_size", cls.pool_size),
            max_overflow=data.get("max_overflow", cls.max_overflow),
        )


@dataclass
class DataSourceConfig:
    """数据源配置"""
    provider: str = "hybrid"  # mock | akshare | tushare | hybrid
    tushare_token: str = ""
    history_days: int = 60
    request_timeout: int = 30  # 请求超时秒数
    max_retries: int = 3
    retry_delay: float = 2.0
    sources: dict = field(default_factory=lambda: {
        "etf_flow": "akshare",
        "index_data": "akshare",
        "northbound_flow": "akshare",
        "margin_balance": "akshare",
        "investor_flow": "mock",
    })
    cache_enabled: bool = True
    cache_ttl: int = 300  # 缓存秒数

    @classmethod
    def from_dict(cls, data: dict) -> DataSourceConfig:
        return cls(
            provider=data.get("provider", cls.provider),
            tushare_token=data.get("tushare_token", os.getenv("TUSHARE_TOKEN", "")),
            history_days=data.get("history_days", cls.history_days),
            request_timeout=data.get("request_timeout", cls.request_timeout),
            max_retries=data.get("max_retries", cls.max_retries),
            retry_delay=data.get("retry_delay", cls.retry_delay),
            sources=data.get("sources", cls.sources),
            cache_enabled=data.get("cache_enabled", cls.cache_enabled),
            cache_ttl=data.get("cache_ttl", cls.cache_ttl),
        )


@dataclass
class ScoringConfig:
    """评分配置"""
    weights: dict = field(default_factory=lambda: {
        "market_position": 0.20,
        "policy_event": 0.15,
        "etf_flow": 0.30,
        "investor_structure": 0.20,
        "volume_price": 0.15,
    })
    danger: int = 80
    warning: int = 60
    caution: int = 40

    @classmethod
    def from_dict(cls, data: dict) -> ScoringConfig:
        return cls(
            weights=data.get("weights", cls.weights),
            danger=data.get("danger", cls.danger),
            warning=data.get("warning", cls.warning),
            caution=data.get("caution", cls.caution),
        )


@dataclass
class ThresholdConfig:
    """阈值配置"""
    etf_outflow: dict = field(default_factory=lambda: {"yellow": 50, "red": 300})
    consecutive_outflow: dict = field(default_factory=lambda: {"yellow": 3, "red": 7})
    weekly_decline: dict = field(default_factory=lambda: {"yellow": 0.05, "red": 0.15})
    institution_sell: dict = field(default_factory=lambda: {"yellow": 200, "red": 500})
    retail_buy: dict = field(default_factory=lambda: {"yellow": 200, "red": 500})
    northbound_outflow: dict = field(default_factory=lambda: {"yellow": 50, "red": 100})
    high_threshold: float = 4200.0
    bias_rate: float = 0.05
    pe_upper: float = 14.0

    @classmethod
    def from_dict(cls, data: dict) -> ThresholdConfig:
        return cls(
            etf_outflow=data.get("etf_outflow", cls.etf_outflow),
            consecutive_outflow=data.get("consecutive_outflow", cls.consecutive_outflow),
            weekly_decline=data.get("weekly_decline", cls.weekly_decline),
            institution_sell=data.get("institution_sell", cls.institution_sell),
            retail_buy=data.get("retail_buy", cls.retail_buy),
            northbound_outflow=data.get("northbound_outflow", cls.northbound_outflow),
            high_threshold=data.get("high_threshold", cls.high_threshold),
            bias_rate=data.get("bias_rate", cls.bias_rate),
            pe_upper=data.get("pe_upper", cls.pe_upper),
        )


@dataclass
class AppConfig:
    """应用主配置"""
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    data_source: DataSourceConfig = field(default_factory=DataSourceConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    thresholds: ThresholdConfig = field(default_factory=ThresholdConfig)
    etf_watchlist: dict = field(default_factory=lambda: {
        "broad_based": {
            "510300": "华泰柏瑞沪深300ETF",
            "510310": "易方达沪深300ETF",
            "510050": "华夏上证50ETF",
            "510500": "南方中证500ETF",
            "512100": "南方中证1000ETF",
            "159915": "易方达创业板ETF",
        },
        "thematic": {
            "512480": "半导体ETF",
            "512690": "酒ETF",
            "513130": "恒生科技ETF",
            "512400": "有色金属ETF",
        },
    })
    market: dict = field(default_factory=lambda: {
        "index_code": "000001",
        "consecutive_rise_days": 10,
    })
    output: dict = field(default_factory=lambda: {
        "dir": "./output",
        "formats": ["png", "html", "json"],
        "dpi": 150,
    })

    @classmethod
    def load(cls, path: str | None = None) -> AppConfig:
        """从文件加载配置，支持 YAML 和环境变量覆盖
        
        优先级: 环境变量 > YAML 文件 > 默认值
        """
        config_dict: dict[str, Any] = {}
        
        # 尝试加载 YAML 文件
        if path and Path(path).exists():
            with open(path, "r", encoding="utf-8") as f:
                config_dict = yaml.safe_load(f) or {}
        elif Path("config.yaml").exists():
            with open("config.yaml", "r", encoding="utf-8") as f:
                config_dict = yaml.safe_load(f) or {}
        
        # 从环境变量读取敏感配置
        if os.getenv("TUSHARE_TOKEN"):
            if "data_source" not in config_dict:
                config_dict["data_source"] = {}
            config_dict["data_source"]["tushare_token"] = os.getenv("TUSHARE_TOKEN")
        
        if os.getenv("DATABASE_URL"):
            if "database" not in config_dict:
                config_dict["database"] = {}
            config_dict["database"]["url"] = os.getenv("DATABASE_URL")
        
        return cls._from_dict(config_dict)
    
    @classmethod
    def _from_dict(cls, data: dict) -> AppConfig:
        return cls(
            database=DatabaseConfig.from_dict(data.get("database", {})),
            data_source=DataSourceConfig.from_dict(data.get("data_source", {})),
            scoring=ScoringConfig.from_dict(data.get("scoring", {})),
            thresholds=ThresholdConfig.from_dict(data.get("thresholds", {})),
            etf_watchlist=data.get("etf_watchlist", cls.etf_watchlist),
            market=data.get("market", cls.market),
            output=data.get("output", cls.output),
        )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        from dataclasses import asdict
        return asdict(self)


# 全局配置实例
_config: AppConfig | None = None


def get_config() -> AppConfig:
    """获取全局配置（单例模式）"""
    global _config
    if _config is None:
        _config = AppConfig.load()
    return _config


def reload_config(path: str | None = None) -> AppConfig:
    """重新加载配置"""
    global _config
    _config = AppConfig.load(path)
    return _config
