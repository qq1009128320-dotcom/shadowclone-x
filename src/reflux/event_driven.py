"""
影分身 Agent 记忆协同系统 - 事件驱动回流集成

将事件系统与回流模块集成，实现：
- 任务完成自动触发回流
- 高置信度记忆立即回流
- 回流事件通知
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from ..events import (
    EventBus, Event, EventType, EventPriority,
    default_reflow_trigger_handler, default_memory_written_handler,
)
from .models import RefluxTrigger, RefluxStatus
from .engine import RefluxEngine, RefluxResult
from .priority_queue import (
    ReflowPriorityQueue, ReflowScheduler, ReflowTask, ReflowPriority,
    ReflowTaskStatus,
)

logger = logging.getLogger("shadowclone.reflux.events")


class EventDrivenReflux:
    """事件驱动回流"""
    
    def __init__(
        self,
        engine: RefluxEngine,
        event_bus: EventBus,
        priority_queue: Optional[ReflowPriorityQueue] = None,
    ):
        self.engine = engine
        self.event_bus = event_bus
        self.priority_queue = priority_queue or ReflowPriorityQueue()
        
        self._handlers: Dict[str, str] = {}
        self._running = False
    
    def setup_event_handlers(self):
        """设置事件处理器"""
        # 任务完成触发回流
        handler_id = self.event_bus.subscribe(
            event_type=EventType.TASK_COMPLETED,
            handler=self._on_task_completed,
            priority=EventPriority.HIGH,
        )
        self._handlers["task_completed"] = handler_id
        
        # 高置信度记忆写入触发立即回流
        handler_id = self.event_bus.subscribe(
            event_type=EventType.MEMORY_WRITTEN,
            handler=self._on_memory_written,
            priority=EventPriority.HIGH,
        )
        self._handlers["memory_written"] = handler_id
        
        # 回流完成事件
        handler_id = self.event_bus.subscribe(
            event_type=EventType.REFLOW_COMPLETED,
            handler=self._on_reflow_completed,
            priority=EventPriority.NORMAL,
        )
        self._handlers["reflow_completed"] = handler_id
        
        logger.info("Event-driven reflux handlers setup complete")
    
    async def _on_task_completed(self, event: Event):
        """任务完成事件处理"""
        payload = event.payload
        
        logger.info(
            f"Task completed event: task_id={payload.get('task_id')}, "
            f"agent={payload.get('source_agent')}"
        )
        
        # 触发回流
        result = await self.engine.run(trigger=RefluxTrigger.TASK_COMPLETE)
        
        # 发布回流完成事件
        await self.event_bus.publish(
            Event.create(
                event_type=EventType.REFLOW_COMPLETED,
                source="event-driven-reflux",
                payload={
                    "trigger": "task_complete",
                    "entries_processed": result.entries_processed,
                    "entries_refluxed": result.entries_refluxed,
                    "success": result.success,
                },
                priority=EventPriority.NORMAL,
            )
        )
    
    async def _on_memory_written(self, event: Event):
        """记忆写入事件处理"""
        payload = event.payload
        confidence = payload.get("confidence", 0.0)
        
        # 高置信度记忆立即回流
        if confidence >= 0.95:
            logger.info(
                f"High confidence memory written: {payload.get('entry_id')}, "
                f"confidence={confidence:.2f}, triggering immediate reflow"
            )
            
            # 创建优先级回流任务
            task = ReflowTask.create(
                source_entry_id=payload.get("entry_id", ""),
                source_layer=payload.get("layer", "l2"),
                target_layer=payload.get("target_layer", "l1"),
                content=payload.get("content", ""),
                domain=payload.get("domain", ""),
                namespace=payload.get("namespace", ""),
                source_agent=payload.get("source_agent", ""),
                confidence=confidence,
                priority=ReflowPriority.HIGH,
            )
            
            await self.priority_queue.enqueue(task)
            
            # 发布回流触发事件
            await self.event_bus.publish(
                Event.create(
                    event_type=EventType.REFLOW_TRIGGERED,
                    source="event-driven-reflux",
                    payload={
                        "trigger": "high_confidence",
                        "entry_id": payload.get("entry_id"),
                        "confidence": confidence,
                        "task_id": task.id,
                    },
                    priority=EventPriority.HIGH,
                )
            )
    
    async def _on_reflow_completed(self, event: Event):
        """回流完成事件处理"""
        payload = event.payload
        
        logger.info(
            f"Reflux completed: {payload.get('entries_refluxed')} entries refluxed"
        )
        
        # 可以添加额外的处理逻辑，如：
        # - 更新统计
        # - 通知外部系统
        # - 触发下游流程
    
    def start(self):
        """启动事件驱动回流"""
        if self._running:
            return
        
        self._running = True
        
        # 启动事件总线
        self.event_bus.start()
        
        logger.info("Event-driven reflux started")
    
    def stop(self):
        """停止事件驱动回流"""
        if not self._running:
            return
        
        self._running = False
        
        # 取消所有处理器订阅
        for event_type in list(self._handlers.keys()):
            # 这里需要反向查找 event_type
            pass
        
        # 停止事件总线
        self.event_bus.stop()
        
        logger.info("Event-driven reflux stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        return {
            "running": self._running,
            "handlers": self._handlers,
            "queue_stats": self.priority_queue.get_stats(),
        }


def create_event_driven_reflux(
    engine: RefluxEngine,
    event_bus: EventBus,
) -> EventDrivenReflux:
    """
    创建事件驱动回流实例
    
    Args:
        engine: 回流引擎
        event_bus: 事件总线
    
    Returns:
        EventDrivenReflux 实例
    """
    edr = EventDrivenReflux(engine=engine, event_bus=event_bus)
    edr.setup_event_handlers()
    return edr
