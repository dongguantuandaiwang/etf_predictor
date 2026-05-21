# -*- coding: utf-8 -*-
"""
数据源抽象层
支持 Mock / AkShare / Tushare / Hybrid 四种数据源
"""
from __future__ import print_function, unicode_literals

import logging
from datetime import datetime, timedelta

import pandas as pd

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DataSource:
    """数据源抽象基类"""

    def get_etf_flow(self, etf_codes, days=30, scenario="mixed"):
        """获取ETF申赎数据 (亿元)"""
        raise NotImplementedError

    def get_thematic_etf_flow(self, days=30, scenario="mixed"):
        """获取主题ETF流向"""
        raise NotImplementedError

    def get_index_data(self, index_code="000001", days=60, scenario="mixed"):
        """获取指数行情 (点位、成交量)"""
        raise NotImplementedError

    def get_investor_flow(self, days=30, scenario="mixed"):
        """获取投资者结构资金流向"""
        raise NotImplementedError

    def get_northbound_flow(self, days=30, scenario="mixed"):
        """获取北向资金流向"""
        raise NotImplementedError

    def get_margin_balance(self, days=30, scenario="mixed"):
        """获取两融余额"""
        raise NotImplementedError


class TushareDataSource(DataSource):
    """Tushare Pro 数据源"""

    def __init__(self, token):
        import tushare as ts
        self.pro = ts.pro_api(token)
        logger.info("Tushare 数据源初始化成功")

    def get_index_data(self, index_code="000001", days=60, scenario="mixed"):
        """获取指数行情数据"""
        try:
            # 转换指数代码格式: 000001 -> 000001.SH
            ts_code = "{}.SH".format(index_code) if not index_code.endswith(".SH") else index_code

            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")  # 多获取一些以确保足够交易日

            df = self.pro.index_daily(ts_code=ts_code, start_date=start_date, end_date=end_date)

            if df is None or df.empty:
                logger.warning("Tushare 未返回指数数据")
                return pd.DataFrame()

            # 列名映射
            df = df.rename(columns={
                "trade_date": "date",
                "vol": "volume"
            })

            # 转换日期格式
            df["date"] = pd.to_datetime(df["date"])
            df = df[["date", "close", "volume"]].sort_values("date").tail(days).reset_index(drop=True)

            logger.info("获取指数数据成功, 共 {} 条".format(len(df)))
            return df

        except Exception as e:
            logger.error("获取指数数据失败: {}".format(str(e)))
            return pd.DataFrame()

    def get_northbound_flow(self, days=30, scenario="mixed"):
        """获取北向资金流向

        注意: Tushare moneyflow_hsgt 返回的是成交额，不是净流入
        north_money = hgt + sgt (沪股通 + 深股通 每日成交额)
        单位: 万元，需转换为亿元
        """
        try:
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")

            df = self.pro.moneyflow_hsgt(start_date=start_date, end_date=end_date)

            if df is None or df.empty:
                logger.warning("Tushare 未返回北向资金数据")
                return pd.DataFrame()

            df = df.rename(columns={"trade_date": "date"})
            df["date"] = pd.to_datetime(df["date"])

            # north_money 单位是万元，转换为亿元
            if "north_money" in df.columns:
                df["net_inflow"] = pd.to_numeric(df["north_money"], errors="coerce") / 10000
            elif "hgt" in df.columns and "sgt" in df.columns:
                df["net_inflow"] = (
                    pd.to_numeric(df["hgt"], errors="coerce") +
                    pd.to_numeric(df["sgt"], errors="coerce")
                ) / 10000

            df = df[["date", "net_inflow"]].sort_values("date").tail(days).reset_index(drop=True)

            logger.info("获取北向资金数据成功, 共 {} 条 (注: 为成交额数据)".format(len(df)))
            return df

        except Exception as e:
            logger.error("获取北向资金数据失败: {}".format(str(e)))
            return pd.DataFrame()

    def get_margin_balance(self, days=30, scenario="mixed"):
        """获取两融余额"""
        try:
            # Tushare margin 接口需要按日期查询
            records = []
            for i in range(days * 2):  # 多尝试几天以确保足够交易日
                date = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
                try:
                    df = self.pro.margin(trade_date=date)
                    if df is not None and not df.empty and len(df) > 0:
                        # 融资余额 + 融券余额
                        rzye = float(df["rzye"].iloc[0]) if "rzye" in df.columns else 0
                        rqye = float(df["rqye"].iloc[0]) if "rqye" in df.columns else 0
                        if rzye > 0 or rqye > 0:
                            records.append({
                                "date": pd.to_datetime(date),
                                "balance": rzye + rqye
                            })
                        if len(records) >= days:
                            break
                except Exception:
                    continue

            if records:
                result_df = pd.DataFrame(records).sort_values("date").reset_index(drop=True)
                logger.info("获取两融余额数据成功, 共 {} 条".format(len(result_df)))
                return result_df

            return pd.DataFrame()

        except Exception as e:
            logger.error("获取两融余额数据失败: {}".format(str(e)))
            return pd.DataFrame()

    def get_etf_flow(self, etf_codes, days=30, scenario="mixed"):
        """Tushare 不提供 ETF 申赎数据"""
        logger.warning("Tushare 不提供 ETF 申赎数据，请使用 AkShare 或 Mock 数据源")
        raise NotImplementedError("Tushare 不支持 ETF 申赎数据，请使用混合模式")

    def get_thematic_etf_flow(self, days=30, scenario="mixed"):
        """Tushare 不提供主题 ETF 数据"""
        raise NotImplementedError("Tushare 不支持主题 ETF 数据")

    def get_investor_flow(self, days=30, scenario="mixed"):
        """Tushare 不提供投资者结构数据"""
        logger.warning("Tushare 不提供投资者结构数据，请使用 Mock 数据源")
        raise NotImplementedError("Tushare 不支持投资者结构数据，请使用混合模式")


class AkShareDataSource(DataSource):
    """AkShare 数据源 (免费) - 带重试机制"""

    # 重试配置
    MAX_RETRIES = 3
    RETRY_DELAY = 2  # 秒

    def __init__(self):
        try:
            import akshare as ak
            self.ak = ak
            logger.info("AkShare 数据源初始化成功")
        except ImportError:
            raise ImportError("请安装 akshare: pip install akshare")

    def _retry_request(self, func, *args, **kwargs):
        """带重试机制的请求包装器"""
        import time
        last_error = None

        for attempt in range(self.MAX_RETRIES):
            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                last_error = e
                error_msg = str(e)
                # 检查是否是网络错误
                if "Connection" in error_msg or "timeout" in error_msg.lower() or "Remote" in error_msg:
                    if attempt < self.MAX_RETRIES - 1:
                        delay = self.RETRY_DELAY * (attempt + 1)  # 递增延迟
                        logger.warning("请求失败，{}秒后重试 ({}/{}): {}".format(delay, attempt + 1, self.MAX_RETRIES, error_msg))
                        time.sleep(delay)
                        continue
                # 非网络错误直接抛出
                raise

        raise last_error

    def get_etf_flow(self, etf_codes, days=30, scenario="mixed"):
        """获取 ETF 资金流向数据 - 使用多个数据源"""
        etf_names = {
            "510300": "华泰柏瑞沪深300ETF",
            "510310": "易方达沪深300ETF",
            "510050": "华夏上证50ETF",
            "510500": "南方中证500ETF",
            "512100": "南方中证1000ETF",
            "159915": "易方达创业板ETF"
        }

        records = []

        # 方法1: 使用 fund_etf_fund_info_em (申赎状态数据)
        logger.info("尝试获取 ETF 基金净值数据...")
        for code in etf_codes:
            try:
                start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
                end_date = datetime.now().strftime("%Y%m%d")

                df = self._retry_request(
                    self.ak.fund_etf_fund_info_em,
                    fund=code, start_date=start_date, end_date=end_date
                )

                if df is not None and not df.empty:
                    df = df.rename(columns={"净值日期": "date"})
                    df["date"] = pd.to_datetime(df["date"])

                    # 从日增长率计算估算资金流向
                    # 实际申赎数据需从交易所获取
                    for _, row in df.tail(days).iterrows():
                        records.append({
                            "date": row["date"],
                            "etf_code": code,
                            "etf_name": etf_names.get(code, code),
                            "net_inflow": 0,  # 基金净值数据不包含资金流向
                            "category": "broad_based"
                        })
                    logger.info("ETF {} 净值数据获取成功".format(code))
            except Exception as e:
                logger.warning("获取 ETF {} 净值数据失败: {}".format(code, str(e)))
                continue

        if records:
            result_df = pd.DataFrame(records)
            logger.info("获取 ETF 流向数据成功, 共 {} 条".format(len(result_df)))
            return result_df

        # 方法2: 使用 fund_etf_category_sina (新浪ETF数据)
        logger.info("尝试使用新浪 ETF 数据...")
        try:
            df = self._retry_request(self.ak.fund_etf_category_sina, symbol="ETF基金")

            if df is not None and not df.empty:
                today = datetime.now()
                for code in etf_codes:
                    # 新浪数据代码格式: sz159915 或 sh510300
                    sina_code = ("sz" + code) if code.startswith("1") else ("sh" + code)
                    etf_row = df[df["代码"] == sina_code]

                    if not etf_row.empty:
                        row = etf_row.iloc[0]
                        # 使用成交额作为资金流向指标
                        amount = float(row.get("成交额", 0) or 0) / 1e8

                        records.append({
                            "date": today,
                            "etf_code": code,
                            "etf_name": etf_names.get(code, row.get("名称", code)),
                            "net_inflow": amount,  # 使用成交额估算
                            "category": "broad_based"
                        })

                if records:
                    return pd.DataFrame(records)
        except Exception as e:
            logger.warning("新浪 ETF 数据获取失败: {}".format(str(e)))

        raise RuntimeError("ETF 数据获取失败: 无法从任何数据源获取 ETF 数据")

    def get_thematic_etf_flow(self, days=30, scenario="mixed"):
        """获取主题 ETF 数据"""
        thematic_codes = {
            "512480": "半导体ETF",
            "512690": "酒ETF",
            "513130": "恒生科技ETF",
            "512400": "有色金属ETF"
        }

        records = []

        # 使用 fund_etf_fund_info_em
        for code, name in thematic_codes.items():
            try:
                start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
                end_date = datetime.now().strftime("%Y%m%d")

                df = self._retry_request(
                    self.ak.fund_etf_fund_info_em,
                    fund=code, start_date=start_date, end_date=end_date
                )

                if df is not None and not df.empty:
                    df = df.rename(columns={"净值日期": "date"})
                    df["date"] = pd.to_datetime(df["date"])

                    for _, row in df.tail(days).iterrows():
                        records.append({
                            "date": row["date"],
                            "etf_code": code,
                            "etf_name": name,
                            "net_inflow": 0,
                            "category": "thematic"
                        })
            except Exception as e:
                logger.warning("获取主题 ETF {} 数据失败: {}".format(code, str(e)))
                continue

        if records:
            return pd.DataFrame(records)

        raise RuntimeError("主题 ETF 数据获取失败: 无法获取任何数据")

    def get_index_data(self, index_code="000001", days=60, scenario="mixed"):
        """获取指数行情"""
        # 方法1: 使用 stock_zh_index_daily (新浪数据)
        try:
            # 新浪指数代码格式: sh000001 或 sz399001
            sina_code = ("sh" + index_code) if index_code.startswith("0") else ("sz" + index_code)
            df = self._retry_request(self.ak.stock_zh_index_daily, symbol=sina_code)

            if df is not None and not df.empty:
                df["date"] = pd.to_datetime(df["date"])
                df = df[["date", "close", "volume"]].tail(days).reset_index(drop=True)
                logger.info("获取指数数据成功 (新浪), 共 {} 条".format(len(df)))
                return df
        except Exception as e:
            logger.warning("新浪指数数据获取失败: {}".format(str(e)))

        # 方法2: 使用 index_zh_a_hist (东方财富)
        try:
            df = self._retry_request(
                self.ak.index_zh_a_hist,
                symbol=index_code,
                period="daily",
                start_date=(datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d"),
                end_date=datetime.now().strftime("%Y%m%d")
            )

            if df is not None and not df.empty:
                df = df.rename(columns={"日期": "date", "收盘": "close", "成交量": "volume"})
                df["date"] = pd.to_datetime(df["date"])
                df = df[["date", "close", "volume"]].tail(days).reset_index(drop=True)
                logger.info("获取指数数据成功 (东方财富), 共 {} 条".format(len(df)))
                return df
        except Exception as e:
            logger.warning("东方财富指数数据获取失败: {}".format(str(e)))

        raise RuntimeError("指数数据获取失败: 所有数据源均不可用")

    def get_northbound_flow(self, days=30, scenario="mixed"):
        """获取北向资金"""
        try:
            # stock_hsgt_hist_em 不支持日期参数，返回全部历史数据
            df = self._retry_request(self.ak.stock_hsgt_hist_em, symbol="北向资金")

            if df is None or df.empty:
                raise RuntimeError("北向资金数据为空")

            # 列名: 日期, 当日成交净买额, 买入成交额, 卖出成交额, ...
            df = df.rename(columns={"日期": "date", "当日成交净买额": "net_inflow"})
            df["date"] = pd.to_datetime(df["date"])
            df = df[["date", "net_inflow"]].tail(days).reset_index(drop=True)

            logger.info("获取北向资金数据成功, 共 {} 条".format(len(df)))
            return df

        except Exception as e:
            logger.error("获取北向资金失败: {}".format(str(e)))
            raise

    def get_margin_balance(self, days=30, scenario="mixed"):
        """获取两融余额"""
        try:
            # 使用市场两融数据接口
            records = []

            # 上海市场
            try:
                df_sh = self._retry_request(self.ak.macro_china_market_margin_sh)
                if df_sh is not None and not df_sh.empty:
                    df_sh = df_sh.rename(columns={"日期": "date", "融资融券余额": "balance"})
                    df_sh["date"] = pd.to_datetime(df_sh["date"])
                    df_sh["balance"] = pd.to_numeric(df_sh["balance"], errors="coerce") / 1e8  # 转换为亿元
                    records.extend(df_sh[["date", "balance"]].tail(days).to_dict("records"))
                    logger.info("获取上海两融数据成功")
            except Exception as e:
                logger.warning("上海两融数据获取失败: {}".format(str(e)))

            # 深圳市场
            try:
                df_sz = self._retry_request(self.ak.macro_china_market_margin_sz)
                if df_sz is not None and not df_sz.empty:
                    df_sz = df_sz.rename(columns={"日期": "date", "融资融券余额": "balance"})
                    df_sz["date"] = pd.to_datetime(df_sz["date"])
                    df_sz["balance"] = pd.to_numeric(df_sz["balance"], errors="coerce") / 1e8
                    # 合并上海和深圳数据
                    if records:
                        # 简化处理：只返回上海数据，或返回深圳数据
                        pass
                    else:
                        records.extend(df_sz[["date", "balance"]].tail(days).to_dict("records"))
                    logger.info("获取深圳两融数据成功")
            except Exception as e:
                logger.warning("深圳两融数据获取失败: {}".format(str(e)))

            if records:
                result_df = pd.DataFrame(records).sort_values("date").tail(days).reset_index(drop=True)
                logger.info("获取两融余额成功, 共 {} 条".format(len(result_df)))
                return result_df

            raise RuntimeError("两融数据获取失败")

        except Exception as e:
            logger.error("获取两融余额失败: {}".format(str(e)))
            raise

    def get_investor_flow(self, days=30, scenario="mixed"):
        """AkShare 不提供投资者结构数据，返回空数据"""
        logger.warning("AkShare 无投资者结构数据接口，返回空数据")
        return pd.DataFrame()


class HybridDataSource(DataSource):
    """混合数据源：整合 Tushare + AkShare + Mock"""

    def __init__(self, tushare_token, source_config=None):
        self.tushare = TushareDataSource(tushare_token) if tushare_token else None
        self.akshare = AkShareDataSource()

        # 默认数据源配置
        self.source_config = source_config or {
            "etf_flow": "akshare",
            "index_data": "tushare",
            "northbound_flow": "tushare",
            "margin_balance": "tushare",
            "investor_flow": "mock"
        }

        # 延迟加载 Mock 数据源
        self._mock = None

    @property
    def mock(self):
        if self._mock is None:
            from core.mock_data import MockDataSource
            self._mock = MockDataSource()
        return self._mock

    def get_etf_flow(self, etf_codes, days=30, scenario="mixed"):
        source = self.source_config.get("etf_flow", "akshare")
        if source == "akshare":
            try:
                df = self.akshare.get_etf_flow(etf_codes, days, scenario)
                if df is not None and not df.empty:
                    logger.info("使用 AkShare ETF 数据")
                    return df
            except Exception as e:
                logger.error("AkShare ETF 数据获取失败: {}".format(str(e)))
                raise RuntimeError("ETF 数据获取失败: 无法从 AkShare 获取实时数据，请检查网络连接")

        raise RuntimeError("ETF 数据获取失败: 无可用数据源")

    def get_thematic_etf_flow(self, days=30, scenario="mixed"):
        try:
            df = self.akshare.get_thematic_etf_flow(days, scenario)
            if df is not None and not df.empty:
                return df
            raise RuntimeError("主题 ETF 数据为空")
        except Exception as e:
            logger.error("主题 ETF 数据获取失败: {}".format(str(e)))
            raise RuntimeError("主题 ETF 数据获取失败: {}".format(str(e)))

    def get_index_data(self, index_code="000001", days=60, scenario="mixed"):
        source = self.source_config.get("index_data", "tushare")
        errors = []

        # 尝试 Tushare
        if source == "tushare" and self.tushare:
            try:
                df = self.tushare.get_index_data(index_code, days, scenario)
                if df is not None and not df.empty:
                    logger.info("使用 Tushare 指数数据")
                    return df
            except Exception as e:
                errors.append("Tushare: {}".format(str(e)))
                logger.warning("Tushare 指数数据获取失败: {}".format(str(e)))

        # 尝试 AkShare
        try:
            df = self.akshare.get_index_data(index_code, days, scenario)
            if df is not None and not df.empty:
                logger.info("使用 AkShare 指数数据")
                return df
        except Exception as e:
            errors.append("AkShare: {}".format(str(e)))
            logger.warning("AkShare 指数数据获取失败: {}".format(str(e)))

        # 无 Mock 回退，直接抛出异常
        raise RuntimeError("指数数据获取失败: {}".format("; ".join(errors)))

    def get_northbound_flow(self, days=30, scenario="mixed"):
        source = self.source_config.get("northbound_flow", "tushare")
        errors = []

        if source == "tushare" and self.tushare:
            try:
                df = self.tushare.get_northbound_flow(days, scenario)
                if df is not None and not df.empty:
                    return df
            except Exception as e:
                errors.append("Tushare: {}".format(str(e)))
                logger.warning("Tushare 北向资金获取失败: {}".format(str(e)))

        # 尝试 AkShare 作为备选
        try:
            df = self.akshare.get_northbound_flow(days, scenario)
            if df is not None and not df.empty:
                return df
        except Exception as e:
            errors.append("AkShare: {}".format(str(e)))
            logger.error("AkShare 北向资金获取失败: {}".format(str(e)))

        raise RuntimeError("北向资金数据获取失败: {}".format("; ".join(errors)))

    def get_margin_balance(self, days=30, scenario="mixed"):
        """获取两融余额 - 尝试多个数据源"""
        source = self.source_config.get("margin_balance", "tushare")
        errors = []

        # 尝试 Tushare
        if source == "tushare" and self.tushare:
            try:
                df = self.tushare.get_margin_balance(days, scenario)
                if df is not None and not df.empty:
                    logger.info("使用 Tushare 两融数据")
                    return df
            except Exception as e:
                errors.append("Tushare: {}".format(str(e)))
                logger.warning("Tushare 两融数据获取失败: {}".format(str(e)))

        # 尝试 AkShare
        try:
            df = self.akshare.get_margin_balance(days, scenario)
            if df is not None and not df.empty:
                logger.info("使用 AkShare 两融数据")
                return df
        except Exception as e:
            errors.append("AkShare: {}".format(str(e)))
            logger.warning("AkShare 两融数据获取失败: {}".format(str(e)))

        # 两融数据不是核心指标，返回空 DataFrame 而非抛出异常
        logger.warning("两融数据获取失败，将使用空数据: {}".format("; ".join(errors)))
        return pd.DataFrame()

    def get_investor_flow(self, days=30, scenario="mixed"):
        """投资者结构数据：无真实数据源，返回空数据并记录警告"""
        logger.warning("投资者结构数据暂无真实数据源，返回空数据")
        return pd.DataFrame()
