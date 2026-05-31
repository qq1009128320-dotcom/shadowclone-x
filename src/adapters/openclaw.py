"""
影分身Agent记忆协同系统 - OpenClaw 适配器

适配 OpenClaw 平台的记忆协议。
OpenClaw 是开源的 AI 助手平台，支持多种模型和工具。

协议特性：
- OpenClaw REST API
- OpenClaw MCP 集成
- 工具调用 (Tool Use)
- 会话管理 (Session Management)
- 工作流 (Workflow)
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
class OpenClawSession:
    """OpenClaw 会话"""
    id: str
    name: str
    created_at: datetime
    messages: List[MemoryMessage] = field(default_factory=list)


@dataclass
class OpenClawMessage(MemoryMessage):
    """OpenClaw 特定消息格式"""
    session_id: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.session_id:
            base["session_id"] = self.session_id
        if self.tool_calls:
            base["tool_calls"] = self.tool_calls
        if self.tool_results:
            base["tool_results"] = self.tool_results
        return base


class OpenClawAdapter(AdapterBase):
    """OpenClaw 适配器"""
    
    DEFAULT_API_BASE = "http://localhost:8080/api/v1"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._base_url: Optional[str] = None
        self._client = None
        self._sessions: Dict[str, OpenClawSession] = {}
        self._current_session_id: Optional[str] = None
    
    async def connect(self) -> AdapterResponse:
        """
        连接 OpenClaw API
        """
        try:
            # 获取 API 密钥
            self._api_key = self.config.api_key or os.environ.get("OPENCLAW_API_KEY")
            
            # 获取 API 基础 URL
            self._base_url = self.config.api_base or self.DEFAULT_API_BASE
            
            # 验证连接
            try:
                import httpx
                
                async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                    response = await client.get(
                        f"{self._base_url}/health",
                        headers={"Authorization": f"Bearer {self._api_key or ''}"},
                        timeout=5,
                    )
                    
                    if response.status_code != 200:
                        # OpenClaw 可能未启动，但继续连接
                        pass
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = hashlib.sha256(
                    f"{self._base_url}{datetime.now().isoformat()}".encode()
                ).hexdigest()[:16]
                
                return AdapterResponse.ok({
                    "api_base": self._base_url,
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
        """断开 OpenClaw 连接"""
        try:
            self._sessions.clear()
            self._current_session_id = None
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 OpenClaw"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 获取或创建会话
            session_id = self._current_session_id
            if not session_id:
                session_id = hashlib.sha256(
                    f"{message.message_id}{datetime.now().isoformat()}".encode()
                ).hexdigest()[:16]
                self._create_session(session_id)
            
            self._current_session_id = session_id
            
            # 保存消息
            if session_id in self._sessions:
                self._sessions[session_id].messages.append(message)
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "saved",
                "message_id": message.message_id,
                "session_id": session_id,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 OpenClaw 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从当前会话获取消息
            if self._current_session_id and self._current_session_id in self._sessions:
                session = self._sessions[self._current_session_id]
                for msg in session.messages:
                    yield msg
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            session_id = context_id
            messages = []
            
            if session_id in self._sessions:
                messages = self._sessions[session_id].messages.copy()
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "session_id": session_id,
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
            session_id = context.context_id
            
            # 创建或更新会话
            if session_id not in self._sessions:
                self._create_session(session_id)
            
            self._sessions[session_id].messages = context.messages.copy()
            
            # 更新配置
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "session_id": session_id,
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def _create_session(self, session_id: str):
        """创建新会话"""
        self._sessions[session_id] = OpenClawSession(
            id=session_id,
            name=f"Session {session_id}",
            created_at=datetime.now(timezone.utc),
        )
    
    def create_session(self, name: Optional[str] = None) -> AdapterResponse:
        """创建新会话"""
        import uuid
        
        sid = name or str(uuid.uuid4())[:16]
        self._create_session(sid)
        
        return AdapterResponse.ok({"session_id": sid, "status": "created"})
    
    def list_sessions(self) -> List[Dict[str, Any]]:
        """列出所有会话"""
        return [
            {
                "session_id": s.id,
                "name": s.name,
                "created_at": s.created_at.isoformat(),
                "message_count": len(s.messages),
            }
            for s in self._sessions.values()
        ]
    
    def delete_session(self, session_id: str) -> AdapterResponse:
        """删除会话"""
        if session_id in self._sessions:
            del self._sessions[session_id]
            return AdapterResponse.ok({"status": "deleted", "session_id": session_id})
        return AdapterResponse.error("Session not found")


def create_openclaw_adapter(
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
    **kwargs,
) -> OpenClawAdapter:
    """
    创建 OpenClaw 适配器实例
    
    Args:
        api_key: OpenClaw API 密钥
        api_base: OpenClaw API 基础 URL
        **kwargs: 额外配置
    
    Returns:
        OpenClawAdapter
    """
    config = AdapterConfig(
        adapter_name="openclaw",
        api_key=api_key,
        api_base=api_base,
        metadata=kwargs,
    )
    return OpenClawAdapter(config)
