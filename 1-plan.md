# 实时模式实现计划

## 需求概述

将 ETF 预警系统从 Mock 模式升级为实时模式，使用 Tushare API 获取真实数据。

## 数据源分配

| 数据类型 | 来源 | 状态 |
|----------|------|------|
| 指数行情 | Tushare `index_daily` | ✅ |
| 北向资金 | Tushare `moneyflow_hsgt` | ✅ |
| 两融余额 | Tushare `margin` | ✅ |
| ETF申赎 | AkShare | ✅ |
| 投资者结构 | Mock | ⚠️ 无数据源 |

## 任务清单

### Task 1: 更新配置文件
- **文件**: `config.yaml`
- **操作**: 修改
- **内容**: 添加 Tushare token 和混合模式配置

### Task 2: 实现 Tushare 指数数据
- **文件**: `core/data_source.py`
- **操作**: 修改
- **内容**: 实现 `get_index_data()` 方法

### Task 3: 实现 Tushare 北向资金
- **文件**: `core/data_source.py`
- **操作**: 修改
- **内容**: 实现 `get_northbound_flow()` 方法

### Task 4: 实现 Tushare 两融余额
- **文件**: `core/data_source.py`
- **操作**: 修改
- **内容**: 实现 `get_margin_balance()` 方法

### Task 5: 实现 AkShare ETF 数据
- **文件**: `core/data_source.py`
- **操作**: 修改
- **内容**: 实现 ETF 申赎数据获取

### Task 6: 创建混合数据服务
- **文件**: `services/hybrid_data_service.py`
- **操作**: 新建
- **内容**: 整合多数据源

### Task 7: 更新分析服务
- **文件**: `services/analysis_service.py`
- **操作**: 修改
- **内容**: 支持 live 模式

### Task 8: 更新 API 路由
- **文件**: `routers/analysis.py`
- **操作**: 修改
- **内容**: 支持 live 模式请求

### Task 9: 更新前端页面
- **文件**: `static/index.html`
- **操作**: 修改
- **内容**: 添加数据源选择和刷新按钮

### Task 10: 测试验证
- **操作**: 测试
- **内容**: 端到端测试

---

## 执行顺序

```
Task 1-5 (数据源实现)
    ↓
Task 6-7 (服务层)
    ↓
Task 8-9 (接口层)
    ↓
Task 10 (测试)
```

## Tushare Token

```
720c3a0435a2e7abfe85050a473d11a65de6b830b9478f6b74ff92d8
```

## 验证标准

- [ ] Tushare API 连接成功
- [ ] 各数据源能获取真实数据
- [ ] Live 模式分析结果正确
- [ ] 前端显示实时数据
- [ ] 手动刷新功能正常
