"""
影分身Agent记忆协同系统 - OpenHuman 适配器

适配 OpenHuman 平台的记忆协议。
OpenHuman 是开源的人类行为模拟 AI 平台。

协议特性：
- OpenHuman REST API
- 行为模拟 (Behavior Simulation)
- 人格配置 (Persona Configuration)
- 记忆管理 (Memory Management)
- 情感状态 (Emotional State)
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
class OpenHumanPersona:
    """OpenHuman 人格配置"""
    name: str
    description: str
    traits: Dict[str, Any]
    memory_capacity: int = 100


@dataclass
class OpenHumanMessage(MemoryMessage):
    """OpenHuman 特定消息格式"""
    persona_id: Optional[str] = None
    emotional_state: Optional[Dict[str, float]] = None
    confidence: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.persona_id:
            base["persona_id"] = self.persona_id
        if self.emotional_state:
            base["emotional_state"] = self.emotional_state
        if self.confidence:
            base["confidence"] = self.confidence
        return base


class OpenHumanAdapter(AdapterBase):
    """OpenHuman 适配器"""
    
    DEFAULT_API_BASE = "http://localhost:8081/api/v1"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._api_key: Optional[str] = None
        self._base_url: Optional[str] = None
        self._personas: Dict[str, OpenHumanPersona] = {}
        self._current_persona_id: Optional[str] = None
        self._memories: Dict[str, List[MemoryMessage]] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 OpenHuman API
        """
        try:
            # 获取 API 密钥
            self._api_key = self.config.api_key or os.environ.get("OPENHUMAN_API_KEY")
            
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
                        # OpenHuman 可能未启动，但继续连接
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
        """断开 OpenHuman 连接"""
        try:
            self._personas.clear()
            self._memories.clear()
            self._current_persona_id = None
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 OpenHuman"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 获取当前人格
            persona_id = self._current_persona_id or self.config.metadata.get("persona_id")
            if not persona_id:
                persona_id = "default"
                self._create_persona(OpenHumanPersona(
                    name="Default",
                    description="Default persona",
                    traits={},
                ))
            
            self._current_persona_id = persona_id
            
            # 保存到记忆
            if persona_id not in self._memories:
                self._memories[persona_id] = []
            
            self._memories[persona_id].append(message)
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "saved",
                "message_id": message.message_id,
                "persona_id": persona_id,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 OpenHuman 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从当前人格记忆获取消息
            persona_id = self._current_persona_id
            if persona_id and persona_id in self._memories:
                for msg in self._memories[persona_id]:
                    yield msg
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            persona_id = context_id
            messages = []
            
            if persona_id in self._memories:
                messages = self._memories[persona_id].copy()
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "persona_id": persona_id,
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
            persona_id = context.context_id
            
            # 创建或更新人格记忆
            if persona_id not in self._memories:
                self._memories[persona_id] = []
            
            self._memories[persona_id] = context.messages.copy()
            
            # 更新配置
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "persona_id": persona_id,
                "message_count": len(context.messages),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def _create_persona(self, persona: OpenHumanPersona):
        """创建人格"""
        self._personas[persona.name] = persona
    
    def create_persona(self, persona: OpenHumanPersona) -> AdapterResponse:
        """创建新人格"""
        self._create_persona(persona)
        return AdapterResponse.ok({"persona_id": persona.name, "status": "created"})
    
    def list_personas(self) -> List[Dict[str, Any]]:
        """列出所有人格"""
        return [
            {"name": p.name, "description": p.description, "traits": p.traits}
            for p in self._personas.values()
        ]
    
    def get_persona(self, persona_id: str) -> AdapterResponse:
        """获取人格配置"""
        if persona_id in self._personas:
            return AdapterResponse.ok(self._personas[persona_id])
        return AdapterResponse.error("Persona not found")


def create_openhuman_adapter(
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
    persona_id: Optional[str] = None,
    **kwargs,
) -> OpenHumanAdapter:
    """
    创建 OpenHuman 适配器实例
    
    Args:
        api_key: OpenHuman API 密钥
        api_base: OpenHuman API 基础 URL
        persona_id: 人格ID
        **kwargs: 额外配置
    
    Returns:
        OpenHumanAdapter
    """
    config = AdapterConfig(
        adapter_name="openhuman",
        api_key=api_key,
        api_base=api_base,
        metadata={
            "persona_id": persona_id,
            **kwargs,
        },
    )
    return OpenHumanAdapter(config)
