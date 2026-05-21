# 宽基ETF赎回预警系统

基于"四维预警指标体系 + 五步法评分决策"的A股指数下跌预判工具。

## 技术栈

- **语言**: Python 3.11+
- **Web 框架**: FastAPI + Uvicorn
- **数据处理**: pandas, numpy
- **可视化**: matplotlib (CLI), Plotly (Web 交互式)
- **数据源**: akshare (免费), tushare (需Token)
- **CLI**: click, rich
- **配置**: pyyaml

## 项目结构

```
etf_predictor/
├── app.py                    # FastAPI Web 入口
├── main.py                   # CLI 入口
├── config.yaml               # 配置文件
├── requirements.txt          # 依赖清单
├── routers/
│   └── analysis.py           # API 路由
├── services/
│   └── analysis_service.py   # 业务逻辑封装
├── models/
│   └── schemas.py            # Pydantic 模型
├── core/
│   ├── data_source.py        # 数据源抽象层
│   ├── mock_data.py          # 模拟数据生成器
│   ├── indicators.py         # 四维指标计算引擎
│   ├── scorer.py             # 五步法评分系统
│   └── alert.py              # 报告生成
├── utils/
│   ├── visualizer.py         # matplotlib 静态图表 (CLI)
│   └── chart_builder.py      # Plotly 交互图表 (Web)
└── static/
    └── index.html            # Web 前端页面
```

## 运行方式

### Web 模式（推荐）

```bash
# 安装依赖
pip3 install -r requirements.txt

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

## API 端点

| 方法 | 路径 | 说明 | 请求体 |
|------|------|------|--------|
| POST | `/api/analyze` | 执行分析 | `{"mode":"mock","scenario":"crash_top"}` |
| GET | `/api/config` | 获取配置 | - |
| GET | `/api/health` | 健康检查 | - |

## 核心模块职责

| 模块 | 职责 | 复用状态 |
|------|------|----------|
| `core/indicators.py` | 四维指标计算 | 100% 复用 |
| `core/scorer.py` | 五维度评分 | 100% 复用 |
| `core/mock_data.py` | 模拟数据生成 | 100% 复用 |
| `services/analysis_service.py` | 业务逻辑封装 | Web 专用 |
| `utils/chart_builder.py` | Plotly 交互图表 | Web 专用 |
| `utils/visualizer.py` | matplotlib 静态图表 | CLI 专用 |

## 配置文件 (config.yaml)

| 配置项 | 说明 |
|--------|------|
| `data_source.provider` | mock / akshare / tushare |
| `etf_watchlist.broad_based` | 监控的宽基ETF列表 |
| `thresholds.*` | 预警阈值（黄色/红色） |
| `scoring.weights` | 五维度权重（总和=1.0） |

## 代码风格规则

- **编码声明**: `# -*- coding: utf-8 -*-`
- **类命名**: 大驼峰（`IndicatorCalculator`）
- **方法命名**: 下划线（`calc_etf_flow_metrics`）
- **注释**: 中文注释

## 常见陷阱

1. **实时模式未实现**: 需自行接入 akshare/tushare 接口
2. **numpy 序列化**: Web 响应需使用 `NumpyEncoder` 处理 numpy 类型
3. **Python 版本**: 需要 Python 3.11+，系统默认 Python 2 不支持
4. **中文字体**: matplotlib 需配置中文字体（仅 CLI 模式）

## 环境变量

| 变量 | 必需 | 说明 |
|------|------|------|
| `TUSHARE_TOKEN` | 可选 | Tushare API Token |
