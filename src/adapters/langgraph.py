"""
影分身Agent记忆协同系统 - LangGraph 适配器

适配 LangGraph 框架的记忆协议。
LangGraph 使用 StateGraph 和 Checkpointer 进行有状态的多Agent工作流。

协议特性：
- LangGraph StateGraph (状态图)
- LangGraph Checkpointer (检查点/持久化)
- LangGraph Threads (线程/会话)
- 状态管理 (State Management)
- 条件边 (Conditional Edges)
"""

import json
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass, field

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)


@dataclass
class LangGraphState:
    """LangGraph 状态"""
    values: Dict[str, Any]
    next: Optional[str] = None


@dataclass
class LangGraphThread:
    """LangGraph 线程"""
    thread_id: str
    created_at: datetime
    state: LangGraphState
    messages: List[MemoryMessage] = field(default_factory=list)


class LangGraphAdapter(AdapterBase):
    """LangGraph 适配器"""
    
    DEFAULT_CHECKPOINTER = "MemorySaver"  # In-memory checkpointer
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._graph = None
        self._checkpointer = None
        self._threads: Dict[str, LangGraphThread] = {}
        self._current_thread_id: Optional[str] = None
        self._state_schema: Dict[str, Any] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 LangGraph
        
        初始化 LangGraph 状态图和检查点。
        """
        try:
            # 尝试导入 langgraph 库
            try:
                from langgraph.graph import StateGraph, END
                from langgraph.checkpoint.memory import MemorySaver
                
                # 定义状态结构
                class AgentState(Dict):
                    pass
                
                # 创建检查点
                self._checkpointer = MemorySaver()
                
                # 创建状态图
                self._graph = StateGraph(AgentState)
                
                # 添加起始节点
                self._graph.set_entry_point("start")
                self._graph.add_node("start", lambda state: state)
                self._graph.add_edge("start", END)
                
                # 编译图
                self._graph = self._graph.compile(checkpointer=self._checkpointer)
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = f"langgraph-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                return AdapterResponse.ok({
                    "checkpointer": self.DEFAULT_CHECKPOINTER,
                    "connection_id": self._connection_id,
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "langgraph library not installed. Run: pip install langgraph"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 LangGraph 连接"""
        try:
            self._threads.clear()
            self._current_thread_id = None
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 LangGraph"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 获取或创建线程
            thread_id = self._current_thread_id or self.config.metadata.get("thread_id")
            if not thread_id:
                import uuid
                thread_id = str(uuid.uuid4())
                self._create_thread(thread_id)
            
            self._current_thread_id = thread_id
            
            # 更新状态
            if thread_id in self._threads:
                thread = self._threads[thread_id]
                thread.messages.append(message)
                thread.state.values["messages"] = [
                    {"role": m.role, "content": m.content}
                    for m in thread.messages
                ]
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "saved",
                "message_id": message.message_id,
                "thread_id": thread_id,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 LangGraph 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从当前线程获取消息
            if self._current_thread_id and self._current_thread_id in self._threads:
                thread = self._threads[self._current_thread_id]
                for msg in thread.messages:
                    yield msg
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            thread_id = context_id
            messages = []
            state_values = {}
            
            if thread_id in self._threads:
                thread = self._threads[thread_id]
                messages = thread.messages.copy()
                state_values = thread.state.values.copy()
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "thread_id": thread_id,
                    "state": state_values,
                    "total_messages": len(messages),
                },
            )
            
            return AdapterResponse.ok(context.to_dict())
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Get context error: {str(e)}")
    
    async def update_context(self, context: MemoryContext) -> AdapterResponse:
        """更新记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            thread_id = context.context_id
            
            # 创建或更新线程
            if thread_id not in self._threads:
                self._create_thread(thread_id)
            
            thread = self._threads[thread_id]
            thread.messages = context.messages.copy()
            thread.state.values["messages"] = [
                {"role": m.role, "content": m.content}
                for m in context.messages
            ]
            
            # 更新配置
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "thread_id": thread_id,
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def _create_thread(self, thread_id: str):
        """创建新线程"""
        from langgraph.checkpoint.memory import MemorySaver
        
        self._threads[thread_id] = LangGraphThread(
            thread_id=thread_id,
            created_at=datetime.now(timezone.utc),
            state=LangGraphState(values={"messages": []}),
        )
    
    def create_thread(self, thread_id: Optional[str] = None) -> AdapterResponse:
        """创建新线程"""
        import uuid
        
        tid = thread_id or str(uuid.uuid4())
        self._create_thread(tid)
        
        return AdapterResponse.ok({"thread_id": tid, "status": "created"})
    
    def list_threads(self) -> List[Dict[str, Any]]:
        """列出所有线程"""
        return [
            {
                "thread_id": t.thread_id,
                "created_at": t.created_at.isoformat(),
                "message_count": len(t.messages),
            }
            for t in self._threads.values()
        ]
    
    def get_state(self, thread_id: str) -> AdapterResponse:
        """获取线程状态"""
        if thread_id not in self._threads:
            return AdapterResponse.error("Thread not found")
        
        thread = self._threads[thread_id]
        return AdapterResponse.ok({
            "thread_id": thread_id,
            "state": thread.state.values,
        })
    
    def delete_thread(self, thread_id: str) -> AdapterResponse:
        """删除线程"""
        if thread_id in self._threads:
            del self._threads[thread_id]
            return AdapterResponse.ok({"status": "deleted", "thread_id": thread_id})
        return AdapterResponse.error("Thread not found")


def create_langgraph_adapter(
    checkpointer: str = "MemorySaver",
    **kwargs,
) -> LangGraphAdapter:
    """
    创建 LangGraph 适配器实例
    
    Args:
        checkpointer: 检查点类型
        **kwargs: 额外配置
    
    Returns:
        LangGraphAdapter
    """
    config = AdapterConfig(
        adapter_name="langgraph",
        metadata={
            "checkpointer": checkpointer,
            **kwargs,
        },
    )
    return LangGraphAdapter(config)
