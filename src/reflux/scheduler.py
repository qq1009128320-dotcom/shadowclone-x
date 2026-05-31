"""
影分身 Agent 记忆协同系统 - 回流调度器

负责定时触发回流操作：
- 支持 cron 表达式调度
- 支持固定间隔调度
- 支持手动触发
- 支持事件触发（任务完成）

调度模式：
1. 定时调度：每天/每周执行一次
2. 事件驱动：任务完成时自动触发
3. 混合模式：定时 + 事件触发
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Callable, Dict, Any
from dataclasses import dataclass, field
from enum import Enum
import threading
import time

from .models import RefluxTrigger, RefluxStatus
from .engine import RefluxEngine, RefluxResult

logger = logging.getLogger("shadowclone.reflux")


class ScheduleType(str, Enum):
    """调度类型"""
    CRON = "cron"           # cron 表达式
    INTERVAL = "interval"   # 固定间隔
    EVENT = "event"         # 事件触发
    MANUAL = "manual"       # 手动触发


@dataclass
class ScheduleConfig:
    """调度配置"""
    schedule_type: ScheduleType
    expression: Optional[str] = None  # cron 表达式或间隔秒数
    enabled: bool = True
    description: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "schedule_type": self.schedule_type.value,
            "expression": self.expression,
            "enabled": self.enabled,
            "description": self.description,
        }


@dataclass
class ScheduleTask:
    """调度任务"""
    id: str
    config: ScheduleConfig
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    run_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    last_result: Optional[RefluxResult] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "config": self.config.to_dict(),
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "next_run": self.next_run.isoformat() if self.next_run else None,
            "run_count": self.run_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
        }


class RefluxScheduler:
    """回流调度器"""
    
    def __init__(self, engine: RefluxEngine):
        self.engine = engine
        self._tasks: Dict[str, ScheduleTask] = {}
        self._running = False
        self._tasks_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._event_handlers: Dict[str, List[Callable]] = {}
        self._lock = threading.Lock()
        
        # 默认任务
        self._setup_default_tasks()
    
    def _setup_default_tasks(self):
        """设置默认调度任务"""
        # 每小时检查一次
        self.add_task(
            ScheduleConfig(
                schedule_type=ScheduleType.INTERVAL,
                expression="3600",  # 1 小时
                enabled=True,
                description="每小时自动回流检查",
            ),
            task_id="hourly_check",
        )
        
        # 每天凌晨执行完整回流
        self.add_task(
            ScheduleConfig(
                schedule_type=ScheduleType.CRON,
                expression="0 2 * * *",  # 凌晨 2 点
                enabled=True,
                description="每天凌晨 2 点完整回流",
            ),
            task_id="daily_full_reflux",
        )
    
    def add_task(self, config: ScheduleConfig, task_id: Optional[str] = None) -> str:
        """
        添加调度任务
        
        Args:
            config: 调度配置
            task_id: 任务 ID（可选）
        
        Returns:
            任务 ID
        """
        if task_id is None:
            task_id = f"task_{len(self._tasks) + 1}"
        
        task = ScheduleTask(
            id=task_id,
            config=config,
        )
        
        # 计算下次运行时间
        task.next_run = self._calculate_next_run(config)
        
        with self._lock:
            self._tasks[task_id] = task
        
        logger.info(f"Added reflux schedule task: {task_id}")
        return task_id
    
    def remove_task(self, task_id: str) -> bool:
        """移除调度任务"""
        with self._lock:
            if task_id in self._tasks:
                del self._tasks[task_id]
                return True
        return False
    
    def get_task(self, task_id: str) -> Optional[ScheduleTask]:
        """获取任务"""
        return self._tasks.get(task_id)
    
    def list_tasks(self, enabled_only: bool = False) -> List[ScheduleTask]:
        """列出所有任务"""
        with self._lock:
            tasks = list(self._tasks.values())
        
        if enabled_only:
            tasks = [t for t in tasks if t.config.enabled]
        
        # 按下次运行时间排序
        tasks.sort(key=lambda t: t.next_run or datetime.max.replace(tzinfo=timezone.utc))
        
        return tasks
    
    def enable_task(self, task_id: str) -> bool:
        """启用任务"""
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id].config.enabled = True
                self._tasks[task_id].next_run = self._calculate_next_run(
                    self._tasks[task_id].config
                )
                return True
        return False
    
    def disable_task(self, task_id: str) -> bool:
        """禁用任务"""
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id].config.enabled = False
                return True
        return False
    
    def _calculate_next_run(self, config: ScheduleConfig) -> Optional[datetime]:
        """计算下次运行时间"""
        now = datetime.now(timezone.utc)
        
        if config.schedule_type == ScheduleType.INTERVAL:
            if config.expression:
                interval_seconds = int(config.expression)
                return now + timedelta(seconds=interval_seconds)
        
        elif config.schedule_type == ScheduleType.CRON:
            # 简化 cron 解析（仅支持基本格式）
            # 完整实现需要使用 croniter 库
            if config.expression:
                # 解析 cron 表达式
                parts = config.expression.split()
                if len(parts) == 5:
                    minute, hour, day, month, weekday = parts
                    
                    # 找到下一个匹配的时间
                    next_time = self._next_cron_time(now, minute, hour, day, month, weekday)
                    if next_time:
                        return next_time
        
        return None
    
    def _next_cron_time(
        self,
        now: datetime,
        minute: str,
        hour: str,
        day: str,
        month: str,
        weekday: str,
    ) -> Optional[datetime]:
        """计算下一个 cron 时间（简化版）"""
        # 仅支持简单格式，不支持复杂表达式
        try:
            if minute == "*" and hour == "*" and day == "*" and month == "*" and weekday == "*":
                # 每分钟
                return now + timedelta(minutes=1)
            
            # 仅支持固定时间
            if minute.isdigit() and hour.isdigit():
                target_hour = int(hour)
                target_minute = int(minute)
                
                # 找到今天的目标时间
                target = now.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
                
                if target <= now:
                    # 已过，取明天
                    target += timedelta(days=1)
                
                return target
                
        except (ValueError, IndexError):
            pass
        
        return None
    
    async def run_task(self, task_id: str) -> Optional[RefluxResult]:
        """
        运行指定任务
        
        Args:
            task_id: 任务 ID
        
        Returns:
            执行结果
        """
        task = self.get_task(task_id)
        if not task or not task.config.enabled:
            return None
        
        logger.info(f"Running reflux task: {task_id}")
        
        # 执行回流
        result = await self.engine.run(trigger=RefluxTrigger.SCHEDULED)
        
        # 更新任务状态
        with self._lock:
            task.last_run = datetime.now(timezone.utc)
            task.run_count += 1
            task.last_result = result
            
            if result.success:
                task.success_count += 1
            else:
                task.failure_count += 1
            
            # 计算下次运行时间
            task.next_run = self._calculate_next_run(task.config)
        
        return result
    
    async def run_all_enabled(self) -> Dict[str, RefluxResult]:
        """运行所有启用的任务"""
        results = {}
        
        for task in self.list_tasks(enabled_only=True):
            result = await self.run_task(task.id)
            if result:
                results[task.id] = result
        
        return results
    
    def start(self):
        """启动调度器（后台线程）"""
        if self._running:
            return
        
        self._running = True
        self._stop_event.clear()
        
        def _run_loop():
            """调度循环"""
            while not self._stop_event.is_set():
                try:
                    # 检查需要运行的任务
                    now = datetime.now(timezone.utc)
                    
                    for task in self.list_tasks(enabled_only=True):
                        if task.next_run and task.next_run <= now:
                            # 运行任务（在事件循环中）
                            asyncio.run(self.run_task(task.id))
                    
                    # 等待 60 秒
                    self._stop_event.wait(60)
                    
                except Exception as e:
                    logger.error(f"Scheduler loop error: {e}")
                    self._stop_event.wait(60)
        
        self._tasks_thread = threading.Thread(target=_run_loop, daemon=True)
        self._tasks_thread.start()
        
        logger.info("Reflux scheduler started")
    
    def stop(self):
        """停止调度器"""
        if not self._running:
            return
        
        self._stop_event.set()
        
        if self._tasks_thread:
            self._tasks_thread.join(timeout=5)
        
        self._running = False
        logger.info("Reflux scheduler stopped")
    
    def register_event_handler(self, event_type: str, handler: Callable):
        """
        注册事件处理器
        
        Args:
            event_type: 事件类型（如 task_complete）
            handler: 处理函数
        """
        if event_type not in self._event_handlers:
            self._event_handlers[event_type] = []
        self._event_handlers[event_type].append(handler)
    
    async def trigger_event(self, event_type: str, **kwargs):
        """
        触发事件
        
        Args:
            event_type: 事件类型
            **kwargs: 事件参数
        """
        handlers = self._event_handlers.get(event_type, [])
        
        for handler in handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(**kwargs)
                else:
                    handler(**kwargs)
            except Exception as e:
                logger.error(f"Event handler error for {event_type}: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        tasks = self.list_tasks()
        
        return {
            "total_tasks": len(tasks),
            "enabled_tasks": sum(1 for t in tasks if t.config.enabled),
            "disabled_tasks": sum(1 for t in tasks if not t.config.enabled),
            "total_runs": sum(t.run_count for t in tasks),
            "total_success": sum(t.success_count for t in tasks),
            "total_failure": sum(t.failure_count for t in tasks),
            "tasks": [t.to_dict() for t in tasks],
        }
    
    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._running
