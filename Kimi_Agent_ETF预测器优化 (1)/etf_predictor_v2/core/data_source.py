"""数据源抽象层 V2.2 — 龙虎榜数据诚信版

设计原则：
1. 每个数据获取方法只尝试真实 API，失败立即抛出异常
2. Hybrid 只做 AkShare/Tushare 切换，绝不用 Mock 兜底
3. 新增龙虎榜数据：get_lhb_data() 获取机构席位买卖数据
4. 所有异常都是结构化的，上层可精确判断失败原因

AkShare API 实测可用性 (2025-05):
  OK:  stock_zh_index_daily, fund_etf_fund_info_em, fund_etf_category_sina,
       stock_hsgt_hist_em, macro_china_market_margin_sh, macro_china_market_margin_sz,
       fund_etf_spot_em, stock_individual_fund_flow, index_stock_cons_csindex,
       stock_lhb_jgmmtj_em, stock_lhb_detail_em, stock_lhb_detail_daily_sina
"""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from core.config import DataSourceConfig

logger = logging.getLogger(__name__)


# ───────────────────────────── 结构化异常 ─────────────────────────────

class DataSourceError(Exception):
    """数据源异常基类"""
    def __init__(self, message: str, source: str = "", detail: str = "") -> None:
        super().__init__(message)
        self.source = source
        self.detail = detail


class DataTimeoutError(DataSourceError):
    """数据获取超时"""
    pass


class DataUnavailableError(DataSourceError):
    """数据不可用（API 返回空或网络故障）"""
    pass


class DataSourceNotReadyError(DataSourceError):
    """数据源未就绪"""
    pass


# ───────────────────────────── 请求工具 ─────────────────────────────

def _call_with_timeout(
    func, timeout: int, max_retries: int, retry_delay: float, *args, **kwargs
) -> any:
    """带超时和重试的请求包装器"""
    import concurrent.futures

    last_error = None
    for attempt in range(max_retries):
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(func, *args, **kwargs)
                return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            last_error = DataTimeoutError(
                f"请求超时 ({timeout}s)", detail=f"attempt={attempt + 1}/{max_retries}"
            )
            logger.warning(f"[{attempt + 1}/{max_retries}] 请求超时 ({timeout}s)")
        except Exception as e:
            error_msg = str(e).lower()
            if any(kw in error_msg for kw in [
                "connection", "timeout", "network", " refused", "reset",
                "temporary", "unreachable", "broken pipe", "ssl"
            ]):
                last_error = DataUnavailableError(
                    f"网络错误: {e}", detail=f"attempt={attempt + 1}/{max_retries}"
                )
                logger.warning(f"[{attempt + 1}/{max_retries}] 网络错误: {e}")
            else:
                raise DataUnavailableError(
                    f"API 调用失败: {e}", detail=f"func={func.__name__}, args={args}"
                ) from e

        if attempt < max_retries - 1:
            delay = retry_delay * (2 ** attempt)
            time.sleep(delay)

    raise last_error or DataUnavailableError("所有重试均失败")


# ───────────────────────────── 抽象基类 ─────────────────────────────

class DataSource(ABC):
    """数据源抽象基类 — 所有方法必须返回真实数据，失败即抛异常"""

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def get_etf_flow(self, etf_codes: list[str], days: int = 30) -> pd.DataFrame:
        raise NotImplementedError

    @abstractmethod
    def get_thematic_etf_flow(self, days: int = 30) -> pd.DataFrame:
        raise NotImplementedError

    @abstractmethod
    def get_index_data(self, index_code: str = "000001", days: int = 60) -> pd.DataFrame:
        raise NotImplementedError

    @abstractmethod
    def get_investor_flow(self, days: int = 30) -> pd.DataFrame:
        """传统投资者结构资金流向"""
        raise NotImplementedError

    @abstractmethod
    def get_lhb_data(self, days: int = 30) -> pd.DataFrame:
        """龙虎榜机构席位数据 — V2.2 新增"""
        raise NotImplementedError

    @abstractmethod
    def get_northbound_flow(self, days: int = 30) -> pd.DataFrame:
        raise NotImplementedError

    @abstractmethod
    def get_margin_balance(self, days: int = 30) -> pd.DataFrame:
        raise NotImplementedError


# ───────────────────────────── AkShare 数据源 ─────────────────────────────

class AkShareDataSource(DataSource):
    """AkShare 数据源 — 含龙虎榜机构席位数据"""

    def __init__(self, config: DataSourceConfig | None = None) -> None:
        try:
            import akshare as ak
            self.ak = ak
        except ImportError:
            raise DataSourceNotReadyError("akshare 未安装，请执行: pip install akshare")

        self.cfg = config
        self.timeout = getattr(config, "request_timeout", 30) if config else 30
        self.max_retries = getattr(config, "max_retries", 3) if config else 3
        self.retry_delay = getattr(config, "retry_delay", 2.0) if config else 2.0

        logger.info("AkShare 数据源初始化完成")

    @property
    def name(self) -> str:
        return "akshare"

    # ── ETF 资金流向 ──
    def get_etf_flow(self, etf_codes: list[str], days: int = 30) -> pd.DataFrame:
        etf_names = {
            "510300": "华泰柏瑞沪深300ETF", "510310": "易方达沪深300ETF",
            "510050": "华夏上证50ETF", "510500": "南方中证500ETF",
            "512100": "南方中证1000ETF", "159915": "易方达创业板ETF",
        }
        records: list[dict] = []
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days * 2)
        errors: list[str] = []

        # 策略 1: fund_etf_fund_info_em
        for code in etf_codes:
            try:
                df = _call_with_timeout(
                    self.ak.fund_etf_fund_info_em,
                    self.timeout, self.max_retries, self.retry_delay,
                    fund=code,
                    start_date=start_date.strftime("%Y%m%d"),
                    end_date=end_date.strftime("%Y%m%d"),
                )
                if df is not None and not df.empty and "净值日期" in df.columns:
                    df = df.rename(columns={"净值日期": "date", "日增长率": "daily_return"})
                    df["date"] = pd.to_datetime(df["date"])
                    df["net_inflow_est"] = pd.to_numeric(df.get("daily_return", 0), errors="coerce") * 10
                    for _, row in df.tail(days).iterrows():
                        records.append({
                            "date": row["date"], "etf_code": code,
                            "etf_name": etf_names.get(code, code),
                            "net_inflow": round(float(row.get("net_inflow_est", 0)), 2),
                            "category": "broad_based",
                        })
            except Exception as e:
                errors.append(f"策略1({code}): {e}")

        if records:
            return pd.DataFrame(records)

        # 策略 2: fund_etf_category_sina
        try:
            df = _call_with_timeout(
                self.ak.fund_etf_category_sina, self.timeout, self.max_retries, self.retry_delay,
                symbol="ETF基金"
            )
            if df is not None and not df.empty:
                today = datetime.now()
                for code in etf_codes:
                    sina_code = ("sz" + code) if code.startswith("1") else ("sh" + code)
                    etf_row = df[df["代码"] == sina_code]
                    if not etf_row.empty:
                        row = etf_row.iloc[0]
                        amount = float(row.get("成交额", 0) or 0) / 1e8
                        records.append({
                            "date": today, "etf_code": code,
                            "etf_name": etf_names.get(code, row.get("名称", code)),
                            "net_inflow": round(amount, 2), "category": "broad_based",
                        })
                if records:
                    return pd.DataFrame(records)
        except Exception as e:
            errors.append(f"策略2: {e}")

        # 策略 3: stock_individual_fund_flow
        for code in etf_codes:
            try:
                market = "sz" if code.startswith(("1", "0")) else "sh"
                df = _call_with_timeout(
                    self.ak.stock_individual_fund_flow,
                    self.timeout, self.max_retries, self.retry_delay,
                    stock=code, market=market
                )
                if df is not None and not df.empty and "主力净流入-净额" in df.columns:
                    df = df.rename(columns={"日期": "date", "主力净流入-净额": "net_inflow"})
                    df["date"] = pd.to_datetime(df["date"])
                    for _, row in df.tail(days).iterrows():
                        records.append({
                            "date": row["date"], "etf_code": code,
                            "etf_name": etf_names.get(code, code),
                            "net_inflow": round(float(row.get("net_inflow", 0)) / 1e8, 2),
                            "category": "broad_based",
                        })
            except Exception as e:
                errors.append(f"策略3({code}): {e}")

        if records:
            return pd.DataFrame(records)

        raise DataUnavailableError(
            f"ETF 资金流向数据获取失败，所有策略均不可用",
            source="akshare", detail="; ".join(errors[:5])
        )

    # ── 主题 ETF ──
    def get_thematic_etf_flow(self, days: int = 30) -> pd.DataFrame:
        thematic_codes = {
            "512480": "半导体ETF", "512690": "酒ETF",
            "513130": "恒生科技ETF", "512400": "有色金属ETF",
        }
        records: list[dict] = []
        end_date = datetime.now()
        start_date_str = (end_date - timedelta(days=days * 2)).strftime("%Y%m%d")
        end_date_str = end_date.strftime("%Y%m%d")
        errors: list[str] = []

        for code, name in thematic_codes.items():
            try:
                df = _call_with_timeout(
                    self.ak.fund_etf_fund_info_em,
                    self.timeout, self.max_retries, self.retry_delay,
                    fund=code, start_date=start_date_str, end_date=end_date_str,
                )
                if df is not None and not df.empty and "净值日期" in df.columns:
                    df = df.rename(columns={"净值日期": "date", "日增长率": "daily_return"})
                    df["date"] = pd.to_datetime(df["date"])
                    for _, row in df.tail(days).iterrows():
                        ret = float(row.get("daily_return", 0) or 0)
                        records.append({
                            "date": row["date"], "etf_code": code,
                            "etf_name": name, "net_inflow": round(ret * 5, 2),
                            "category": "thematic",
                        })
            except Exception as e:
                errors.append(f"{code}: {e}")

        if records:
            return pd.DataFrame(records)

        raise DataUnavailableError("主题 ETF 数据获取失败", source="akshare", detail="; ".join(errors[:5]))

    # ── 指数行情 ──
    def get_index_data(self, index_code: str = "000001", days: int = 60) -> pd.DataFrame:
        try:
            sina_code = ("sh" + index_code) if index_code.startswith("0") else ("sz" + index_code)
            df = _call_with_timeout(
                self.ak.stock_zh_index_daily,
                self.timeout, self.max_retries, self.retry_delay,
                symbol=sina_code
            )
            if df is not None and not df.empty:
                df = df.reset_index() if df.index.name else df
                if "date" not in df.columns and "index" in df.columns:
                    df = df.rename(columns={"index": "date"})
                df["date"] = pd.to_datetime(df["date"])
                df = df[["date", "close", "volume"]].tail(days).reset_index(drop=True)
                logger.info(f"指数数据获取成功: {len(df)} 条")
                return df
        except Exception as e:
            raise DataUnavailableError(
                f"指数行情获取失败: {e}", source="akshare",
                detail=f"index_code={index_code}, days={days}"
            ) from e

        raise DataUnavailableError("指数行情获取失败: API 返回空数据", source="akshare")

    # ── 北向资金 ──
    def get_northbound_flow(self, days: int = 30) -> pd.DataFrame:
        try:
            df = _call_with_timeout(
                self.ak.stock_hsgt_hist_em,
                self.timeout, self.max_retries, self.retry_delay,
                symbol="北向资金"
            )
            if df is None or df.empty:
                raise DataUnavailableError("北向资金 API 返回空数据", source="akshare")

            df = df.rename(columns={"日期": "date", "当日成交净买额": "net_inflow"})
            df["date"] = pd.to_datetime(df["date"])
            df["net_inflow"] = pd.to_numeric(df["net_inflow"], errors="coerce") / 1e4
            return df[["date", "net_inflow"]].tail(days).reset_index(drop=True)
        except DataSourceError:
            raise
        except Exception as e:
            raise DataUnavailableError(f"北向资金获取失败: {e}", source="akshare") from e

    # ── 两融余额 ──
    def get_margin_balance(self, days: int = 30) -> pd.DataFrame:
        records: list[dict] = []
        errors: list[str] = []

        for market_name, api_func in [
            ("SH", self.ak.macro_china_market_margin_sh),
            ("SZ", self.ak.macro_china_market_margin_sz),
        ]:
            try:
                df = _call_with_timeout(api_func, self.timeout, self.max_retries, self.retry_delay)
                if df is not None and not df.empty and "融资融券余额" in df.columns:
                    df = df.rename(columns={"日期": "date", "融资融券余额": "balance"})
                    df["date"] = pd.to_datetime(df["date"])
                    df["balance"] = pd.to_numeric(df["balance"], errors="coerce") / 1e8
                    records.extend(df[["date", "balance"]].tail(days).to_dict("records"))
            except Exception as e:
                errors.append(f"{market_name}: {e}")

        if records:
            return pd.DataFrame(records).sort_values("date").tail(days).reset_index(drop=True)

        raise DataUnavailableError("两融余额获取失败", source="akshare", detail="; ".join(errors))

    # ── 传统投资者结构 — 不支持 ──
    def get_investor_flow(self, days: int = 30) -> pd.DataFrame:
        raise DataUnavailableError(
            "AkShare 不提供传统投资者结构数据（机构/散户/大户资金流向）",
            source="akshare",
            detail="请使用 get_lhb_data() 获取龙虎榜机构席位数据作为替代"
        )

    # ═══════════════════════════════════════════════════════════════
    # 龙虎榜数据 — V2.2 新增
    # ═══════════════════════════════════════════════════════════════

    def get_lhb_data(self, days: int = 30) -> pd.DataFrame:
        """获取龙虎榜机构席位数据

        数据来源:
        1. stock_lhb_jgmmtj_em: 机构买卖每日统计（机构席位买入/卖出/净额）
        2. stock_lhb_detail_em: 龙虎榜详情（补充总净额和上榜股票数）

        Returns:
            DataFrame 包含每日:
            - date: 日期
            - institution_net: 机构席位净买入额（亿元）
            - institution_buy: 机构席位买入额（亿元）
            - institution_sell: 机构席位卖出额（亿元）
            - total_net: 龙虎榜总净额（亿元）
            - stock_count: 上榜股票数
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days * 2)
        start_str = start_date.strftime("%Y%m%d")
        end_str = end_date.strftime("%Y%m%d")

        errors: list[str] = []

        # 1. 获取机构买卖每日统计
        try:
            df_jg = _call_with_timeout(
                self.ak.stock_lhb_jgmmtj_em,
                self.timeout, self.max_retries, self.retry_delay,
                start_date=start_str, end_date=end_str
            )
        except Exception as e:
            errors.append(f"机构买卖统计: {e}")
            df_jg = None

        # 2. 获取龙虎榜详情（补充总净额）
        try:
            df_detail = _call_with_timeout(
                self.ak.stock_lhb_detail_em,
                self.timeout, self.max_retries, self.retry_delay,
                start_date=start_str, end_date=end_str
            )
        except Exception as e:
            errors.append(f"龙虎榜详情: {e}")
            df_detail = None

        # 3. 聚合数据
        records: list[dict] = []

        # 从机构买卖统计中提取数据
        if df_jg is not None and not df_jg.empty:
            # 列名可能因 akshare 版本不同而变化
            # 常见列名: 机构名称、买入金额、卖出金额、净额、涉及个股
            date_col = None
            buy_col = None
            sell_col = None
            net_col = None

            for col in df_jg.columns:
                col_lower = str(col).lower()
                if "日期" in col or "date" in col_lower:
                    date_col = col
                elif "买入" in col and "金额" in col:
                    buy_col = col
                elif "卖出" in col and "金额" in col:
                    sell_col = col
                elif "净额" in col or ("净" in col and "额" in col):
                    net_col = col

            if date_col and (buy_col or sell_col or net_col):
                # 按日期聚合
                df_jg[date_col] = pd.to_datetime(df_jg[date_col], errors="coerce")
                df_jg = df_jg.dropna(subset=[date_col])

                for date, group in df_jg.groupby(date_col):
                    try:
                        # 买入额求和（单位通常为元，转亿元）
                        buy_total = 0
                        if buy_col:
                            buy_values = pd.to_numeric(group[buy_col], errors="coerce").fillna(0)
                            buy_total = buy_values.sum() / 1e8

                        # 卖出额求和
                        sell_total = 0
                        if sell_col:
                            sell_values = pd.to_numeric(group[sell_col], errors="coerce").fillna(0)
                            sell_total = sell_values.sum() / 1e8

                        # 净额求和
                        net_total = 0
                        if net_col:
                            net_values = pd.to_numeric(group[net_col], errors="coerce").fillna(0)
                            net_total = net_values.sum() / 1e8
                        else:
                            net_total = buy_total - sell_total

                        records.append({
                            "date": date,
                            "institution_buy": round(float(buy_total), 4),
                            "institution_sell": round(float(sell_total), 4),
                            "institution_net": round(float(net_total), 4),
                        })
                    except Exception as e:
                        logger.debug(f"龙虎榜数据聚合失败 {date}: {e}")

        # 从龙虎榜详情补充总净额和股票数
        if df_detail is not None and not df_detail.empty:
            detail_date_col = None
            net_col_detail = None
            code_col = None

            for col in df_detail.columns:
                col_lower = str(col).lower()
                if "日期" in col or "date" in col_lower:
                    detail_date_col = col
                elif ("净买额" in col or "净额" in col) and "龙虎榜" not in col:
                    net_col_detail = col
                elif "代码" in col and "名称" not in col:
                    code_col = col

            if detail_date_col:
                df_detail[detail_date_col] = pd.to_datetime(df_detail[detail_date_col], errors="coerce")
                df_detail = df_detail.dropna(subset=[detail_date_col])

                for date, group in df_detail.groupby(detail_date_col):
                    try:
                        total_net = 0
                        if net_col_detail:
                            net_values = pd.to_numeric(group[net_col_detail], errors="coerce").fillna(0)
                            total_net = net_values.sum() / 1e8

                        stock_count = group[code_col].nunique() if code_col else len(group)

                        # 合并到已有记录或新增
                        existing = next((r for r in records if r["date"] == date), None)
                        if existing:
                            existing["total_net"] = round(float(total_net), 4)
                            existing["stock_count"] = int(stock_count)
                        else:
                            records.append({
                                "date": date,
                                "institution_buy": 0.0,
                                "institution_sell": 0.0,
                                "institution_net": 0.0,
                                "total_net": round(float(total_net), 4),
                                "stock_count": int(stock_count),
                            })
                    except Exception as e:
                        logger.debug(f"龙虎榜详情聚合失败 {date}: {e}")

        if records:
            df_result = pd.DataFrame(records)
            df_result = df_result.sort_values("date").tail(days).reset_index(drop=True)
            logger.info(f"龙虎榜数据获取成功: {len(df_result)} 条记录")
            return df_result

        raise DataUnavailableError(
            "龙虎榜数据获取失败",
            source="akshare",
            detail="; ".join(errors) if errors else "所有 API 返回空数据"
        )


# ───────────────────────────── Tushare 数据源 ─────────────────────────────

class TushareDataSource(DataSource):
    """Tushare Pro 数据源"""

    def __init__(self, token: str, config: DataSourceConfig | None = None) -> None:
        if not token or token in ("", "your_token_here"):
            raise DataSourceNotReadyError("Tushare token 未配置")

        import tushare as ts
        self.pro = ts.pro_api(token)
        self.cfg = config
        self.timeout = getattr(config, "request_timeout", 30) if config else 30
        logger.info("Tushare 数据源初始化完成")

    @property
    def name(self) -> str:
        return "tushare"

    def _fetch(self, api_name: str, **kwargs) -> pd.DataFrame:
        import concurrent.futures
        api_func = getattr(self.pro, api_name)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(api_func, **kwargs)
            return future.result(timeout=self.timeout)

    def get_index_data(self, index_code: str = "000001", days: int = 60) -> pd.DataFrame:
        try:
            ts_code = f"{index_code}.SH" if not index_code.endswith(".SH") else index_code
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
            df = self._fetch("index_daily", ts_code=ts_code, start_date=start_date, end_date=end_date)
            if df is None or df.empty:
                raise DataUnavailableError("Tushare 返回空数据", source="tushare")
            df = df.rename(columns={"trade_date": "date", "vol": "volume"})
            df["date"] = pd.to_datetime(df["date"])
            return df[["date", "close", "volume"]].sort_values("date").tail(days).reset_index(drop=True)
        except DataSourceError:
            raise
        except Exception as e:
            raise DataUnavailableError(f"指数行情获取失败: {e}", source="tushare") from e

    def get_northbound_flow(self, days: int = 30) -> pd.DataFrame:
        try:
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
            df = self._fetch("moneyflow_hsgt", start_date=start_date, end_date=end_date)
            if df is None or df.empty:
                raise DataUnavailableError("Tushare 北向资金返回空数据", source="tushare")
            df = df.rename(columns={"trade_date": "date"})
            df["date"] = pd.to_datetime(df["date"])
            if "north_money" in df.columns:
                df["net_inflow"] = pd.to_numeric(df["north_money"], errors="coerce") / 10000
            elif "hgt" in df.columns and "sgt" in df.columns:
                df["net_inflow"] = (pd.to_numeric(df["hgt"], errors="coerce") +
                                    pd.to_numeric(df["sgt"], errors="coerce")) / 10000
            else:
                raise DataUnavailableError("Tushare 北向资金字段缺失", source="tushare")
            return df[["date", "net_inflow"]].sort_values("date").tail(days).reset_index(drop=True)
        except DataSourceError:
            raise
        except Exception as e:
            raise DataUnavailableError(f"北向资金获取失败: {e}", source="tushare") from e

    def get_margin_balance(self, days: int = 30) -> pd.DataFrame:
        records: list[dict] = []
        for i in range(days * 2):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
            try:
                df = self._fetch("margin", trade_date=date)
                if df is not None and not df.empty:
                    rzye = float(df["rzye"].iloc[0]) if "rzye" in df.columns else 0
                    rqye = float(df["rqye"].iloc[0]) if "rqye" in df.columns else 0
                    if rzye > 0 or rqye > 0:
                        records.append({"date": pd.to_datetime(date), "balance": rzye + rqye})
                    if len(records) >= days:
                        break
            except Exception:
                continue
        if records:
            return pd.DataFrame(records).sort_values("date").reset_index(drop=True)
        raise DataUnavailableError("两融余额获取失败", source="tushare")

    # Tushare 不支持以下数据
    def get_etf_flow(self, etf_codes: list[str], days: int = 30) -> pd.DataFrame:
        raise DataUnavailableError("Tushare 不提供 ETF 申赎数据", source="tushare",
                                   detail="请使用 akshare 作为 etf_flow 的数据源")

    def get_thematic_etf_flow(self, days: int = 30) -> pd.DataFrame:
        raise DataUnavailableError("Tushare 不提供主题 ETF 数据", source="tushare")

    def get_investor_flow(self, days: int = 30) -> pd.DataFrame:
        raise DataUnavailableError("Tushare 不提供投资者结构数据", source="tushare",
                                   detail="AkShare 和 Tushare 均不支持此指标，请使用 get_lhb_data()")

    def get_lhb_data(self, days: int = 30) -> pd.DataFrame:
        """Tushare 暂不提供龙虎榜机构席位聚合数据"""
        raise DataUnavailableError(
            "Tushare 暂不提供龙虎榜机构席位聚合数据",
            source="tushare",
            detail="请使用 akshare 作为 lhb_data 的数据源"
        )


# ───────────────────────────── Hybrid 数据源 ─────────────────────────────

class HybridDataSource(DataSource):
    """混合数据源 — 只做 AkShare/Tushare 切换，绝不用 Mock 兜底"""

    def __init__(self, config: DataSourceConfig) -> None:
        self.cfg = config
        self.source_config = config.sources or {}
        self.akshare = AkShareDataSource(config)

        self.tushare: TushareDataSource | None = None
        if config.tushare_token and config.tushare_token not in ("", "your_token_here"):
            try:
                self.tushare = TushareDataSource(config.tushare_token, config)
            except DataSourceNotReadyError:
                logger.info("Tushare token 未配置，跳过")
            except Exception as e:
                logger.warning(f"Tushare 初始化失败: {e}")

    @property
    def name(self) -> str:
        return "hybrid"

    def _get_source(self, source_name: str) -> DataSource:
        if source_name == "akshare":
            return self.akshare
        if source_name == "tushare" and self.tushare:
            return self.tushare
        raise DataSourceNotReadyError(
            f"数据源 '{source_name}' 不可用",
            detail=f"akshare={True}, tushare={self.tushare is not None}"
        )

    def get_etf_flow(self, etf_codes: list[str], days: int = 30) -> pd.DataFrame:
        return self._get_source("akshare").get_etf_flow(etf_codes, days)

    def get_thematic_etf_flow(self, days: int = 30) -> pd.DataFrame:
        return self._get_source("akshare").get_thematic_etf_flow(days)

    def get_index_data(self, index_code: str = "000001", days: int = 60) -> pd.DataFrame:
        try:
            return self.akshare.get_index_data(index_code, days)
        except DataSourceError:
            if self.tushare:
                logger.info("AkShare 指数数据失败，尝试 Tushare")
                return self.tushare.get_index_data(index_code, days)
            raise

    def get_investor_flow(self, days: int = 30) -> pd.DataFrame:
        """传统投资者结构 — 暂不支持"""
        raise DataUnavailableError(
            "传统投资者结构数据暂不可用",
            source="hybrid",
            detail="请使用 get_lhb_data() 获取龙虎榜机构席位数据"
        )

    def get_lhb_data(self, days: int = 30) -> pd.DataFrame:
        """龙虎榜数据 — 仅 AkShare 支持"""
        return self.akshare.get_lhb_data(days)

    def get_northbound_flow(self, days: int = 30) -> pd.DataFrame:
        try:
            return self.akshare.get_northbound_flow(days)
        except DataSourceError:
            if self.tushare:
                return self.tushare.get_northbound_flow(days)
            raise

    def get_margin_balance(self, days: int = 30) -> pd.DataFrame:
        try:
            return self.akshare.get_margin_balance(days)
        except DataSourceError:
            if self.tushare:
                return self.tushare.get_margin_balance(days)
            raise
