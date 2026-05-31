"""
影分身Agent记忆协同系统 - OpenAI API 适配器

适配 OpenAI 平台的记忆协议。
支持 ChatGPT API 和 Assistants API。

协议特性：
- REST API (Chat Completions)
- Assistants API (线程/消息/运行)
- 工具调用（function calling）
- 流式响应（streaming）
- 向量存储（Vector Store）
"""

import json
import os
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass, field
import hashlib

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)


@dataclass
class OpenAITool:
    """OpenAI 工具定义"""
    name: str
    description: str
    parameters: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class OpenAIToolCall:
    """OpenAI 工具调用"""
    tool_call_id: str
    name: str
    arguments: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.tool_call_id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments),
            },
        }


@dataclass
class OpenAIMessage(MemoryMessage):
    """OpenAI 特定消息格式"""
    tool_calls: Optional[List[OpenAIToolCall]] = None
    tool_call_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = {
            "role": self.role,
            "content": self.content,
        }
        
        if self.tool_calls:
            base["tool_calls"] = [tc.to_dict() for tc in self.tool_calls]
        
        if self.tool_call_id:
            base["tool_call_id"] = self.tool_call_id
        
        return base
    
    @classmethod
    def from_openai(cls, data: Dict[str, Any]) -> "OpenAIMessage":
        """从 OpenAI 响应创建消息"""
        tool_calls = None
        if "tool_calls" in data:
            tool_calls = [
                OpenAIToolCall(
                    tool_call_id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=json.loads(tc["function"]["arguments"]),
                )
                for tc in data["tool_calls"]
            ]
        
        return cls(
            message_id=data.get("id", ""),
            content=data.get("content", ""),
            role=data.get("role", "user"),
            timestamp=datetime.now(timezone.utc),
            tool_calls=tool_calls,
            tool_call_id=data.get("tool_call_id"),
        )


class OpenAIAdapter(AdapterBase):
    """OpenAI API 适配器"""
    
    # OpenAI API 默认配置
    DEFAULT_MODEL = "gpt-4o"
    DEFAULT_API_BASE = "https://api.openai.com/v1"
    
    # 支持的模型
    SUPPORTED_MODELS = [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo",
        "gpt-4",
        "gpt-3.5-turbo",
    ]
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._client = None
        self._conversation_history: List[Dict[str, Any]] = []
        self._tool_definitions: List[OpenAITool] = []
        self._assistant_id: Optional[str] = None
        self._thread_id: Optional[str] = None
    
    async def connect(self) -> AdapterResponse:
        """
        连接 OpenAI API
        
        支持两种模式：
        1. Chat Completions API（对话模式）
        2. Assistants API（助手模式）
        """
        try:
            # 获取 API 密钥
            self._api_key = self.config.api_key or os.environ.get("OPENAI_API_KEY")
            
            if not self._api_key:
                return AdapterResponse.error("OpenAI API key not provided")
            
            # 尝试导入 openai 库
            try:
                from openai import AsyncOpenAI
                
                api_base = self.config.api_base or self.DEFAULT_API_BASE
                self._client = AsyncOpenAI(
                    api_key=self._api_key,
                    base_url=api_base,
                    timeout=self.config.timeout,
                )
                
                # 测试连接
                model = self.config.model or self.DEFAULT_MODEL
                await self._client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": "ping"}],
                    max_tokens=10,
                )
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = hashlib.sha256(self._api_key.encode()).hexdigest()[:16]
                
                return AdapterResponse.ok({
                    "model": model,
                    "api_base": api_base,
                    "connection_id": self._connection_id,
                    "mode": "chat",
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "openai library not installed. Run: pip install openai"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 OpenAI 连接"""
        try:
            if self._client:
                await self._client.close()
                self._client = None
            
            self._conversation_history.clear()
            self._assistant_id = None
            self._thread_id = None
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 OpenAI"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        if not self._client:
            return AdapterResponse.error("Client not initialized")
        
        try:
            model = self.config.model or self.DEFAULT_MODEL
            
            # 添加消息到历史
            self._conversation_history.append({
                "role": message.role,
                "content": message.content,
            })
            
            # 构建工具列表
            tools = [t.to_dict() for t in self._tool_definitions] if self._tool_definitions else None
            
            # 调用 Chat Completions API
            response = await self._client.chat.completions.create(
                model=model,
                messages=self._conversation_history,
                tools=tools,
                stream=False,
                max_tokens=self.config.metadata.get("max_tokens", 4096),
            )
            
            # 解析响应
            choice = response.choices[0]
            msg_data = {
                "id": response.id,
                "role": choice.message.role,
                "content": choice.message.content or "",
            }
            
            if choice.message.tool_calls:
                msg_data["tool_calls"] = [
                    {
                        "id": tc.id,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in choice.message.tool_calls
                ]
            
            openai_msg = OpenAIMessage.from_openai(msg_data)
            
            # 添加响应到历史
            self._conversation_history.append({
                "role": "assistant",
                "content": openai_msg.content,
                "tool_calls": [tc.to_dict() for tc in (openai_msg.tool_calls or [])],
            })
            
            self._increment_message_count()
            
            return AdapterResponse.ok(
                openai_msg.to_dict(),
                {
                    "model": response.model,
                    "usage": {
                        "prompt_tokens": response.usage.prompt_tokens,
                        "completion_tokens": response.usage.completion_tokens,
                        "total_tokens": response.usage.total_tokens,
                    },
                },
            )
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 OpenAI 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        if not self._client:
            return
        
        try:
            model = self.config.model or self.DEFAULT_MODEL
            tools = [t.to_dict() for t in self._tool_definitions] if self._tool_definitions else None
            
            # 流式调用
            stream = await self._client.chat.completions.create(
                model=model,
                messages=self._conversation_history,
                tools=tools,
                stream=True,
            )
            
            content = ""
            tool_calls = []
            
            async for chunk in stream:
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    
                    if delta.content:
                        content += delta.content
                    
                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            if tc.index >= len(tool_calls):
                                tool_calls.append({
                                    "id": tc.id or "",
                                    "function": {"name": "", "arguments": ""},
                                })
                            if tc.id:
                                tool_calls[-1]["id"] = tc.id
                            if tc.function:
                                if tc.function.name:
                                    tool_calls[-1]["function"]["name"] += tc.function.name
                                if tc.function.arguments:
                                    tool_calls[-1]["function"]["arguments"] += tc.function.arguments
            
            # 构建响应消息
            tc_list = []
            for tc_data in tool_calls:
                try:
                    tc_list.append(OpenAIToolCall(
                        tool_call_id=tc_data["id"],
                        name=tc_data["function"]["name"],
                        arguments=json.loads(tc_data["function"]["arguments"]),
                    ))
                except (json.JSONDecodeError, KeyError):
                    pass
            
            response_msg = OpenAIMessage(
                message_id="",
                content=content,
                role="assistant",
                timestamp=datetime.now(timezone.utc),
                tool_calls=tc_list if tc_list else None,
            )
            
            self._increment_message_count()
            yield response_msg
            
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        messages = [MemoryMessage.from_dict(m) for m in self._conversation_history]
        
        context = MemoryContext(
            context_id=context_id,
            messages=messages,
            namespace=self.config.metadata.get("namespace", "default"),
            domain=self.config.metadata.get("domain", "default"),
            layer="l1",
            metadata={
                "model": self.config.model or self.DEFAULT_MODEL,
                "total_messages": len(messages),
            },
        )
        
        return AdapterResponse.ok(context.to_dict())
    
    async def update_context(self, context: MemoryContext) -> AdapterResponse:
        """更新记忆上下文"""
        try:
            self._conversation_history = [
                {"role": m.role, "content": m.content}
                for m in context.messages
            ]
            
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    async def create_assistant(self, name: str, instructions: str, model: Optional[str] = None) -> AdapterResponse:
        """
        创建助手（Assistants API）
        
        Args:
            name: 助手名称
            instructions: 系统指令
            model: 模型名称
            
        Returns:
            AdapterResponse
        """
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        if not self._client:
            return AdapterResponse.error("Client not initialized")
        
        try:
            response = await self._client.beta.assistants.create(
                name=name,
                instructions=instructions,
                model=model or self.config.model or self.DEFAULT_MODEL,
                tools=[t.to_dict() for t in self._tool_definitions],
            )
            
            self._assistant_id = response.id
            
            return AdapterResponse.ok({
                "assistant_id": response.id,
                "name": response.name,
                "model": response.model,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Create assistant error: {str(e)}")
    
    async def create_thread(self) -> AdapterResponse:
        """
        创建线程（Assistants API）
        
        Returns:
            AdapterResponse
        """
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        if not self._client:
            return AdapterResponse.error("Client not initialized")
        
        try:
            response = await self._client.beta.threads.create()
            self._thread_id = response.id
            
            return AdapterResponse.ok({"thread_id": response.id})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Create thread error: {str(e)}")
    
    async def add_tool(self, tool: OpenAITool):
        """添加工具定义"""
        self._tool_definitions.append(tool)
    
    def clear_tools(self):
        """清空工具定义"""
        self._tool_definitions.clear()
    
    def get_tools(self) -> List[OpenAITool]:
        """获取工具定义列表"""
        return self._tool_definitions.copy()
    
    def clear_history(self):
        """清空对话历史"""
        self._conversation_history.clear()
    
    def get_history_length(self) -> int:
        """获取对话历史长度"""
        return len(self._conversation_history)


def create_openai_adapter(
    api_key: Optional[str] = None,
    model: str = "gpt-4o",
    api_base: Optional[str] = None,
    timeout: int = 30,
    **kwargs,
) -> OpenAIAdapter:
    """
    创建 OpenAI 适配器实例
    
    Args:
        api_key: OpenAI API 密钥
        model: OpenAI 模型名称
        api_base: API 基础 URL
        timeout: 超时时间
        **kwargs: 额外配置
        
    Returns:
        OpenAIAdapter
    """
    config = AdapterConfig(
        adapter_name="openai",
        api_key=api_key,
        api_base=api_base,
        model=model,
        timeout=timeout,
        metadata=kwargs,
    )
    return OpenAIAdapter(config)
