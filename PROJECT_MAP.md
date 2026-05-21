# 项目地图

## 模块依赖图

```
┌─────────────────────────────────────────────────────────────────┐
│                        入口层                                    │
├─────────────────────────────────────────────────────────────────┤
│  app.py (Web)              │  main.py (CLI)                     │
│  └── routers/analysis.py   │  └── run_mock_mode()               │
└─────────────────────────────────────────────────────────────────┘
              │                           │
              └───────────┬───────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                        服务层                                    │
├─────────────────────────────────────────────────────────────────┤
│  services/analysis_service.py                                   │
│  └── AnalysisService.analyze(scenario)                          │
└─────────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                      核心业务层                                  │
├─────────────────────────────────────────────────────────────────┤
│  core/mock_data.py          →  MockDataSource                   │
│  core/indicators.py         →  IndicatorCalculator              │
│  core/scorer.py             →  Scorer                           │
│  core/alert.py              →  AlertReporter                    │
└─────────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                        展示层                                    │
├─────────────────────────────────────────────────────────────────┤
│  utils/chart_builder.py (Web)  →  Plotly JSON                   │
│  utils/visualizer.py (CLI)     →  PNG files                     │
└─────────────────────────────────────────────────────────────────┘
```

## Web 数据流

```
HTTP 请求
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  FastAPI (app.py)                                           │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ routers/analysis.py                                  │    │
│  │  @router.post("/analyze")                            │    │
│  └──────────────────────┬──────────────────────────────┘    │
└─────────────────────────┼───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  services/analysis_service.py                               │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ 1. MockDataSource.get_etf_flow()                     │    │
│  │ 2. IndicatorCalculator.calc_*()                      │    │
│  │ 3. Scorer.score()                                    │    │
│  │ 4. ChartBuilder.build_*()                            │    │
│  └──────────────────────┬──────────────────────────────┘    │
└─────────────────────────┼───────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  JSON Response                                              │
│  {                                                          │
│    "score": { "total_score": 63, ... },                     │
│    "metrics": { ... },                                      │
│    "charts": { "flow_chart": "...", ... }                   │
│  }                                                          │
└─────────────────────────────────────────────────────────────┘
                          │
                          ▼
              static/index.html (Plotly 渲染)
```

## API 端点

| 方法 | 路径 | 说明 | 请求示例 |
|------|------|------|----------|
| POST | `/api/analyze` | 执行分析 | `{"mode":"mock","scenario":"crash_top"}` |
| GET | `/api/config` | 获取配置 | - |
| GET | `/api/health` | 健康检查 | - |
| GET | `/` | 前端页面 | - |
| GET | `/docs` | API 文档 | - |

## 核心数据结构

### 请求模型

```python
class AnalyzeRequest(BaseModel):
    mode: str = "mock"           # mock | live
    scenario: str = "mixed"      # normal | crash_top | panic_bottom | structure_shift
```

### 响应模型

```python
class AnalyzeResponse(BaseModel):
    score: ScoreResultResponse     # 评分结果
    metrics: MetricsBundle         # 指标数据
    charts: Dict[str, str]         # Plotly JSON 图表
```

### 评分结果

```python
class ScoreResult:
    total_score: float              # 0-100 总分
    adjustment_probability: float   # 调整概率 %
    action: str                     # 操作建议
    action_level: str               # normal | caution | warning | danger
    dimension_scores: Dict          # 五维度得分
    reasons: List[str]              # 评分理由
```

## 外部依赖

### Python 包

| 包名 | 用途 | 版本 |
|------|------|------|
| fastapi | Web 框架 | >=0.109.0 |
| uvicorn | ASGI 服务器 | >=0.27.0 |
| plotly | 交互式图表 | >=5.18.0 |
| pydantic | 数据验证 | >=2.5.0 |
| pandas | 数据处理 | >=1.5.0 |
| numpy | 数值计算 | >=1.23.0 |
| matplotlib | 静态图表 | >=3.6.0 |
| pyyaml | 配置解析 | >=6.0 |

### 数据源（可选）

| 服务 | 用途 | 状态 |
|------|------|------|
| akshare | 免费 A 股数据 | 接口未实现 |
| tushare | 专业金融数据 | 接口未实现 |

---

## 技术债务

| 优先级 | 问题 | 位置 | 建议 |
|--------|------|------|------|
| 严重 | 无测试覆盖 | 全项目 | 为 core/ 添加单元测试 |
| 高 | 实时模式未实现 | data_source.py | 实现 akshare 接口 |
| 中 | 无错误处理 | main.py, routers/ | 添加 try-except |

---

## 开发指南

### 添加新指标

1. 编辑 `core/indicators.py`
2. 添加新的计算方法到 `IndicatorCalculator`
3. 更新 `services/analysis_service.py` 调用新方法
4. 更新 `models/schemas.py` 响应模型

### 修改评分逻辑

1. 编辑 `core/scorer.py`
2. 修改 `Scorer.score()` 方法
3. 调整 `config.yaml` 中的权重配置

### 添加新图表

1. 编辑 `utils/chart_builder.py`
2. 添加新的 `build_*` 方法
3. 更新 `services/analysis_service.py` 调用
4. 更新 `static/index.html` 渲染逻辑
