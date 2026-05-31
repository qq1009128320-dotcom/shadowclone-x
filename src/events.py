"""
影分身 Agent 记忆协同系统 - 事件系统

事件驱动架构，支持：
- 系统事件定义（记忆写入、任务完成、回流触发等）
- 事件订阅/发布
- 异步事件处理
- 事件优先级队列
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from enum import Enum
from typing import List, Dict, Any, Optional, Callable, Awaitable
from dataclasses import dataclass, field
import uuid

logger = logging.getLogger("shadowclone.events")


class EventType(str, Enum):
    """系统事件类型"""
    # 记忆事件
    MEMORY_WRITTEN = "memory_written"
    MEMORY_UPDATED = "memory_updated"
    MEMORY_DELETED = "memory_deleted"
    MEMORY_SEARCHED = "memory_searched"
    
    # 回流事件
    REFLOW_TRIGGERED = "reflow_triggered"
    REFLOW_COMPLETED = "reflow_completed"
    REFLOW_FAILED = "reflow_failed"
    REFLOW_SKIPPED = "reflow_skipped"
    
    # 任务事件
    TASK_STARTED = "task_started"
    TASK_COMPLETED = "task_completed"
    TASK_FAILED = "task_failed"
    
    # 系统事件
    SYSTEM_STARTUP = "system_startup"
    SYSTEM_SHUTDOWN = "system_shutdown"
    SYSTEM_HEALTH_CHECK = "system_health_check"
    
    # 适配器事件
    ADAPTER_CONNECTED = "adapter_connected"
    ADAPTER_DISCONNECTED = "adapter_disconnected"
    ADAPTER_ERROR = "adapter_error"


class EventPriority(int, Enum):
    """事件优先级"""
    CRITICAL = 1    # 关键事件，立即处理
    HIGH = 2        # 高优先级
    NORMAL = 3      # 普通优先级
    LOW = 4         # 低优先级，批量处理
    BACKGROUND = 5  # 后台处理


@dataclass
class Event:
    """事件对象"""
    id: str
    event_type: EventType
    timestamp: datetime
    source: str
    payload: Dict[str, Any]
    priority: EventPriority = EventPriority.NORMAL
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
            "payload": self.payload,
            "priority": self.priority.value,
            "metadata": self.metadata,
        }
    
    @classmethod
    def create(
        cls,
        event_type: EventType,
        source: str,
        payload: Dict[str, Any],
        priority: EventPriority = EventPriority.NORMAL,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "Event":
        """创建事件"""
        return cls(
            id=str(uuid.uuid4()),
            event_type=event_type,
            timestamp=datetime.now(timezone.utc),
            source=source,
            payload=payload,
            priority=priority,
            metadata=metadata or {},
        )


@dataclass
class EventHandler:
    """事件处理器"""
    id: str
    event_type: EventType
    handler: Callable[[Event], Awaitable[None]]
    priority: EventPriority = EventPriority.NORMAL
    enabled: bool = True
    max_retries: int = 3
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type.value,
            "priority": self.priority.value,
            "enabled": self.enabled,
            "max_retries": self.max_retries,
        }


class EventQueue:
    """事件优先级队列"""
    
    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self._queues: Dict[EventPriority, asyncio.Queue] = {
            priority: asyncio.Queue(maxsize=max_size // 5)
            for priority in EventPriority
        }
        self._total_size = 0
    
    async def put(self, event: Event):
        """放入事件"""
        await self._queues[event.priority].put(event)
        self._total_size += 1
    
    async def get(self) -> Optional[Event]:
        """获取事件（按优先级）"""
        # 按优先级顺序检查队列
        for priority in EventPriority:
            try:
                event = self._queues[priority].get_nowait()
                self._total_size -= 1
                return event
            except asyncio.QueueEmpty:
                continue
        
        return None
    
    async def get_blocking(self, timeout: float = 1.0) -> Optional[Event]:
        """阻塞获取事件"""
        # 按优先级顺序尝试获取
        for priority in EventPriority:
            try:
                event = await asyncio.wait_for(
                    self._queues[priority].get(),
                    timeout=timeout,
                )
                self._total_size -= 1
                return event
            except asyncio.TimeoutError:
                continue
        
        return None
    
    def size(self) -> int:
        """队列总大小"""
        return self._total_size
    
    def size_by_priority(self) -> Dict[EventPriority, int]:
        """各优先级队列大小"""
        return {
            priority: q.qsize()
            for priority, q in self._queues.items()
        }
    
    def is_empty(self) -> bool:
        """是否为空"""
        return self._total_size == 0
    
    def clear(self):
        """清空队列"""
        for q in self._queues.values():
            while not q.empty():
                try:
                    q.get_nowait()
                except:
                    break
        self._total_size = 0


class EventBus:
    """事件总线"""
    
    def __init__(self):
        self._handlers: Dict[EventType, List[EventHandler]] = {}
        self._queue = EventQueue()
        self._running = False
        self._processor_task: Optional[asyncio.Task] = None
        self._stats = {
            "events_published": 0,
            "events_processed": 0,
            "events_failed": 0,
            "handler_executions": 0,
        }
        self._lock = asyncio.Lock()
    
    def subscribe(
        self,
        event_type: EventType,
        handler: Callable[[Event], Awaitable[None]],
        priority: EventPriority = EventPriority.NORMAL,
        handler_id: Optional[str] = None,
    ) -> str:
        """
        订阅事件
        
        Args:
            event_type: 事件类型
            handler: 处理函数
            priority: 处理器优先级
            handler_id: 处理器 ID
        
        Returns:
            处理器 ID
        """
        if handler_id is None:
            handler_id = str(uuid.uuid4())[:8]
        
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        
        self._handlers[event_type].append(
            EventHandler(
                id=handler_id,
                event_type=event_type,
                handler=handler,
                priority=priority,
            )
        )
        
        logger.info(f"Event handler subscribed: {event_type.value} -> {handler_id}")
        return handler_id
    
    def unsubscribe(self, event_type: EventType, handler_id: str) -> bool:
        """取消订阅"""
        if event_type not in self._handlers:
            return False
        
        original_count = len(self._handlers[event_type])
        self._handlers[event_type] = [
            h for h in self._handlers[event_type] if h.id != handler_id
        ]
        
        return len(self._handlers[event_type]) < original_count
    
    def enable_handler(self, event_type: EventType, handler_id: str) -> bool:
        """启用处理器"""
        if event_type not in self._handlers:
            return False
        
        for handler in self._handlers[event_type]:
            if handler.id == handler_id:
                handler.enabled = True
                return True
        return False
    
    def disable_handler(self, event_type: EventType, handler_id: str) -> bool:
        """禁用处理器"""
        if event_type not in self._handlers:
            return False
        
        for handler in self._handlers[event_type]:
            if handler.id == handler_id:
                handler.enabled = False
                return True
        return False
    
    async def publish(self, event: Event):
        """发布事件"""
        await self._queue.put(event)
        self._stats["events_published"] += 1
        
        logger.debug(f"Event published: {event.event_type.value} (id={event.id})")
    
    async def publish_sync(
        self,
        event_type: EventType,
        source: str,
        payload: Dict[str, Any],
        priority: EventPriority = EventPriority.NORMAL,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """同步发布事件（便捷方法）"""
        event = Event.create(
            event_type=event_type,
            source=source,
            payload=payload,
            priority=priority,
            metadata=metadata,
        )
        await self.publish(event)
        return event
    
    async def _process_event(self, event: Event):
        """处理单个事件"""
        handlers = self._handlers.get(event.event_type, [])
        
        for handler in handlers:
            if not handler.enabled:
                continue
            
            try:
                await handler.handler(event)
                self._stats["handler_executions"] += 1
                
            except Exception as e:
                logger.error(
                    f"Event handler error: {handler.id} for {event.event_type.value}: {e}"
                )
                self._stats["events_failed"] += 1
    
    async def _processor_loop(self):
        """事件处理循环"""
        while self._running:
            try:
                event = await self._queue.get_blocking(timeout=0.5)
                
                if event:
                    self._stats["events_processed"] += 1
                    await self._process_event(event)
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Event processor error: {e}")
    
    def start(self):
        """启动事件总线"""
        if self._running:
            return
        
        self._running = True
        self._processor_task = asyncio.create_task(self._processor_loop())
        
        # 确保任务被调度
        asyncio.get_event_loop().call_later(0.01, lambda: None)
        
        logger.info("Event bus started")
    
    def stop(self):
        """停止事件总线"""
        if not self._running:
            return
        
        self._running = False
        
        if self._processor_task:
            self._processor_task.cancel()
            try:
                asyncio.get_event_loop().run_until_complete(self._processor_task)
            except:
                pass
        
        self._queue.clear()
        
        logger.info("Event bus stopped")
    
    def get_handlers(self, event_type: Optional[EventType] = None) -> Dict[EventType, List[Dict[str, Any]]]:
        """获取处理器列表"""
        if event_type:
            handlers = self._handlers.get(event_type, [])
            return {event_type: [h.to_dict() for h in handlers]}
        
        return {
            et: [h.to_dict() for h in hs]
            for et, hs in self._handlers.items()
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            **self._stats,
            "queue_size": self._queue.size(),
            "queue_by_priority": {
                k.value: v for k, v in self._queue.size_by_priority().items()
            },
            "running": self._running,
        }
    
    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._running


# ============================================================
# 预定义事件处理器
# ============================================================

async def default_reflow_trigger_handler(event: Event):
    """默认回流触发处理器"""
    if event.event_type == EventType.TASK_COMPLETED:
        # 任务完成时触发回流
        payload = event.payload
        logger.info(
            f"Task completed: {payload.get('task_id')}, "
            f"triggering reflow for agent: {payload.get('source_agent')}"
        )
        # 这里可以触发回流引擎
        # await reflow_engine.run(trigger=RefluxTrigger.TASK_COMPLETE)


async def default_memory_written_handler(event: Event):
    """默认记忆写入处理器"""
    if event.event_type == EventType.MEMORY_WRITTEN:
        payload = event.payload
        confidence = payload.get("confidence", 0.0)
        
        # 高置信度记忆可能触发立即回流
        if confidence >= 0.95:
            logger.info(
                f"High confidence memory written: {payload.get('entry_id')}, "
                f"confidence={confidence}, triggering immediate reflow"
            )
