"""
影分身Agent记忆协同系统 - Cursor 适配器

适配 Cursor IDE 的记忆协议。
Cursor 使用 LSP (Language Server Protocol) 和自定义 API 进行代码交互。

协议特性：
- Cursor Codebase 索引
- Cursor Chat API (AI 对话)
- Cursor Edit API (代码编辑)
- Cursor Commands (命令执行)
- 上下文感知 (Context Awareness)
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
class CursorFileContext:
    """Cursor 文件上下文"""
    path: str
    content: Optional[str] = None
    language: Optional[str] = None
    cursor_position: Optional[Dict[str, int]] = None


@dataclass
class CursorMessage(MemoryMessage):
    """Cursor 特定消息格式"""
    file_context: Optional[CursorFileContext] = None
    edit_request: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.file_context:
            base["file_context"] = {
                "path": self.file_context.path,
                "language": self.file_context.language,
                "cursor_position": self.file_context.cursor_position,
            }
        if self.edit_request:
            base["edit_request"] = self.edit_request
        return base


class CursorAdapter(AdapterBase):
    """Cursor 适配器"""
    
    DEFAULT_API_BASE = "http://localhost:9090"  # Cursor 本地 API
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._base_url: Optional[str] = None
        self._workspace_path: Optional[str] = None
        self._file_contexts: Dict[str, CursorFileContext] = {}
        self._chat_history: List[MemoryMessage] = []
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Cursor
        
        通过本地 API 或 Cursor 插件连接。
        """
        try:
            # 获取工作区路径
            self._workspace_path = self.config.metadata.get("workspace_path")
            
            if not self._workspace_path:
                # 尝试从当前目录获取
                self._workspace_path = os.getcwd()
            
            # 获取 API 基础 URL
            self._base_url = self.config.api_base or self.DEFAULT_API_BASE
            
            # 验证连接
            try:
                import httpx
                
                async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                    response = await client.get(
                        f"{self._base_url}/health",
                        timeout=5,
                    )
                    
                    if response.status_code != 200:
                        # Cursor 可能未启动，但继续连接
                        pass
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = hashlib.sha256(
                    f"{self._workspace_path}{datetime.now().isoformat()}".encode()
                ).hexdigest()[:16]
                
                return AdapterResponse.ok({
                    "workspace_path": self._workspace_path,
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
        """断开 Cursor 连接"""
        try:
            self._file_contexts.clear()
            self._chat_history.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Cursor"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 保存消息到历史
            self._chat_history.append(message)
            
            # 如果有文件上下文，保存文件信息
            if isinstance(message, CursorMessage) and message.file_context:
                self._file_contexts[message.file_context.path] = message.file_context
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "saved",
                "message_id": message.message_id,
                "workspace": self._workspace_path,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 Cursor 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            for msg in self._chat_history:
                yield msg
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            context = MemoryContext(
                context_id=context_id,
                messages=self._chat_history.copy(),
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "workspace_path": self._workspace_path,
                    "file_count": len(self._file_contexts),
                    "total_messages": len(self._chat_history),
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
            self._chat_history = context.messages.copy()
            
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
    
    def set_file_context(self, path: str, content: Optional[str] = None, 
                         language: Optional[str] = None,
                         cursor_position: Optional[Dict[str, int]] = None) -> AdapterResponse:
        """设置文件上下文"""
        try:
            file_ctx = CursorFileContext(
                path=path,
                content=content,
                language=language,
                cursor_position=cursor_position,
            )
            self._file_contexts[path] = file_ctx
            return AdapterResponse.ok({"path": path, "status": "set"})
        except Exception as e:
            return AdapterResponse.error(f"Set file context error: {str(e)}")
    
    def get_file_context(self, path: str) -> AdapterResponse:
        """获取文件上下文"""
        if path in self._file_contexts:
            return AdapterResponse.ok(self._file_contexts[path])
        return AdapterResponse.error("File context not found")
    
    def list_file_contexts(self) -> List[Dict[str, Any]]:
        """列出所有文件上下文"""
        return [
            {"path": ctx.path, "language": ctx.language}
            for ctx in self._file_contexts.values()
        ]
    
    def clear_file_contexts(self):
        """清空文件上下文"""
        self._file_contexts.clear()


def create_cursor_adapter(
    workspace_path: Optional[str] = None,
    api_base: Optional[str] = None,
    **kwargs,
) -> CursorAdapter:
    """
    创建 Cursor 适配器实例
    
    Args:
        workspace_path: 工作区路径
        api_base: Cursor API 基础 URL
        **kwargs: 额外配置
    
    Returns:
        CursorAdapter
    """
    config = AdapterConfig(
        adapter_name="cursor",
        api_base=api_base,
        metadata={
            "workspace_path": workspace_path,
            **kwargs,
        },
    )
    return CursorAdapter(config)
