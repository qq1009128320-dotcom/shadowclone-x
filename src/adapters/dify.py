"""
影分身Agent记忆协同系统 - Dify 适配器

适配 Dify 低代码平台的记忆协议。
Dify 使用 REST API 进行应用交互，支持聊天、工作流和 Agent。

协议特性：
- Dify Chat API (聊天应用)
- Dify Workflow API (工作流应用)
- Dify Agent API (Agent 应用)
- 会话管理 (Conversation)
- 消息历史 (Message History)
- 文件上传 (File Upload)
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
class DifyConversation:
    """Dify 会话"""
    id: str
    name: str
    created_at: Optional[datetime] = None
    messages: List[MemoryMessage] = field(default_factory=list)


@dataclass
class DifyMessage(MemoryMessage):
    """Dify 特定消息格式"""
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None
    status: Optional[str] = None  # "normal", "completed", "error"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dify(self) -> Dict[str, Any]:
        """转换为 Dify API 格式"""
        return {
            "inputs": self.metadata.get("inputs", {}),
            "query": self.content,
            "response_mode": self.metadata.get("response_mode", "blocking"),
        }
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.conversation_id:
            base["conversation_id"] = self.conversation_id
        if self.message_id:
            base["message_id"] = self.message_id
        if self.status:
            base["status"] = self.status
        return base


class DifyAdapter(AdapterBase):
    """Dify 适配器"""
    
    DEFAULT_API_BASE = "https://api.dify.ai/v1"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._base_url: Optional[str] = None
        self._client = None
        self._conversation_id: Optional[str] = None
        self._app_type: str = "chat"  # "chat", "workflow", "agent"
        self._conversations: Dict[str, DifyConversation] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Dify API
        
        支持三种应用类型：
        1. Chat 应用 - 对话式聊天
        2. Workflow 应用 - 工作流执行
        3. Agent 应用 - Agent 对话
        """
        try:
            # 获取 API 密钥
            self._api_key = self.config.api_key or os.environ.get("DIFY_API_KEY")
            
            if not self._api_key:
                return AdapterResponse.error("Dify API key not provided")
            
            # 获取 API 基础 URL
            self._base_url = self.config.api_base or self.DEFAULT_API_BASE
            
            # 获取应用类型
            self._app_type = self.config.metadata.get("app_type", "chat")
            
            # 验证连接
            try:
                import httpx
                
                async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                    response = await client.get(
                        f"{self._base_url}/parameters",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                    )
                    
                    if response.status_code != 200:
                        return AdapterResponse.error(
                            f"Dify API connection failed: {response.status_code}"
                        )
                
                # 创建新会话
                async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                    create_response = await client.post(
                        f"{self._base_url}/conversations",
                        headers={
                            "Authorization": f"Bearer {self._api_key}",
                            "Content-Type": "application/json",
                        },
                        json={"response_mode": "blocking"},
                    )
                    
                    if create_response.status_code == 200:
                        data = create_response.json()
                        self._conversation_id = data.get("id")
                    else:
                        # 使用默认会话ID
                        self._conversation_id = hashlib.sha256(
                            self._api_key.encode()
                        ).hexdigest()[:16]
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = self._conversation_id or hashlib.sha256(
                    self._api_key.encode()
                ).hexdigest()[:16]
                
                return AdapterResponse.ok({
                    "app_type": self._app_type,
                    "api_base": self._base_url,
                    "conversation_id": self._conversation_id,
                    "connection_id": self._connection_id,
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "httpx library not installed. Run: pip install httpx"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 Dify 连接"""
        try:
            if self._client:
                await self._client.aclose()
            self._conversations.clear()
            self._conversation_id = None
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Dify"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            import httpx
            
            # 构建 Dify 消息
            dify_msg = DifyMessage(
                message_id=message.message_id,
                content=message.content,
                role=message.role,
                timestamp=message.timestamp,
                conversation_id=self._conversation_id,
                metadata=message.metadata,
            )
            
            # 调用 Dify Chat API
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat-messages",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "inputs": dify_msg.metadata.get("inputs", {}),
                        "query": message.content,
                        "response_mode": "blocking",
                        "conversation_id": self._conversation_id,
                        "user": self.config.metadata.get("user", "shadowclone"),
                    },
                )
                
                if response.status_code != 200:
                    return AdapterResponse.error(
                        f"Dify API error: {response.status_code} - {response.text}"
                    )
                
                result = response.json()
                dify_msg.message_id = result.get("id")
                dify_msg.status = result.get("status", "completed")
                
                # 保存消息
                if self._conversation_id:
                    if self._conversation_id not in self._conversations:
                        self._conversations[self._conversation_id] = DifyConversation(
                            id=self._conversation_id,
                            name=f"Conversation {self._conversation_id[:8]}",
                        )
                    self._conversations[self._conversation_id].messages.append(dify_msg)
                
                self._increment_message_count()
                
                return AdapterResponse.ok({
                    "message_id": dify_msg.message_id,
                    "conversation_id": self._conversation_id,
                    "status": dify_msg.status,
                    "answer": result.get("answer", ""),
                })
                
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 Dify 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从会话历史获取消息
            if self._conversation_id and self._conversation_id in self._conversations:
                conv = self._conversations[self._conversation_id]
                for msg in conv.messages:
                    yield msg
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            import httpx
            
            # 获取会话消息
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.get(
                    f"{self._base_url}/messages",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                    },
                    params={
                        "conversation_id": self._conversation_id,
                        "limit": 100,
                        "sort_by": "-created_at",
                    },
                )
                
                if response.status_code != 200:
                    return AdapterResponse.error(
                        f"Get messages error: {response.status_code}"
                    )
                
                messages_data = response.json().get("data", [])
                
                messages = []
                for msg_data in messages_data:
                    role = "assistant" if msg_data.get("answer") else "user"
                    messages.append(MemoryMessage(
                        message_id=msg_data.get("id", ""),
                        content=msg_data.get("answer", msg_data.get("query", "")),
                        role=role,
                        timestamp=datetime.fromisoformat(
                            msg_data.get("created_at", datetime.now(timezone.utc).isoformat())
                        ),
                        metadata={
                            "dify_message_id": msg_data.get("id"),
                            "status": msg_data.get("status"),
                        },
                    ))
                
                context = MemoryContext(
                    context_id=context_id,
                    messages=messages,
                    namespace=self.config.metadata.get("namespace", "default"),
                    domain=self.config.metadata.get("domain", "default"),
                    layer="l1",
                    metadata={
                        "conversation_id": self._conversation_id,
                        "total_messages": len(messages),
                        "app_type": self._app_type,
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
            # 创建新会话或更新现有会话
            self._conversation_id = context.context_id
            
            if context.context_id not in self._conversations:
                self._conversations[context.context_id] = DifyConversation(
                    id=context.context_id,
                    name=f"Conversation {context.context_id[:8]}",
                )
            
            # 清空并重新添加消息
            self._conversations[context.context_id].messages = context.messages.copy()
            
            # 更新配置
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "conversation_id": context.context_id,
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def create_conversation(self, name: Optional[str] = None) -> AdapterResponse:
        """创建新会话"""
        import uuid
        
        conv_id = name or str(uuid.uuid4())[:8]
        self._conversations[conv_id] = DifyConversation(
            id=conv_id,
            name=name or f"Conversation {conv_id}",
        )
        
        return AdapterResponse.ok({"conversation_id": conv_id, "name": conv_id})
    
    def list_conversations(self) -> List[Dict[str, Any]]:
        """列出所有会话"""
        return [
            {"id": conv.id, "name": conv.name, "message_count": len(conv.messages)}
            for conv in self._conversations.values()
        ]
    
    def delete_conversation(self, conversation_id: str) -> AdapterResponse:
        """删除会话"""
        if conversation_id in self._conversations:
            del self._conversations[conversation_id]
            return AdapterResponse.ok({"status": "deleted", "conversation_id": conversation_id})
        return AdapterResponse.error("Conversation not found")


def create_dify_adapter(
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
    app_type: str = "chat",
    **kwargs,
) -> DifyAdapter:
    """
    创建 Dify 适配器实例
    
    Args:
        api_key: Dify API 密钥
        api_base: Dify API 基础 URL
        app_type: 应用类型 (chat, workflow, agent)
        **kwargs: 额外配置
    
    Returns:
        DifyAdapter
    """
    config = AdapterConfig(
        adapter_name="dify",
        api_key=api_key,
        api_base=api_base,
        metadata={
            "app_type": app_type,
            **kwargs,
        },
    )
    return DifyAdapter(config)
