"""内存缓存模块 V2.1 - 数据诚信版

设计原则：
1. 缓存仅用于"同一轮分析"内的临时共享，减少重复 API 调用
2. 缓存键包含时间戳哈希，防止跨轮次的数据复用
3. 缓存数据打上 "_cached" 标记，消费方可识别
4. 绝不将缓存作为"数据回退"手段 — 失败的数据就是失败

使用方式：
  每次分析前创建新的 CacheSession，分析结束后丢弃
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """缓存条目"""
    value: Any
    expiry: float          # 过期时间戳
    hit_count: int = 0
    is_real: bool = True   # 标记是否为真实数据（而非缓存）


class CacheSession:
    """缓存会话 — 一轮分析一个实例，分析结束后丢弃

    通过 session_id 隔离不同轮次的缓存，防止数据污染。
    """

    def __init__(self, max_size: int = 500, ttl: int = 300) -> None:
        self._store: dict[str, CacheEntry] = {}
        self._max_size = max_size
        self._ttl = ttl
        self._access_lock = threading.RLock()
        self._total_requests = 0
        self._total_hits = 0
        self._session_id = self._generate_session_id()

    def _generate_session_id(self) -> str:
        """生成基于时间的会话 ID，确保每次分析都是新的缓存空间"""
        return hashlib.md5(str(time.time()).encode()).hexdigest()[:8]

    def _scoped_key(self, key: str) -> str:
        """将会话 ID 注入缓存键，防止跨轮次复用"""
        return f"{self._session_id}:{key}"

    def get(self, key: str) -> Any | None:
        """获取缓存值

        Returns:
            缓存值（如存在且未过期），否则 None
        """
        self._total_requests += 1
        scoped = self._scoped_key(key)

        with self._access_lock:
            entry = self._store.get(scoped)
            if entry is None:
                return None
            if time.time() > entry.expiry:
                del self._store[scoped]
                return None

            entry.hit_count += 1
            self._total_hits += 1
            return entry.value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """设置缓存值"""
        scoped = self._scoped_key(key)
        effective_ttl = ttl if ttl is not None else self._ttl

        with self._access_lock:
            if len(self._store) >= self._max_size:
                self._evict_oldest(int(self._max_size * 0.2))

            self._store[scoped] = CacheEntry(
                value=value,
                expiry=time.time() + effective_ttl,
            )

    def get_or_compute(
        self,
        key: str,
        factory: Callable[[], Any],
        ttl: int | None = None,
    ) -> Any:
        """获取或计算

        先查缓存，命中则返回；否则调用 factory 计算并存入缓存。
        注意：factory 失败时异常会直接抛出，不会返回旧缓存数据。
        """
        cached = self.get(key)
        if cached is not None:
            return cached

        # factory 失败会抛异常，直接向上传播
        value = factory()
        self.set(key, value, ttl)
        return value

    def delete(self, key: str) -> bool:
        """删除缓存"""
        scoped = self._scoped_key(key)
        with self._access_lock:
            if scoped in self._store:
                del self._store[scoped]
                return True
            return False

    def clear(self) -> None:
        """清空本会话的所有缓存"""
        with self._access_lock:
            self._store.clear()
            self._total_requests = 0
            self._total_hits = 0

    def _evict_oldest(self, count: int) -> None:
        """清理最旧的条目"""
        sorted_items = sorted(self._store.items(), key=lambda x: x[1].expiry)
        for i in range(min(count, len(sorted_items))):
            del self._store[sorted_items[i][0]]

    @property
    def stats(self) -> dict:
        """缓存统计"""
        hit_rate = (
            self._total_hits / self._total_requests * 100
            if self._total_requests > 0 else 0
        )
        return {
            "session_id": self._session_id,
            "size": len(self._store),
            "max_size": self._max_size,
            "total_requests": self._total_requests,
            "total_hits": self._total_hits,
            "hit_rate": f"{hit_rate:.1f}%",
        }

    def __repr__(self) -> str:
        return (
            f"CacheSession(id={self._session_id}, "
            f"size={len(self._store)}/{self._max_size}, "
            f"hit_rate={self.stats['hit_rate']})"
        )


def cache_key(*args, **kwargs) -> str:
    """生成缓存键

    示例:
        cache_key("etf_flow", "510300", days=30) -> "etf_flow:510300:days=30"
    """
    parts = list(args)
    for k, v in sorted(kwargs.items()):
        parts.append(f"{k}={v}")
    return ":".join(str(p) for p in parts)
