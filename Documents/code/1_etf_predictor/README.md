# 宽基ETF赎回预警系统

基于"四维预警指标体系 + 五步法评分决策"的A股指数下跌预判工具。

## 功能特性

- **ETF资金流向监控**: 宽基ETF单日/连续/周度净流入流出分析
- **投资者结构分析**: 机构/大户/中户/散户资金流向识别
- **市场位置评估**: 乖离率、连续上涨天数、估值偏离度
- **量价背离检测**: 顶背离/底背离/变盘前兆识别
- **北向资金跟踪**: 聪明钱动向双重确认
- **综合评分决策**: 0-100分评分 + 调整概率 + 操作建议
- **Web 可视化**: 交互式 Plotly 图表，实时分析

## 快速开始

### 安装依赖

```bash
pip3 install -r requirements.txt
```

### Web 模式（推荐）

```bash
# 启动服务
python3 -m uvicorn app:app --reload --port 8000

# 访问
# 前端页面: http://localhost:8000
# API 文档: http://localhost:8000/docs
```

### CLI 模式

```bash
python3 main.py --mode mock --scenario crash_top      # 高位避险型
python3 main.py --mode mock --scenario structure_shift # 结构迁移型
python3 main.py --mode mock --scenario panic_bottom   # 恐慌底部抄底
python3 main.py --mode mock --scenario normal         # 正常震荡
```

## 项目结构

```
etf_predictor/
├── app.py                    # FastAPI Web 入口
├── main.py                   # CLI 入口
├── config.yaml               # 配置文件
├── requirements.txt          # 依赖清单
├── routers/                  # API 路由
├── services/                 # 业务逻辑封装
├── models/                   # Pydantic 数据模型
├── core/                     # 核心业务逻辑
│   ├── indicators.py         # 四维指标计算
│   ├── scorer.py             # 五步法评分
│   └── mock_data.py          # 模拟数据生成
├── utils/                    # 工具模块
│   ├── chart_builder.py      # Plotly 交互图表 (Web)
│   └── visualizer.py         # matplotlib 静态图表 (CLI)
└── static/                   # Web 前端
    └── index.html
```

## API 使用

### 执行分析

```bash
curl -X POST http://localhost:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"mode": "mock", "scenario": "crash_top"}'
```

### 响应示例

```json
{
  "score": {
    "total_score": 63.0,
    "adjustment_probability": 72.5,
    "action": "建议分批赎回，显著降低风险敞口",
    "action_level": "warning"
  },
  "metrics": { ... },
  "charts": { "flow_chart": "...", "score_dashboard": "...", "backtest": "..." }
}
```

## 评分体系

### 五维度权重

| 维度 | 权重 | 说明 |
|------|------|------|
| ETF流向 | 30% | 核心领先指标 |
| 市场位置 | 20% | 估值与乖离率 |
| 投资者结构 | 20% | 机构vs散户 |
| 量价背离 | 15% | 技术形态 |
| 政策/事件 | 15% | 外部因素 |

### 决策矩阵

| 评分 | 调整概率 | 操作建议 |
|------|----------|----------|
| >80分 | >80% | 减仓避险，降至半仓以下 |
| 60-80分 | 60-80% | 停止加仓，收紧止损 |
| 40-60分 | 40-60% | 提高警惕，观察为主 |
| <40分 | <40% | 正常持仓，逢低布局 |

## 配置说明

编辑 `config.yaml` 可调整：

- 预警阈值（黄色/红色）
- 五维度权重
- ETF 监控列表
- 输出格式

## 技术栈

- **后端**: FastAPI + Uvicorn
- **数据处理**: pandas, numpy
- **可视化**: Plotly (Web), matplotlib (CLI)
- **数据源**: akshare, tushare

## 注意事项

1. 需要 Python 3.11+
2. 实时模式需配置 akshare/tushare API
3. 模拟数据仅供演示，不构成投资建议

## License

MIT
