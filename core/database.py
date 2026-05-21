"""数据持久化层

基于 SQLAlchemy 2.0 的数据库抽象层，支持 SQLite（本地）和 PostgreSQL（云端）。
自动创建表结构，提供历史数据存储和查询功能。

表结构:
- etf_flow: ETF 资金流向历史
- index_data: 指数行情历史
- northbound_flow: 北向资金历史
- margin_balance: 两融余额历史
- analysis_result: 分析结果历史
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Generator, TypeVar

import pandas as pd
from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import get_config

logger = logging.getLogger(__name__)

T = TypeVar("T", bound="Base")


class Base(DeclarativeBase):
    """ORM 基类"""
    pass


class ETFFlowRecord(Base):
    """ETF 资金流向记录"""
    __tablename__ = "etf_flow"
    __table_args__ = (
        Index("idx_etf_flow_date_code", "date", "etf_code"),
        Index("idx_etf_flow_date", "date"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(DateTime, nullable=False)
    etf_code = Column(String(20), nullable=False)
    etf_name = Column(String(100))
    net_inflow = Column(Float, default=0.0)  # 净流入(亿元)
    category = Column(String(20), default="broad_based")  # broad_based | thematic
    created_at = Column(DateTime, default=datetime.utcnow)


class IndexDataRecord(Base):
    """指数行情记录"""
    __tablename__ = "index_data"
    __table_args__ = (
        Index("idx_index_date", "date", "index_code"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(DateTime, nullable=False)
    index_code = Column(String(20), default="000001")
    close = Column(Float)
    volume = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)


class NorthboundFlowRecord(Base):
    """北向资金记录"""
    __tablename__ = "northbound_flow"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(DateTime, nullable=False, unique=True)
    net_inflow = Column(Float)  # 净买入额(亿元)
    created_at = Column(DateTime, default=datetime.utcnow)


class MarginBalanceRecord(Base):
    """两融余额记录"""
    __tablename__ = "margin_balance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(DateTime, nullable=False)
    market = Column(String(10), default="SH")  # SH | SZ | TOTAL
    balance = Column(Float)  # 融资融券余额
    created_at = Column(DateTime, default=datetime.utcnow)


class AnalysisResultRecord(Base):
    """分析结果记录"""
    __tablename__ = "analysis_result"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    total_score = Column(Float)
    adjustment_probability = Column(Float)
    action = Column(String(200))
    action_level = Column(String(20))
    dimension_scores = Column(String(1000))  # JSON 字符串
    reasons = Column(String(2000))
    data_source = Column(String(20))


class DatabaseManager:
    """数据库管理器（单例模式）"""
    
    _instance: DatabaseManager | None = None
    
    def __new__(cls) -> DatabaseManager:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self) -> None:
        if self._initialized:
            return
        
        self._initialized = True
        self.config = get_config().database
        self._engine = None
        self._session_factory = None
        self._connect()
    
    def _connect(self) -> None:
        """建立数据库连接"""
        try:
            self._engine = create_engine(
                self.config.url,
                echo=self.config.echo,
                pool_size=self.config.pool_size,
                max_overflow=self.config.max_overflow,
            )
            self._session_factory = sessionmaker(bind=self._engine)
            
            # 自动创建表
            Base.metadata.create_all(self._engine)
            logger.info(f"Database connected: {self.config.url.split('://')[0]}://***")
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            raise
    
    @property
    def engine(self):
        return self._engine
    
    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """提供事务性会话上下文管理器"""
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Session error: {e}")
            raise
        finally:
            session.close()
    
    # ==================== ETF 资金流向 ====================
    
    def save_etf_flow(self, df: pd.DataFrame) -> int:
        """保存 ETF 资金流向数据
        
        Returns:
            插入的记录数
        """
        if df.empty:
            return 0
        
        required_cols = {"date", "etf_code", "net_inflow"}
        if not required_cols.issubset(df.columns):
            logger.warning(f"ETF flow data missing required columns: {required_cols - set(df.columns)}")
            return 0
        
        count = 0
        with self.session() as s:
            for _, row in df.iterrows():
                record = ETFFlowRecord(
                    date=pd.to_datetime(row["date"]),
                    etf_code=str(row["etf_code"]),
                    etf_name=str(row.get("etf_name", "")),
                    net_inflow=float(row["net_inflow"]),
                    category=str(row.get("category", "broad_based")),
                )
                s.merge(record)  # merge = insert or update
                count += 1
        
        logger.info(f"Saved {count} ETF flow records")
        return count
    
    def get_etf_flow(
        self,
        etf_code: str | None = None,
        category: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 500,
    ) -> pd.DataFrame:
        """查询 ETF 资金流向数据"""
        with self.session() as s:
            query = s.query(ETFFlowRecord)
            
            if etf_code:
                query = query.filter(ETFFlowRecord.etf_code == etf_code)
            if category:
                query = query.filter(ETFFlowRecord.category == category)
            if start_date:
                query = query.filter(ETFFlowRecord.date >= start_date)
            if end_date:
                query = query.filter(ETFFlowRecord.date <= end_date)
            
            records = query.order_by(ETFFlowRecord.date.desc()).limit(limit).all()
            
            if not records:
                return pd.DataFrame()
            
            data = [{
                "date": r.date,
                "etf_code": r.etf_code,
                "etf_name": r.etf_name,
                "net_inflow": r.net_inflow,
                "category": r.category,
            } for r in records]
            
            df = pd.DataFrame(data)
            df["date"] = pd.to_datetime(df["date"])
            return df.sort_values("date").reset_index(drop=True)
    
    # ==================== 指数行情 ====================
    
    def save_index_data(self, df: pd.DataFrame) -> int:
        """保存指数行情数据"""
        if df.empty or "close" not in df.columns:
            return 0
        
        count = 0
        with self.session() as s:
            for _, row in df.iterrows():
                record = IndexDataRecord(
                    date=pd.to_datetime(row["date"]),
                    index_code=str(row.get("index_code", "000001")),
                    close=float(row["close"]),
                    volume=float(row.get("volume", 0)),
                )
                s.merge(record)
                count += 1
        
        logger.info(f"Saved {count} index data records")
        return count
    
    def get_index_data(
        self,
        index_code: str = "000001",
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 500,
    ) -> pd.DataFrame:
        """查询指数行情数据"""
        with self.session() as s:
            query = s.query(IndexDataRecord).filter(IndexDataRecord.index_code == index_code)
            
            if start_date:
                query = query.filter(IndexDataRecord.date >= start_date)
            if end_date:
                query = query.filter(IndexDataRecord.date <= end_date)
            
            records = query.order_by(IndexDataRecord.date.desc()).limit(limit).all()
            
            if not records:
                return pd.DataFrame()
            
            data = [{
                "date": r.date,
                "close": r.close,
                "volume": r.volume,
                "index_code": r.index_code,
            } for r in records]
            
            df = pd.DataFrame(data)
            df["date"] = pd.to_datetime(df["date"])
            return df.sort_values("date").reset_index(drop=True)
    
    # ==================== 北向资金 ====================
    
    def save_northbound_flow(self, df: pd.DataFrame) -> int:
        """保存北向资金数据"""
        if df.empty or "net_inflow" not in df.columns:
            return 0
        
        count = 0
        with self.session() as s:
            for _, row in df.iterrows():
                record = NorthboundFlowRecord(
                    date=pd.to_datetime(row["date"]),
                    net_inflow=float(row["net_inflow"]),
                )
                s.merge(record)
                count += 1
        
        logger.info(f"Saved {count} northbound flow records")
        return count
    
    def get_northbound_flow(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 500,
    ) -> pd.DataFrame:
        """查询北向资金数据"""
        with self.session() as s:
            query = s.query(NorthboundFlowRecord)
            
            if start_date:
                query = query.filter(NorthboundFlowRecord.date >= start_date)
            if end_date:
                query = query.filter(NorthboundFlowRecord.date <= end_date)
            
            records = query.order_by(NorthboundFlowRecord.date.desc()).limit(limit).all()
            
            if not records:
                return pd.DataFrame()
            
            data = [{"date": r.date, "net_inflow": r.net_inflow} for r in records]
            df = pd.DataFrame(data)
            df["date"] = pd.to_datetime(df["date"])
            return df.sort_values("date").reset_index(drop=True)
    
    # ==================== 两融余额 ====================
    
    def save_margin_balance(self, df: pd.DataFrame) -> int:
        """保存两融余额数据"""
        if df.empty:
            return 0
        
        count = 0
        with self.session() as s:
            for _, row in df.iterrows():
                record = MarginBalanceRecord(
                    date=pd.to_datetime(row["date"]),
                    market=str(row.get("market", "SH")),
                    balance=float(row["balance"]),
                )
                s.merge(record)
                count += 1
        
        logger.info(f"Saved {count} margin balance records")
        return count
    
    def get_margin_balance(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 500,
    ) -> pd.DataFrame:
        """查询两融余额数据"""
        with self.session() as s:
            query = s.query(MarginBalanceRecord)
            
            if start_date:
                query = query.filter(MarginBalanceRecord.date >= start_date)
            if end_date:
                query = query.filter(MarginBalanceRecord.date <= end_date)
            
            records = query.order_by(MarginBalanceRecord.date.desc()).limit(limit).all()
            
            if not records:
                return pd.DataFrame()
            
            data = [{"date": r.date, "market": r.market, "balance": r.balance} for r in records]
            df = pd.DataFrame(data)
            df["date"] = pd.to_datetime(df["date"])
            return df.sort_values("date").reset_index(drop=True)
    
    # ==================== 分析结果 ====================
    
    def save_analysis_result(
        self,
        score: float,
        probability: float,
        action: str,
        action_level: str,
        dimension_scores: dict,
        reasons: list,
        data_source: str,
    ) -> int:
        """保存分析结果"""
        import json
        
        with self.session() as s:
            record = AnalysisResultRecord(
                total_score=score,
                adjustment_probability=probability,
                action=action,
                action_level=action_level,
                dimension_scores=json.dumps(dimension_scores, ensure_ascii=False),
                reasons=json.dumps(reasons, ensure_ascii=False),
                data_source=data_source,
            )
            s.add(record)
        
        logger.info(f"Saved analysis result: score={score}, level={action_level}")
        return 1
    
    def get_analysis_history(self, limit: int = 100) -> pd.DataFrame:
        """获取分析历史"""
        import json
        
        with self.session() as s:
            records = (
                s.query(AnalysisResultRecord)
                .order_by(AnalysisResultRecord.timestamp.desc())
                .limit(limit)
                .all()
            )
            
            if not records:
                return pd.DataFrame()
            
            data = []
            for r in records:
                row = {
                    "timestamp": r.timestamp,
                    "total_score": r.total_score,
                    "adjustment_probability": r.adjustment_probability,
                    "action": r.action,
                    "action_level": r.action_level,
                    "data_source": r.data_source,
                }
                try:
                    row["dimension_scores"] = json.loads(r.dimension_scores)
                except:
                    row["dimension_scores"] = {}
                data.append(row)
            
            return pd.DataFrame(data)
    
    # ==================== 工具方法 ====================
    
    def get_latest_date(self, table_name: str) -> datetime | None:
        """获取某张表的最新日期"""
        table_map = {
            "etf_flow": ETFFlowRecord,
            "index_data": IndexDataRecord,
            "northbound_flow": NorthboundFlowRecord,
            "margin_balance": MarginBalanceRecord,
        }
        
        model = table_map.get(table_name)
        if not model:
            return None
        
        with self.session() as s:
            result = s.query(model).order_by(model.date.desc()).first()
            return result.date if result else None
    
    def get_data_summary(self) -> dict:
        """获取数据汇总统计"""
        summary = {}
        
        with self.session() as s:
            for name, model in [
                ("etf_flow", ETFFlowRecord),
                ("index_data", IndexDataRecord),
                ("northbound_flow", NorthboundFlowRecord),
                ("margin_balance", MarginBalanceRecord),
                ("analysis_result", AnalysisResultRecord),
            ]:
                count = s.query(model).count()
                latest = s.query(model).order_by(
                    getattr(model, "date", getattr(model, "timestamp", None)).desc()
                ).first()
                
                summary[name] = {
                    "count": count,
                    "latest": getattr(latest, "date", getattr(latest, "timestamp", None)) if latest else None,
                }
        
        return summary
    
    def close(self) -> None:
        """关闭数据库连接"""
        if self._engine:
            self._engine.dispose()
            logger.info("Database connection closed")


# 便捷函数
def get_db() -> DatabaseManager:
    """获取数据库管理器实例"""
    return DatabaseManager()
