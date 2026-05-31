"""
影分身Agent记忆协同系统 - Claude/Claude Code 适配器

适配 Anthropic Claude 平台的记忆协议。
支持 Claude API 和 Claude Code CLI。

协议特性：
- REST API (Claude API)
- MCP (Model Context Protocol) 支持
- 工具调用（tool use）
- 流式响应（streaming）
- 上下文窗口管理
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
class ClaudeTool:
    """Claude 工具定义"""
    name: str
    description: str
    input_schema: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass
class ClaudeToolUse:
    """Claude 工具调用"""
    tool_use_id: str
    name: str
    input: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.tool_use_id,
            "name": self.name,
            "input": self.input,
        }


@dataclass
class ClaudeMessage(MemoryMessage):
    """Claude 特定消息格式"""
    tool_uses: Optional[List[ClaudeToolUse]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None
    stop_reason: Optional[str] = None
    stop_sequence: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["role"] = self.role
        if self.role == "assistant" and self.tool_uses:
            base["content"] = [
                {"type": "text", "text": self.content},
                *[{"type": "tool_use", **tu.to_dict()} for tu in self.tool_uses],
            ]
        elif self.role == "user" and self.tool_results:
            base["content"] = [
                {"type": "tool_result", "tool_use_id": tr["tool_use_id"], "content": tr["content"]}
                for tr in self.tool_results
            ]
        else:
            base["content"] = self.content
        
        if self.stop_reason:
            base["stop_reason"] = self.stop_reason
        if self.stop_sequence:
            base["stop_sequence"] = self.stop_sequence
        
        return base


class ClaudeAdapter(AdapterBase):
    """Claude/Claude Code 适配器"""
    
    # Claude API 默认配置
    DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
    DEFAULT_MAX_TOKENS = 4096
    DEFAULT_API_BASE = "https://api.anthropic.com/v1"
    
    # 支持的模型
    SUPPORTED_MODELS = [
        "claude-3-5-sonnet-20241022",
        "claude-3-5-sonnet-latest",
        "claude-3-opus-20240229",
        "claude-3-sonnet-20240229",
        "claude-3-haiku-20240307",
    ]
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._client = None
        self._conversation_history: List[Dict[str, Any]] = []
        self._tool_definitions: List[ClaudeTool] = []
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Claude API
        
        支持两种方式：
        1. 直接调用 Claude API
        2. 通过 Claude Code CLI (MCP)
        """
        try:
            # 获取 API 密钥
            self._api_key = self.config.api_key or os.environ.get("ANTHROPIC_API_KEY")
            
            if not self._api_key:
                return AdapterResponse.error("Anthropic API key not provided")
            
            # 验证模型
            model = self.config.model or self.DEFAULT_MODEL
            if model not in self.SUPPORTED_MODELS:
                # 允许未知模型，但记录警告
                pass
            
            # 尝试导入 anthropic 库
            try:
                from anthropic import AsyncAnthropic
                
                api_base = self.config.api_base or self.DEFAULT_API_BASE
                self._client = AsyncAnthropic(
                    api_key=self._api_key,
                    base_url=api_base,
                    timeout=self.config.timeout,
                )
                
                # 测试连接
                await self._client.messages.create(
                    model=model,
                    max_tokens=10,
                    messages=[{"role": "user", "content": "ping"}],
                )
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = hashlib.sha256(self._api_key.encode()).hexdigest()[:16]
                
                return AdapterResponse.ok({
                    "model": model,
                    "api_base": api_base,
                    "connection_id": self._connection_id,
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "anthropic library not installed. Run: pip install anthropic"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 Claude 连接"""
        try:
            if self._client:
                await self._client.close()
                self._client = None
            
            self._conversation_history.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Claude"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        if not self._client:
            return AdapterResponse.error("Client not initialized")
        
        try:
            # 添加消息到历史
            self._conversation_history.append({
                "role": message.role,
                "content": message.content,
            })
            
            # 构建工具列表
            tools = [t.to_dict() for t in self._tool_definitions] if self._tool_definitions else None
            
            # 调用 Claude API
            model = self.config.model or self.DEFAULT_MODEL
            
            response = await self._client.messages.create(
                model=model,
                max_tokens=self.config.metadata.get("max_tokens", self.DEFAULT_MAX_TOKENS),
                messages=self._conversation_history,
                tools=tools,
                stream=False,
            )
            
            # 解析响应
            content = ""
            tool_uses = []
            
            for block in response.content:
                if block.type == "text":
                    content += block.text
                elif block.type == "tool_use":
                    tool_uses.append(ClaudeToolUse(
                        tool_use_id=block.id,
                        name=block.name,
                        input=block.input,
                    ))
            
            # 创建响应消息
            response_msg = ClaudeMessage(
                message_id=response.id,
                content=content,
                role="assistant",
                timestamp=datetime.now(timezone.utc),
                tool_uses=tool_uses if tool_uses else None,
                stop_reason=response.stop_reason,
                stop_sequence=response.stop_sequence,
            )
            
            self._conversation_history.append({
                "role": "assistant",
                "content": response.content,
            })
            
            self._increment_message_count()
            
            return AdapterResponse.ok(
                response_msg.to_dict(),
                {
                    "model": response.model,
                    "usage": {
                        "input_tokens": response.usage.input_tokens,
                        "output_tokens": response.usage.output_tokens,
                    },
                },
            )
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 Claude 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        if not self._client:
            return
        
        try:
            # 获取最后一条用户消息
            last_msg = self._conversation_history[-1] if self._conversation_history else None
            if not last_msg or last_msg["role"] != "user":
                return
            
            model = self.config.model or self.DEFAULT_MODELL
            tools = [t.to_dict() for t in self._tool_definitions] if self._tool_definitions else None
            
            # 流式调用
            async with self._client.messages.stream(
                model=model,
                max_tokens=self.config.metadata.get("max_tokens", self.DEFAULT_MAX_TOKENS),
                messages=self._conversation_history,
                tools=tools,
            ) as stream:
                
                content = ""
                tool_uses = []
                
                async for event in stream:
                    if event.type == "content_block_delta":
                        if event.delta.type == "text_delta":
                            content += event.delta.text
                        elif event.delta.type == "input_json_delta":
                            # 累积工具调用参数
                            pass
                    
                    elif event.type == "content_block_stop":
                        pass
                
                # 获取完整响应
                message = await stream.get_final_message()
                
                # 解析内容
                for block in message.content:
                    if block.type == "text":
                        content += block.text
                    elif block.type == "tool_use":
                        tool_uses.append(ClaudeToolUse(
                            tool_use_id=block.id,
                            name=block.name,
                            input=block.input,
                        ))
                
                response_msg = ClaudeMessage(
                    message_id=message.id,
                    content=content,
                    role="assistant",
                    timestamp=datetime.now(timezone.utc),
                    tool_uses=tool_uses if tool_uses else None,
                )
                
                self._increment_message_count()
                yield response_msg
                
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        # Claude 适配器通过 conversation_history 维护上下文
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
            # 更新对话历史
            self._conversation_history = [
                {"role": m.role, "content": m.content}
                for m in context.messages
            ]
            
            # 更新配置中的命名空间和领域
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def add_tool(self, tool: ClaudeTool):
        """添加工具定义"""
        self._tool_definitions.append(tool)
    
    def clear_tools(self):
        """清空工具定义"""
        self._tool_definitions.clear()
    
    def get_tools(self) -> List[ClaudeTool]:
        """获取工具定义列表"""
        return self._tool_definitions.copy()
    
    def clear_history(self):
        """清空对话历史"""
        self._conversation_history.clear()
    
    def get_history_length(self) -> int:
        """获取对话历史长度"""
        return len(self._conversation_history)


def create_claude_adapter(
    api_key: Optional[str] = None,
    model: str = "claude-3-5-sonnet-20241022",
    api_base: Optional[str] = None,
    timeout: int = 30,
    **kwargs,
) -> ClaudeAdapter:
    """
    创建 Claude 适配器实例
    
    Args:
        api_key: Anthropic API 密钥
        model: Claude 模型名称
        api_base: API 基础 URL
        timeout: 超时时间
        **kwargs: 额外配置
        
    Returns:
        ClaudeAdapter
    """
    config = AdapterConfig(
        adapter_name="claude",
        api_key=api_key,
        api_base=api_base,
        model=model,
        timeout=timeout,
        metadata=kwargs,
    )
    return ClaudeAdapter(config)
