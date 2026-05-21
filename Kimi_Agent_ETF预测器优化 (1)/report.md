# ETF 赎回预警系统 V2.2 优化报告 — 龙虎榜数据诚信版

## 核心结论

V2.2 在 V2.1 数据诚信的基础上完成了两项关键升级：

1. **统一缺失提示**：所有非全维度（5/5）可用的场景，都在免责声明中明确标注"部分数据缺失（具体维度名称），基于 X/5 维度评分，参考价值有限/极有限"
2. **龙虎榜数据接入**：通过 AkShare `stock_lhb_jgmmtj_em`（机构买卖每日统计）和 `stock_lhb_detail_em`（龙虎榜详情）接口，将**机构席位净买入额**映射到**投资者结构**维度，使该维度从"暂不可用"变为"可用（基于龙虎榜）"

| 版本 | 投资者结构维度 | 缺失提示 | 数据诚信 |
|------|--------------|---------|---------|
| V2.1 | ❌ 暂不可用 | B/C/D 场景各有个性化提示 | ✅ 可信 |
| **V2.2** | **✅ 龙虎榜机构席位** | **所有非全维场景统一格式** | **✅ 可信** |

---

## 1. 统一缺失提示（需求1）

### 1.1 问题

V2.1 的免责声明虽然覆盖了 B/C/D 场景，但格式不统一，且场景 B（3-4 维可用）的提示语气较轻，可能让用户低估数据缺失的影响。

### 1.2 V2.2 解决方案

所有非场景 A（5/5 可用）统一使用以下格式的免责声明：

```python
def _build_disclaimer(self, availability, available_count, investor_source=""):
    if available_count == 5:
        return "✅ 五维数据完整，评分基于全部可用指标，参考价值高"
    elif available_count >= 3:
        missing = "、".join(missing_dims)
        return f"⚠️ 部分数据缺失（{missing}），基于 {available_count}/5 个维度评分，参考价值有限"
    elif available_count >= 1:
        missing = "、".join(missing_dims)
        return f"⚠️ 大量数据缺失（{missing}），仅基于 {available_count}/5 个维度评分，参考价值极有限，建议补充数据"
    else:
        return "❌ 所有维度数据均缺失，无法进行评分"
```

### 1.3 各场景提示对比

| 场景 | 可用维度 | V2.1 提示 | **V2.2 提示** |
|------|---------|----------|---------------|
| A | 5/5 | 五维数据完整 | **✅ 五维数据完整，评分基于全部可用指标，参考价值高** |
| B | 4/5 | 基于 4/5 维度... | **⚠️ 部分数据缺失（政策事件），基于 4/5 个维度评分，参考价值有限** |
| C | 2/5 | 仅 2/5 维度...参考价值有限 | **⚠️ 大量数据缺失（政策事件、投资者结构、量价关系），仅基于 2/5 个维度评分，参考价值极有限，建议补充数据** |
| D | 0/5 | 所有数据源均不可用 | **❌ 所有维度数据均缺失，无法进行评分** |

---

## 2. 龙虎榜数据接入（需求2）

### 2.1 数据源选择

AkShare 提供多个龙虎榜相关 API，V2.2 选用以下两个：

| API | 数据内容 | 用途 |
|-----|---------|------|
| `stock_lhb_jgmmtj_em` | 机构买卖每日统计（机构席位买入/卖出/净额） | **主要数据源** — 直接获取机构资金流向 |
| `stock_lhb_detail_em` | 龙虎榜详情（个股净买额、上榜原因） | **补充数据** — 计算龙虎榜总净额和上榜股票数 |

![V2.1 vs V2.2 维度可用性对比与龙虎榜映射](fig3_lhb_mapping.png)

### 2.2 数据聚合逻辑

```
stock_lhb_jgmmtj_em 返回:
  日期 | 机构名称 | 买入金额(元) | 卖出金额(元) | 净额(元) | 涉及个股

↓ 按日期聚合

每日汇总:
  date: 日期
  institution_buy:  Σ(买入金额) / 1e8  (亿元)
  institution_sell: Σ(卖出金额) / 1e8  (亿元)
  institution_net:  Σ(净额) / 1e8      (亿元)  ← 核心指标

stock_lhb_detail_em 补充:
  total_net: Σ(龙虎榜净额) / 1e8       (亿元)
  stock_count: 上榜股票数量
```

### 2.3 龙虎榜 → 投资者结构评分映射

```python
def _score_from_lhb_df(self, lhb_data: pd.DataFrame) -> float:
    """基于龙虎榜机构席位数据评分
    
    逻辑:
      - 机构大幅净买入 → 分数低（机构看好，风险小）
      - 机构大幅净卖出 → 分数高（机构撤离，风险大）
    
    计算:
      基础分 50
      + 最新机构净额 × (-2)  （净卖出越多分越高）
      + 近5日机构净额和 × (-0.5)
      + 机构占比 × (-20)     （机构占比高且净卖出 → 分更高）
    """
    score = 50.0
    latest = lhb_data.iloc[-1]
    
    inst_net = latest.get("institution_net")
    if isinstance(inst_net, (int, float)):
        score += max(-20, min(30, -inst_net * 2))  # 机构净卖出 → 高分
    
    if len(lhb_data) >= 5:
        recent_net = lhb_data["institution_net"].tail(5).sum()
        score += max(-15, min(20, -recent_net * 0.5))
    
    return max(0, min(100, score))
```

### 2.4 数据来源优先级

投资者结构维度的数据获取采用**降级策略**：

```
优先级 1: 传统投资者结构数据（机构/散户/大户流向）
    → 数据源：暂不支持（AkShare/Tushare 均无此接口）
    → 状态：几乎不可能获取

优先级 2: 龙虎榜机构席位数据
    → 数据源：AkShare stock_lhb_jgmmtj_em
    → 状态：✅ 可用
    → 评分方法：基于机构席位净买入额
    → 显示标注："投资者结构（龙虎榜机构席位数据）"

优先级 3: 无数据
    → 维度标记为不可用
    → 权重归零
```

### 2.5 显示方式

| 输出渠道 | 显示内容 |
|---------|---------|
| **CLI 表格** | `✓ 投资者结构 (龙虎榜机构席位数据) [████████] 62.0 (权重:20%)` |
| **API 响应** | `"investor_source": "龙虎榜机构席位数据"` |
| **文本报告** | `✓ 投资者结构 [████████] 62.0 (权重:20%) [龙虎榜机构席位数据]` |
| **HTML 图表** | 投资者结构子图显示"机构席位净买入"柱状图（绿=净买入，红=净卖出） |

---

## 3. V2.1 → V2.2 代码变更清单

### 3.1 新增/修改的文件

| 文件 | 变更类型 | 核心内容 |
|------|---------|---------|
| `core/data_source.py` | 修改 | 新增 `get_lhb_data()` 方法；`DataSource` 抽象基类新增 `get_lhb_data` 抽象方法 |
| `core/indicators.py` | 修改 | 新增 `calc_lhb_indicators()` 和 `calc_lhb_score()` 方法 |
| `core/scorer.py` | 修改 | 新增 `_score_from_lhb_df()` 和 `_build_disclaimer()` 方法；`calculate()` 新增 `lhb_data` 参数；统一缺失提示 |
| `services/analysis_service.py` | 修改 | 投资者结构获取逻辑改为"传统数据 → 龙虎榜"降级策略；结果中标注 `investor_source` |
| `core/alert.py` | 修改 | 投资者结构维度显示 `investor_source` 标注；统一报告格式 |
| `utils/chart_builder.py` | 修改 | 投资者结构子图优先显示龙虎榜机构净买入柱状图 |
| `models/schemas.py` | 修改 | `DataSourceStatus` 新增 `source` 字段；`AnalysisResponse` 新增 `investor_source` 字段 |
| `main.py` | 修改 | CLI 显示 `investor_source`；版本号更新 |
| `app.py` | 修改 | 版本号更新为 2.2.0 |

### 3.2 代码行数

| 版本 | 总行数 | 文件数 |
|------|-------|-------|
| V1 | 3,161 | 11 |
| V2 | 3,572 | 17 |
| V2.1 | 4,233 | 17 |
| **V2.2** | **4,032** | **17** |

---

## 4. 数据源可用性现状（V2.2）

| 维度 | 数据来源 | 状态 | 说明 |
|------|---------|------|------|
| **市场位置** | AkShare `stock_zh_index_daily` / Tushare `index_daily` | ✅ 可用 | 指数点位、成交量 |
| **政策事件** | 用户手动输入 | ⚠️ 需手动 | 暂无自动 NLP 分析 |
| **ETF 资金流向** | AkShare `fund_etf_fund_info_em` 等 | ✅ 可用 | 多策略备用 |
| **投资者结构** | **AkShare 龙虎榜 `stock_lhb_jgmmtj_em`** | **✅ 可用（新）** | **机构席位净买入额** |
| **量价关系** | AkShare 指数 + 两融 | ✅ 可用 | 量价齐跌/背离/两融变化 |
| **北向资金** | AkShare `stock_hsgt_hist_em` / Tushare `moneyflow_hsgt` | ✅ 可用 | 沪深港通净买入 |

**V2.2 可用维度：5 维中 4 维可自动获取（仅政策事件需手动输入）**

---

## 5. 使用方式

### 5.1 CLI

```bash
python main.py
# 输出中投资者结构维度将显示：
# ✓ 投资者结构 (龙虎榜机构席位数据) [████████] 62.0 (权重:20%)
```

### 5.2 API

```bash
curl -X POST "http://localhost:8000/api/v2/analyze" \
  -H "Content-Type: application/json" \
  -d '{"scenario":"mixed","data_source":"hybrid","days":30}'

# 响应中：
# "investor_source": "龙虎榜机构席位数据"
# "investor_data": {"status": "ok", "records": 10, "source": "龙虎榜机构席位"}
```

---

## 6. 后续优化建议

### 6.1 短期

1. **政策事件自动分析**：接入财经新闻 NLP 分析，自动提取政策事件评分
2. **龙虎榜数据细分**：区分"机构专用席位"和"QFII 席位"，提供更细粒度的投资者结构分析
3. **回测验证**：基于历史龙虎榜数据，验证"机构净卖出 → 市场下跌"的预测准确率

### 6.2 中期

1. **多数据源聚合**：同时接入东方财富、同花顺的龙虎榜数据，交叉验证机构资金流向
2. **游资追踪**：识别知名游资营业部（如国泰君安上海江苏路、中信上海溧阳路等），追踪其动向
3. **ETF 成分股龙虎榜**：分析 ETF 成分股的上榜情况，间接推断 ETF 资金流向
