"""
影分身 Agent 记忆协同系统 - 性能优化模块

提供以下性能优化：
1. 批量写入优化 - 使用事务批量插入
2. 连接池 - 复用数据库连接
3. 索引优化 - 增量索引构建
4. 缓存层 - 热点数据缓存
5. 异步操作 - 非阻塞 I/O
"""

import sqlite3
import asyncio
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any, Generator
from dataclasses import dataclass, field
from queue import Queue, Empty
import time
import logging

logger = logging.getLogger("shadowclone.performance")


@dataclass
class PerformanceStats:
    """性能统计"""
    total_writes: int = 0
    total_reads: int = 0
    total_batch_writes: int = 0
    avg_write_time_ms: float = 0.0
    avg_read_time_ms: float = 0.0
    batch_write_time_ms: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0
    connection_reuses: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_writes": self.total_writes,
            "total_reads": self.total_reads,
            "total_batch_writes": self.total_batch_writes,
            "avg_write_time_ms": round(self.avg_write_time_ms, 2),
            "avg_read_time_ms": round(self.avg_read_time_ms, 2),
            "batch_write_time_ms": round(self.batch_write_time_ms, 2),
            "cache_hit_rate": round(
                self.cache_hits / (self.cache_hits + self.cache_misses) * 100 
                if (self.cache_hits + self.cache_misses) > 0 else 0, 2
            ),
            "connection_reuses": self.connection_reuses,
        }


class ConnectionPool:
    """数据库连接池"""
    
    def __init__(
        self,
        db_path: str,
        max_connections: int = 10,
        max_idle_time: float = 300.0,  # 5 分钟
    ):
        self.db_path = db_path
        self.max_connections = max_connections
        self.max_idle_time = max_idle_time
        
        self._pool: Queue = Queue(maxsize=max_connections)
        self._lock = threading.Lock()
        self._created = 0
        self._stats = PerformanceStats()
        
        # 预创建连接
        self._warm_up()
    
    def _warm_up(self):
        """预热连接池"""
        for i in range(min(3, self.max_connections)):
            try:
                conn = self._create_connection()
                self._pool.put(conn)
                self._created += 1
            except Exception as e:
                logger.warning(f"Failed to create connection: {e}")
    
    def _create_connection(self) -> sqlite3.Connection:
        """创建新连接"""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=10000")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn
    
    def get_connection(self, timeout: float = 5.0) -> sqlite3.Connection:
        """获取连接"""
        try:
            conn = self._pool.get(timeout=timeout)
            
            # 检查连接是否过期
            if hasattr(conn, '_last_used'):
                idle_time = time.time() - conn._last_used
                if idle_time > self.max_idle_time:
                    conn.close()
                    conn = self._create_connection()
                else:
                    with self._lock:
                        self._stats.connection_reuses += 1
            
            conn._last_used = time.time()
            return conn
            
        except Empty:
            # 池空，创建新连接（不超过最大值）
            with self._lock:
                if self._created < self.max_connections:
                    conn = self._create_connection()
                    conn._last_used = time.time()
                    self._created += 1
                    return conn
            
            # 池满且无可用连接，等待
            conn = self._pool.get(timeout=timeout)
            conn._last_used = time.time()
            return conn
    
    def return_connection(self, conn: sqlite3.Connection):
        """归还连接"""
        try:
            conn._last_used = time.time()
            self._pool.put_nowait(conn)
        except:
            # 池满，关闭连接
            try:
                conn.close()
            except:
                pass
    
    def close_all(self):
        """关闭所有连接"""
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.close()
            except:
                break
        
        self._created = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """获取连接池统计"""
        return {
            "max_connections": self.max_connections,
            "available_connections": self._pool.qsize(),
            "created_connections": self._created,
            "connection_reuses": self._stats.connection_reuses,
        }


class MemoryCache:
    """内存缓存层"""
    
    def __init__(self, max_size: int = 1000, ttl_seconds: float = 300.0):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        
        self._cache: Dict[str, Any] = {}
        self._timestamps: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._stats = PerformanceStats()
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        with self._lock:
            if key not in self._cache:
                self._stats.cache_misses += 1
                return None
            
            # 检查过期
            if time.time() - self._timestamps[key] > self.ttl_seconds:
                del self._cache[key]
                del self._timestamps[key]
                self._stats.cache_misses += 1
                return None
            
            self._stats.cache_hits += 1
            return self._cache[key]
    
    def set(self, key: str, value: Any):
        """设置缓存"""
        with self._lock:
            # 检查容量
            if len(self._cache) >= self.max_size:
                # 删除最旧的条目
                oldest_key = min(self._timestamps, key=self._timestamps.get)
                del self._cache[oldest_key]
                del self._timestamps[oldest_key]
            
            self._cache[key] = value
            self._timestamps[key] = time.time()
    
    def invalidate(self, key: str):
        """使缓存失效"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                del self._timestamps[key]
    
    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._timestamps.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        return {
            "size": len(self._cache),
            "max_size": self.max_size,
            "hits": self._stats.cache_hits,
            "misses": self._stats.cache_misses,
            "hit_rate": round(
                self._stats.cache_hits / (self._stats.cache_hits + self._stats.cache_misses) * 100
                if (self._stats.cache_hits + self._stats.cache_misses) > 0 else 0, 2
            ),
        }


class BatchWriter:
    """批量写入器"""
    
    def __init__(
        self,
        db_path: str,
        batch_size: int = 100,
        flush_interval: float = 5.0,
    ):
        self.db_path = db_path
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        
        self._buffer: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._last_flush = time.time()
        self._stats = PerformanceStats()
        
        self._flush_thread: Optional[threading.Thread] = None
        self._running = False
        self._stop_event = threading.Event()
    
    def add(self, entry_data: Dict[str, Any]):
        """添加条目到缓冲区"""
        with self._lock:
            self._buffer.append(entry_data)
            self._stats.total_writes += 1
            
            # 检查是否需要刷新
            if len(self._buffer) >= self.batch_size:
                self._flush_locked()
    
    def _flush_locked(self):
        """执行刷新（需持有锁）"""
        if not self._buffer:
            return
        
        start_time = time.time()
        
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute("PRAGMA journal_mode=WAL")
            
            cursor = conn.cursor()
            
            # 批量插入
            cursor.executemany(
                """
                INSERT OR REPLACE INTO memory_entries (
                    id, content, layer, domain, namespace, source_agent,
                    timestamp, version, confidence, tags, expires_at,
                    reference_sources, metadata, created_by, last_accessed, access_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        e["id"], e["content"], e["layer"], e["domain"], e["namespace"],
                        e["source_agent"], e["timestamp"], e["version"], e["confidence"],
                        e["tags"], e["expires_at"], e["reference_sources"],
                        e["metadata"], e["created_by"], e["last_accessed"], e["access_count"],
                    )
                    for e in self._buffer
                ],
            )
            
            conn.commit()
            conn.close()
            
            flush_time = (time.time() - start_time) * 1000
            self._stats.batch_write_time_ms += flush_time
            self._stats.total_batch_writes += len(self._buffer)
            
            self._buffer.clear()
            self._last_flush = time.time()
            
        except Exception as e:
            logger.error(f"Batch flush error: {e}")
            raise
    
    def flush(self):
        """手动刷新"""
        with self._lock:
            self._flush_locked()
    
    def start_background_flush(self):
        """启动后台刷新"""
        if self._running:
            return
        
        self._running = True
        self._stop_event.clear()
        
        def _flush_loop():
            while not self._stop_event.is_set():
                try:
                    # 等待指定间隔
                    self._stop_event.wait(self.flush_interval)
                    
                    # 刷新缓冲区
                    with self._lock:
                        if self._buffer:
                            self._flush_locked()
                            
                except Exception as e:
                    logger.error(f"Background flush error: {e}")
        
        self._flush_thread = threading.Thread(target=_flush_loop, daemon=True)
        self._flush_thread.start()
    
    def stop(self):
        """停止后台刷新"""
        if not self._running:
            return
        
        self._stop_event.set()
        if self._flush_thread:
            self._flush_thread.join(timeout=5)
        
        # 刷新剩余数据
        self.flush()
        self._running = False
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        return {
            "buffer_size": len(self._buffer),
            "batch_size": self.batch_size,
            "total_writes": self._stats.total_writes,
            "total_batch_writes": self._stats.total_batch_writes,
            "batch_write_time_ms": round(self._stats.batch_write_time_ms, 2),
        }


class PerformanceMonitor:
    """性能监控器"""
    
    def __init__(self):
        self._stats = PerformanceStats()
        self._write_times: List[float] = []
        self._read_times: List[float] = []
        self._lock = threading.Lock()
        self._max_samples = 1000
    
    def record_write(self, duration_ms: float):
        """记录写入耗时"""
        with self._lock:
            self._stats.total_writes += 1
            self._write_times.append(duration_ms)
            
            # 限制样本数
            if len(self._write_times) > self._max_samples:
                self._write_times = self._write_times[-self._max_samples:]
            
            # 更新平均值
            self._stats.avg_write_time_ms = sum(self._write_times) / len(self._write_times)
    
    def record_read(self, duration_ms: float):
        """记录读取耗时"""
        with self._lock:
            self._stats.total_reads += 1
            self._read_times.append(duration_ms)
            
            if len(self._read_times) > self._max_samples:
                self._read_times = self._read_times[-self._max_samples:]
            
            self._stats.avg_read_time_ms = sum(self._read_times) / len(self._read_times)
    
    def record_batch_write(self, count: int, duration_ms: float):
        """记录批量写入"""
        with self._lock:
            self._stats.total_batch_writes += count
            self._stats.batch_write_time_ms = duration_ms
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        with self._lock:
            return {
                **self._stats.to_dict(),
                "write_samples": len(self._write_times),
                "read_samples": len(self._read_times),
            }
    
    def reset(self):
        """重置统计"""
        with self._lock:
            self._stats = PerformanceStats()
            self._write_times.clear()
            self._read_times.clear()


def timed_operation(stats: PerformanceMonitor, operation_type: str = "write"):
    """
    装饰器：记录操作耗时
    
    Usage:
        @timed_operation(monitor, "write")
        def my_operation():
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            start = time.time()
            result = func(*args, **kwargs)
            duration_ms = (time.time() - start) * 1000
            
            if operation_type == "write":
                stats.record_write(duration_ms)
            elif operation_type == "read":
                stats.record_read(duration_ms)
            
            return result
        
        return wrapper
    return decorator
