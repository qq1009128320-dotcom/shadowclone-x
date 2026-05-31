"""
影分身 Agent 记忆协同系统 - 回流优先级队列和失败重试

功能：
- 回流任务优先级队列
- 失败重试机制（指数退避）
- 回流任务超时控制
- 回流任务状态跟踪
"""

import asyncio
import heapq
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import uuid

logger = logging.getLogger("shadowclone.reflux")


class ReflowTaskStatus(str, Enum):
    """回流任务状态"""
    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    CANCELLED = "cancelled"


class ReflowPriority(int, Enum):
    """回流优先级"""
    CRITICAL = 1    # 关键业务记忆
    HIGH = 2        # 高置信度记忆
    NORMAL = 3      # 普通记忆
    LOW = 4         # 低优先级记忆
    BATCH = 5       # 批量处理


@dataclass
class ReflowTask:
    """回流任务"""
    id: str
    source_entry_id: str
    source_layer: str
    target_layer: str
    content: str
    domain: str
    namespace: str
    source_agent: str
    confidence: float
    priority: ReflowPriority
    status: ReflowTaskStatus
    created_at: datetime
    scheduled_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    retry_count: int = 0
    max_retries: int = 3
    error_message: Optional[str] = None
    target_entry_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __lt__(self, other: "ReflowTask") -> bool:
        """用于优先级队列的比较"""
        # 优先级低的值先出队
        if self.priority != other.priority:
            return self.priority < other.priority
        # 同优先级按创建时间
        return self.created_at < other.created_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_entry_id": self.source_entry_id,
            "source_layer": self.source_layer,
            "target_layer": self.target_layer,
            "content": self.content[:100] + "..." if len(self.content) > 100 else self.content,
            "domain": self.domain,
            "namespace": self.namespace,
            "source_agent": self.source_agent,
            "confidence": self.confidence,
            "priority": self.priority.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "error_message": self.error_message,
            "target_entry_id": self.target_entry_id,
        }
    
    @classmethod
    def create(
        cls,
        source_entry_id: str,
        source_layer: str,
        target_layer: str,
        content: str,
        domain: str,
        namespace: str,
        source_agent: str,
        confidence: float,
        priority: ReflowPriority = ReflowPriority.NORMAL,
    ) -> "ReflowTask":
        """创建回流任务"""
        return cls(
            id=str(uuid.uuid4()),
            source_entry_id=source_entry_id,
            source_layer=source_layer,
            target_layer=target_layer,
            content=content,
            domain=domain,
            namespace=namespace,
            source_agent=source_agent,
            confidence=confidence,
            priority=priority,
            status=ReflowTaskStatus.PENDING,
            created_at=datetime.now(timezone.utc),
        )


@dataclass
class RetryConfig:
    """重试配置"""
    max_retries: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True
    
    def get_delay(self, retry_count: int) -> float:
        """计算延迟时间（指数退避）"""
        delay = self.base_delay_seconds * (self.exponential_base ** retry_count)
        delay = min(delay, self.max_delay_seconds)
        
        if self.jitter:
            import random
            delay = delay * 0.5 + random.random() * delay
        
        return delay


class ReflowPriorityQueue:
    """回流优先级队列"""
    
    def __init__(
        self,
        max_size: int = 10000,
        retry_config: Optional[RetryConfig] = None,
        timeout_seconds: float = 300.0,
    ):
        self.max_size = max_size
        self.retry_config = retry_config or RetryConfig()
        self.timeout_seconds = timeout_seconds
        
        self._queue: List[ReflowTask] = []
        self._task_map: Dict[str, ReflowTask] = {}
        self._lock = asyncio.Lock()
        self._not_empty = asyncio.Condition()
        
        self._stats = {
            "total_enqueued": 0,
            "total_completed": 0,
            "total_failed": 0,
            "total_retried": 0,
            "total_cancelled": 0,
        }
    
    async def enqueue(self, task: ReflowTask) -> str:
        """
        入队任务
        
        Args:
            task: 回流任务
        
        Returns:
            任务 ID
        """
        async with self._lock:
            if len(self._queue) >= self.max_size:
                raise ValueError(f"Queue full (max_size={self.max_size})")
            
            task.status = ReflowTaskStatus.QUEUED
            heapq.heappush(self._queue, task)
            self._task_map[task.id] = task
            self._stats["total_enqueued"] += 1
        
        # 通知有任务可用（需要持有 Condition 的锁）
        async with self._not_empty:
            self._not_empty.notify()
        
        logger.debug(f"Task enqueued: {task.id} (priority={task.priority.value})")
        
        return task.id
    
    async def dequeue(self, timeout: float = 1.0) -> Optional[ReflowTask]:
        """
        出队任务
        
        Args:
            timeout: 等待超时时间
        
        Returns:
            回流任务或 None
        """
        async with self._not_empty:
            try:
                await asyncio.wait_for(
                    self._wait_for_task(),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                return None
            
            # 在 Condition 锁内操作队列
            if self._queue:
                task = heapq.heappop(self._queue)
                del self._task_map[task.id]
                task.status = ReflowTaskStatus.PROCESSING
                task.started_at = datetime.now(timezone.utc)
                
                logger.debug(f"Task dequeued: {task.id} (priority={task.priority.value})")
                
                return task
        
        return None
    
    async def _wait_for_task(self):
        """等待任务可用"""
        while not self._queue:
            await self._not_empty.wait()
    
    async def retry(self, task: ReflowTask, error: str) -> bool:
        """
        重试任务
        
        Args:
            task: 任务
            error: 错误信息
        
        Returns:
            是否成功重试
        """
        async with self._lock:
            if task.retry_count >= task.max_retries:
                task.status = ReflowTaskStatus.FAILED
                task.error_message = error
                self._stats["total_failed"] += 1
                logger.warning(
                    f"Task failed after {task.retry_count} retries: {task.id}"
                )
                return False
            
            task.retry_count += 1
            task.error_message = error
            task.status = ReflowTaskStatus.RETRYING
            
            # 计算延迟
            delay = self.retry_config.get_delay(task.retry_count)
            
            logger.info(
                f"Retrying task {task.id} (attempt {task.retry_count}/{task.max_retries}, "
                f"delay={delay:.2f}s)"
            )
            
            self._stats["total_retried"] += 1
            
            # 延迟后重新入队
            asyncio.create_task(self._delayed_enqueue(task, delay))
            
            return True
    
    async def _delayed_enqueue(self, task: ReflowTask, delay: float):
        """延迟入队"""
        await asyncio.sleep(delay)
        
        async with self._lock:
            task.status = ReflowTaskStatus.QUEUED
            task.error_message = None
            heapq.heappush(self._queue, task)
            self._task_map[task.id] = task
        
        # 通知在 Condition 锁内
        async with self._not_empty:
            self._not_empty.notify()
    
    async def complete(self, task: ReflowTask, target_entry_id: Optional[str] = None):
        """标记任务完成"""
        async with self._lock:
            task.status = ReflowTaskStatus.COMPLETED
            task.completed_at = datetime.now(timezone.utc)
            task.target_entry_id = target_entry_id
            
            if task.id in self._task_map:
                del self._task_map[task.id]
            
            self._stats["total_completed"] += 1
            
            logger.info(f"Task completed: {task.id}")
    
    async def cancel(self, task_id: str) -> bool:
        """取消任务"""
        async with self._lock:
            if task_id in self._task_map:
                task = self._task_map[task_id]
                task.status = ReflowTaskStatus.CANCELLED
                
                # 从队列中移除（需要重新构建堆）
                self._queue = [t for t in self._queue if t.id != task_id]
                heapq.heapify(self._queue)
                
                del self._task_map[task_id]
                self._stats["total_cancelled"] += 1
                
                logger.info(f"Task cancelled: {task_id}")
                return True
            
            return False
    
    def get_task(self, task_id: str) -> Optional[ReflowTask]:
        """获取任务"""
        return self._task_map.get(task_id)
    
    def get_pending_tasks(self, limit: int = 100) -> List[ReflowTask]:
        """获取待处理任务"""
        return [
            t for t in self._queue
            if t.status in (ReflowTaskStatus.PENDING, ReflowTaskStatus.QUEUED)
        ][:limit]
    
    def get_failed_tasks(self, limit: int = 100) -> List[ReflowTask]:
        """获取失败任务"""
        return [
            t for t in self._task_map.values()
            if t.status == ReflowTaskStatus.FAILED
        ][:limit]
    
    def size(self) -> int:
        """队列大小"""
        return len(self._queue)
    
    def is_empty(self) -> bool:
        """是否为空"""
        return len(self._queue) == 0
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        status_counts = {}
        for status in ReflowTaskStatus:
            count = sum(
                1 for t in self._task_map.values()
                if t.status == status
            )
            status_counts[status.value] = count
        
        return {
            **self._stats,
            "queue_size": self.size(),
            "status_breakdown": status_counts,
            "retry_config": {
                "max_retries": self.retry_config.max_retries,
                "base_delay": self.retry_config.base_delay_seconds,
                "max_delay": self.retry_config.max_delay_seconds,
            },
        }
    
    def clear(self):
        """清空队列"""
        self._queue.clear()
        self._task_map.clear()


class ReflowScheduler:
    """回流调度器（增强版）"""
    
    def __init__(
        self,
        priority_queue: ReflowPriorityQueue,
        execute_callback: Callable[[ReflowTask], Any],
    ):
        self.priority_queue = priority_queue
        self.execute_callback = execute_callback
        
        self._running = False
        self._workers: List[asyncio.Task] = []
        self._worker_count = 4  # 默认 4 个 worker
    
    def set_worker_count(self, count: int):
        """设置 worker 数量"""
        self._worker_count = max(1, count)
    
    async def _worker_loop(self, worker_id: int):
        """worker 循环"""
        logger.info(f"Reflow worker {worker_id} started")
        
        while self._running:
            try:
                task = await self.priority_queue.dequeue(timeout=1.0)
                
                if task:
                    try:
                        # 执行回流
                        result = self.execute_callback(task)
                        
                        if asyncio.iscoroutine(result):
                            result = await result
                        
                        # 检查是否成功
                        if result and isinstance(result, dict):
                            if result.get("success"):
                                await self.priority_queue.complete(
                                    task,
                                    result.get("target_entry_id"),
                                )
                            else:
                                await self.priority_queue.retry(task, result.get("error", "Unknown error"))
                        else:
                            await self.priority_queue.complete(task)
                            
                    except Exception as e:
                        await self.priority_queue.retry(task, str(e))
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
        
        logger.info(f"Reflow worker {worker_id} stopped")
    
    def start(self):
        """启动调度器"""
        if self._running:
            return
        
        self._running = True
        self._workers = [
            asyncio.create_task(self._worker_loop(i))
            for i in range(self._worker_count)
        ]
        
        logger.info(f"Reflow scheduler started with {self._worker_count} workers")
    
    def stop(self):
        """停止调度器"""
        if not self._running:
            return
        
        self._running = False
        
        for worker in self._workers:
            worker.cancel()
        
        if self._workers:
            # 在已运行的事件循环中使用 gather
            asyncio.gather(*self._workers, return_exceptions=True)
        
        self._workers.clear()
        
        logger.info("Reflow scheduler stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        return {
            "running": self._running,
            "worker_count": self._worker_count,
            "queue_stats": self.priority_queue.get_stats(),
        }
