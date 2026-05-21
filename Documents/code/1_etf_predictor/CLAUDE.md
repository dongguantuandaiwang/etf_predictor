# 宽基ETF赎回预警系统

基于"四维预警指标体系 + 五步法评分决策"的A股指数下跌预判工具。

## 重要规则

### 实时模式禁止使用 Mock 数据

**Live 模式下绝对不允许使用 Mock 假数据！**

- 如果实时数据获取失败，应返回空数据或抛出异常，而不是回退到 Mock 数据
- 对于无真实数据源的数据类型（如投资者结构），应返回空 DataFrame，并在日志中记录警告
- 用户明确要求：宁可缺少数据，也不要用假数据误导决策

### 数据存储方式

当前系统**不缓存历史数据**：
- 每次分析都从 API 实时获取数据
- 数据仅在内存中使用，分析完成后丢弃
- 只保存输出结果：图表(.png)、报告(.html/.json)

如需历史数据缓存，需要额外开发数据持久化模块。

## 架构概述

Python 数据分析工具，支持 CLI 和 Web 两种运行模式。模块化设计，核心逻辑与展示层分离。数据流：配置加载 → 数据获取 → 指标计算 → 综合评分 → 报告生成 → 可视化输出。

## 技术栈

| 类别 | 技术 |
|------|------|
| 语言 | Python 3.11+ |
| Web 框架 | FastAPI + Uvicorn |
| 数据处理 | pandas, numpy |
| 可视化 | matplotlib (CLI), Plotly (Web) |
| 数据源 | akshare (免费), tushare (需Token) |
| CLI | click, rich |
| 配置 | pyyaml |

## 关键目录

| 目录/文件 | 职责 |
|-----------|------|
| `app.py` | FastAPI Web 应用入口 |
| `main.py` | CLI 入口 |
| `config.yaml` | 预警阈值、权重、ETF列表配置 |
| `routers/` | API 路由定义 |
| `services/` | 业务逻辑封装层 |
| `models/` | Pydantic 数据模型 |
| `core/` | 核心业务逻辑（可复用） |
| `utils/` | 工具模块（visualizer, chart_builder） |
| `static/` | Web 前端静态文件 |

## 运行命令

```bash
# 安装依赖
pip3 install -r requirements.txt

# === Web 模式（推荐） ===
python3 -m uvicorn app:app --reload --port 8000
# 访问: http://localhost:8000
# API文档: http://localhost:8000/docs

# === CLI 模式 ===
python3 main.py --mode mock --scenario crash_top      # 高位避险型
python3 main.py --mode mock --scenario panic_bottom   # 恐慌底部
python3 main.py --mode mock --scenario normal         # 正常震荡
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/analyze` | 执行分析 |
| GET | `/api/config` | 获取配置 |
| GET | `/api/health` | 健康检查 |
| GET | `/docs` | API 文档 |

## 代码风格

- 编码声明：`# -*- coding: utf-8 -*-`
- 类命名：大驼峰（`IndicatorCalculator`）
- 方法命名：下划线（`calc_etf_flow_metrics`）
- 注释：中文注释

## 常见陷阱

1. **实时模式未实现**：`run_live_mode()` 抛出 `NotImplementedError`
2. **numpy 类型序列化**：Web 响应需使用 `NumpyEncoder`
3. **Python 版本**：需 Python 3.11+，系统默认 Python 2 不支持

## 环境变量

| 变量 | 说明 |
|------|------|
| `TUSHARE_TOKEN` | Tushare API Token（可选） |
