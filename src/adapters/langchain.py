"""
影分身Agent记忆协同系统 - LangChain 适配器

适配 LangChain 框架的记忆协议。
LangChain 使用 LangChain Expression Language (LCEL) 和 Memory 模块。

协议特性：
- LangChain Memory (ConversationBuffer, ConversationBufferWindow, etc.)
- LangChain Chat Models (ChatOpenAI, ChatAnthropic, etc.)
- LangChain Agents (ReAct, Plan-and-Execute)
- LangChain Chains (LLMChain, RetrievalQA, etc.)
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
class LangChainMemoryType:
    """LangChain 内存类型"""
    MEMORY_TYPES = [
        "ConversationBuffer",
        "ConversationBufferWindow",
        "ConversationSummaryBufferMemory",
        "VectorStoreRetrieverMemory",
        "ZepMemory",
        "EntityMemory",
        "ChatMessageHistory",
    ]


@dataclass
class LangChainMessage(MemoryMessage):
    """LangChain 特定消息格式"""
    additional_kwargs: Dict[str, Any] = field(default_factory=dict)
    
    def to_langchain(self) -> Dict[str, Any]:
        """转换为 LangChain 消息格式"""
        base = {
            "content": self.content,
            "additional_kwargs": self.additional_kwargs,
        }
        if self.role == "user":
            from langchain_core.messages import HumanMessage
            return HumanMessage(**base)
        elif self.role == "assistant":
            from langchain_core.messages import AIMessage
            return AIMessage(**base)
        elif self.role == "system":
            from langchain_core.messages import SystemMessage
            return SystemMessage(**base)
        elif self.role == "tool":
            from langchain_core.messages import ToolMessage
            return ToolMessage(**base)
        return base
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["additional_kwargs"] = self.additional_kwargs
        return base


class LangChainAdapter(AdapterBase):
    """LangChain 适配器"""
    
    DEFAULT_MEMORY_TYPE = "ConversationBufferWindow"
    DEFAULT_K = 5  # 默认保留最近5条消息
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._memory = None
        self._llm = None
        self._chain = None
        self._memory_type = config.metadata.get("memory_type", self.DEFAULT_MEMORY_TYPE)
        self._memory_k = config.metadata.get("memory_k", self.DEFAULT_K)
        self._chat_history: List[Dict[str, Any]] = []
    
    async def connect(self) -> AdapterResponse:
        """
        连接 LangChain
        
        初始化 LangChain 内存和链。
        """
        try:
            # 尝试导入 langchain 库
            try:
                from langchain_core.memory import BaseMemory
                from langchain_core.chat_history import BaseChatMessageHistory
                from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
                from langchain_core.language_models import BaseLanguageModel
                
                # 获取内存类型
                memory_type = self._memory_type
                
                if memory_type == "ConversationBuffer":
                    from langchain_core.memory import ConversationBufferMemory
                    self._memory = ConversationBufferMemory(
                        return_messages=True,
                        input_key="input",
                        output_key="output",
                    )
                elif memory_type == "ConversationBufferWindow":
                    from langchain_core.memory import ConversationBufferWindowMemory
                    self._memory = ConversationBufferWindowMemory(
                        return_messages=True,
                        k=self._memory_k,
                        input_key="input",
                        output_key="output",
                    )
                elif memory_type == "ConversationSummaryBufferMemory":
                    from langchain_core.memory import ConversationSummaryBufferMemory
                    self._memory = ConversationSummaryBufferMemory(
                        return_messages=True,
                        max_token_limit=self._memory_k * 100,  # 估算token数
                        input_key="input",
                        output_key="output",
                    )
                else:
                    # 默认使用 ConversationBufferWindow
                    from langchain_core.memory import ConversationBufferWindowMemory
                    self._memory = ConversationBufferWindowMemory(
                        return_messages=True,
                        k=self._memory_k,
                        input_key="input",
                        output_key="output",
                    )
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = f"langchain-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                return AdapterResponse.ok({
                    "memory_type": memory_type,
                    "memory_k": self._memory_k,
                    "connection_id": self._connection_id,
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "langchain library not installed. Run: pip install langchain-core"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 LangChain 连接"""
        try:
            if self._memory:
                self._memory.clear()
            self._chat_history.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 LangChain"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 转换为 LangChain 消息
            lc_msg = LangChainMessage(
                message_id=message.message_id,
                content=message.content,
                role=message.role,
                timestamp=message.timestamp,
                metadata=message.metadata,
            )
            
            # 保存到内存
            if self._memory:
                if message.role == "user":
                    self._memory.chat_memory.add_user_message(message.content)
                elif message.role == "assistant":
                    self._memory.chat_memory.add_ai_message(message.content)
            
            # 记录到历史
            self._chat_history.append({
                "role": message.role,
                "content": message.content,
                "timestamp": message.timestamp.isoformat(),
            })
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "saved",
                "message_id": message.message_id,
                "memory_type": self._memory_type,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 LangChain 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从内存获取历史消息
            if self._memory:
                messages = self._memory.chat_memory.messages
                
                for msg in messages:
                    # 转换为 MemoryMessage
                    role = "user" if msg.type == "human" else "assistant" if msg.type == "ai" else "system"
                    yield MemoryMessage(
                        message_id="",
                        content=msg.content,
                        role=role,
                        timestamp=datetime.now(timezone.utc),
                        metadata={"langchain_type": msg.type},
                    )
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 从内存获取消息
            messages = []
            if self._memory:
                for msg in self._memory.chat_memory.messages:
                    role = "user" if msg.type == "human" else "assistant" if msg.type == "ai" else "system"
                    messages.append(MemoryMessage(
                        message_id="",
                        content=msg.content,
                        role=role,
                        timestamp=datetime.now(timezone.utc),
                    ))
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "memory_type": self._memory_type,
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
            # 清空现有内存
            if self._memory:
                self._memory.clear()
            
            # 添加新消息到内存
            for msg in context.messages:
                if msg.role == "user":
                    self._memory.chat_memory.add_user_message(msg.content)
                elif msg.role == "assistant":
                    self._memory.chat_memory.add_ai_message(msg.content)
            
            # 更新配置
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def get_memory(self):
        """获取 LangChain 内存对象"""
        return self._memory
    
    def get_chat_history(self) -> List[Dict[str, Any]]:
        """获取聊天历史"""
        return self._chat_history.copy()
    
    def clear_memory(self):
        """清空内存"""
        if self._memory:
            self._memory.clear()
        self._chat_history.clear()


def create_langchain_adapter(
    memory_type: str = "ConversationBufferWindow",
    memory_k: int = 5,
    **kwargs,
) -> LangChainAdapter:
    """
    创建 LangChain 适配器实例
    
    Args:
        memory_type: 内存类型
        memory_k: 保留的消息数量
        **kwargs: 额外配置
    
    Returns:
        LangChainAdapter
    """
    config = AdapterConfig(
        adapter_name="langchain",
        metadata={
            "memory_type": memory_type,
            "memory_k": memory_k,
            **kwargs,
        },
    )
    return LangChainAdapter(config)
