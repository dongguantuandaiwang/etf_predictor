#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF 赎回预警系统 - Web 应用入口

启动方式:
    uvicorn app:app --reload --port 8000

访问:
    http://localhost:8000
    http://localhost:8000/docs (API 文档)
"""
from __future__ import print_function, unicode_literals

import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from routers import analysis

# 创建 FastAPI 应用
app = FastAPI(
    title="ETF 赎回预警系统",
    description="基于四维预警指标体系 + 五步法评分决策的A股指数下跌预判工具",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# 注册 API 路由
app.include_router(analysis.router, prefix="/api", tags=["分析"])

# 静态文件目录
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

# 挂载静态文件
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
async def root():
    """返回前端页面"""
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "ETF 赎回预警系统 API", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
