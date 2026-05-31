"""
影分身Agent记忆协同系统 - 适配器基类

定义所有平台适配器的通用接口和抽象基类。
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass, field
from enum import Enum


class AdapterStatus(Enum):
    """适配器状态"""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"
    CLOSED = "closed"


@dataclass
class AdapterConfig:
    """适配器配置"""
    adapter_name: str
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    model: Optional[str] = None
    timeout: int = 30
    max_retries: int = 3
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AdapterConfig":
        return cls(
            adapter_name=data.get("adapter_name", "unknown"),
            api_key=data.get("api_key"),
            api_base=data.get("api_base"),
            model=data.get("model"),
            timeout=data.get("timeout", 30),
            max_retries=data.get("max_retries", 3),
            metadata=data.get("metadata", {}),
        )
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "adapter_name": self.adapter_name,
            "api_key": self.api_key,
            "api_base": self.api_base,
            "model": self.model,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
            "metadata": self.metadata,
        }


@dataclass
class MemoryMessage:
    """记忆消息（跨平台通用格式）"""
    message_id: str = field(default="")
    content: str = field(default="")
    role: str = field(default="user")  # "user", "assistant", "system", "tool"
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryMessage":
        timestamp = data.get("timestamp")
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        elif timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        return cls(
            message_id=data.get("message_id", ""),
            content=data.get("content", ""),
            role=data.get("role", "user"),
            timestamp=timestamp,
            metadata=data.get("metadata", {}),
        )
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "content": self.content,
            "role": self.role,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }


@dataclass
class MemoryContext:
    """记忆上下文（跨平台通用格式）"""
    context_id: str
    messages: List[MemoryMessage]
    namespace: str
    domain: str
    layer: str  # "l0", "l1", "l2"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def get_last_message(self) -> Optional[MemoryMessage]:
        """获取最后一条消息"""
        return self.messages[-1] if self.messages else None

    def add_message(self, message: MemoryMessage) -> None:
        """添加一条消息到上下文"""
        self.messages.append(message)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryContext":
        """从字典创建记忆上下文"""
        messages = [
            MemoryMessage.from_dict(m) for m in data.get("messages", [])
        ]
        return cls(
            context_id=data.get("context_id", ""),
            messages=messages,
            namespace=data.get("namespace", ""),
            domain=data.get("domain", ""),
            layer=data.get("layer", "l1"),
            metadata=data.get("metadata", {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "context_id": self.context_id,
            "messages": [m.to_dict() for m in self.messages],
            "namespace": self.namespace,
            "domain": self.domain,
            "layer": self.layer,
            "metadata": self.metadata,
        }


@dataclass
class AdapterResponse:
    """适配器响应"""
    success: bool
    data: Any
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def ok(cls, data: Any, metadata: Optional[Dict[str, Any]] = None) -> "AdapterResponse":
        return cls(success=True, data=data, error=None, metadata=metadata or {})
    
    @classmethod
    def error(cls, error: str, metadata: Optional[Dict[str, Any]] = None) -> "AdapterResponse":
        return cls(success=False, data=None, error=error, metadata=metadata or {})


class AdapterBase(ABC):
    """适配器抽象基类"""
    
    def __init__(self, config: AdapterConfig):
        """
        初始化适配器
        
        Args:
            config: 适配器配置
        """
        self.config = config
        self._status = AdapterStatus.DISCONNECTED
        self._connection_id: Optional[str] = None
        self._message_count = 0
        self._error_count = 0
        self._last_activity: Optional[datetime] = None
    
    @property
    def status(self) -> AdapterStatus:
        """获取适配器状态"""
        return self._status
    
    @property
    def connection_id(self) -> Optional[str]:
        """获取连接ID"""
        return self._connection_id
    
    @property
    def message_count(self) -> int:
        """获取消息计数"""
        return self._message_count
    
    @property
    def error_count(self) -> int:
        """获取错误计数"""
        return self._error_count
    
    @abstractmethod
    async def connect(self) -> AdapterResponse:
        """
        连接平台
        
        Returns:
            AdapterResponse
        """
        pass
    
    @abstractmethod
    async def disconnect(self) -> AdapterResponse:
        """
        断开连接
        
        Returns:
            AdapterResponse
        """
        pass
    
    @abstractmethod
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """
        发送消息
        
        Args:
            message: 记忆消息
            
        Returns:
            AdapterResponse
        """
        pass
    
    @abstractmethod
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """
        接收消息流
        
        Yields:
            MemoryMessage
        """
        pass
    
    @abstractmethod
    async def get_context(self, context_id: str) -> AdapterResponse:
        """
        获取记忆上下文
        
        Args:
            context_id: 上下文ID
            
        Returns:
            AdapterResponse
        """
        pass
    
    @abstractmethod
    async def update_context(self, context: MemoryContext) -> AdapterResponse:
        """
        更新记忆上下文
        
        Args:
            context: 记忆上下文
            
        Returns:
            AdapterResponse
        """
        pass
    
    async def health_check(self) -> AdapterResponse:
        """
        健康检查
        
        Returns:
            AdapterResponse
        """
        if self._status == AdapterStatus.CONNECTED:
            return AdapterResponse.ok({
                "status": "healthy",
                "connection_id": self._connection_id,
                "message_count": self._message_count,
                "last_activity": self._last_activity.isoformat() if self._last_activity else None,
            })
        else:
            return AdapterResponse.error(f"Adapter not connected. Status: {self._status.value}")
    
    def _update_status(self, new_status: AdapterStatus):
        """更新状态"""
        old_status = self._status
        self._status = new_status
        if new_status == AdapterStatus.CONNECTED:
            self._last_activity = datetime.now(timezone.utc)
        return old_status
    
    def _increment_message_count(self):
        """增加消息计数"""
        self._message_count += 1
        self._last_activity = datetime.now(timezone.utc)
    
    def _increment_error_count(self):
        """增加错误计数"""
        self._error_count += 1
        self._last_activity = datetime.now(timezone.utc)


class StreamingAdapterBase(AdapterBase):
    """流式适配器基类（支持流式响应）"""
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._stream_buffer: List[MemoryMessage] = []
    
    @abstractmethod
    async def stream_context(self, context: MemoryContext) -> AsyncIterator[MemoryMessage]:
        """
        流式处理上下文
        
        Args:
            context: 记忆上下文
            
        Yields:
            MemoryMessage
        """
        pass
    
    async def get_stream_buffer(self) -> List[MemoryMessage]:
        """获取流缓冲区"""
        return self._stream_buffer.copy()
    
    def clear_stream_buffer(self):
        """清空流缓冲区"""
        self._stream_buffer.clear()
