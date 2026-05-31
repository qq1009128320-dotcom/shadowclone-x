"""
影分身Agent记忆协同系统 - AutoGen 适配器

适配 Microsoft AutoGen 框架的记忆协议。
AutoGen 使用 ConversableAgent 和 GroupChat 进行多Agent对话。

协议特性：
- AutoGen ConversableAgent (对话代理)
- AutoGen GroupChat (群体对话)
- AutoGen AgentChat (代理对话管理)
- 工具执行和函数调用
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
class AutoGenAgentConfig:
    """AutoGen 代理配置"""
    name: str
    system_message: Optional[str] = None
    llm_config: Optional[Dict[str, Any]] = None
    human_input_mode: str = "NEVER"
    max_consecutive_auto_reply: int = 10


@dataclass
class AutoGenMessage(MemoryMessage):
    """AutoGen 特定消息格式"""
    name: Optional[str] = field(default=None)
    role: Optional[str] = field(default=None)
    function_call: Optional[Dict[str, Any]] = field(default=None)
    tool_calls: Optional[List[Dict[str, Any]]] = field(default=None)
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.name:
            base["name"] = self.name
        if self.role:
            base["role"] = self.role
        if self.function_call:
            base["function_call"] = self.function_call
        if self.tool_calls:
            base["tool_calls"] = self.tool_calls
        return base


class AutoGenAdapter(AdapterBase):
    """AutoGen 适配器"""
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._agent = None
        self._group_chat = None
        self._conversations: Dict[str, List[Dict[str, Any]]] = {}
        self._agent_configs: Dict[str, AutoGenAgentConfig] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 AutoGen
        
        初始化 AutoGen 代理和对话管理。
        """
        try:
            # 尝试导入 autogen 库
            try:
                import autogen
                
                # 获取默认配置
                default_llm_config = self.config.metadata.get("llm_config", {
                    "config_list": [{"model": "gpt-4", "api_key": self.config.api_key}],
                })
                
                # 创建用户代理
                user_proxy = autogen.UserProxyAgent(
                    name="UserProxy",
                    human_input_mode="NEVER",
                    max_consecutive_auto_reply=0,
                    code_execution_config=False,
                )
                
                # 创建助手代理
                assistant = autogen.AssistantAgent(
                    name="Assistant",
                    llm_config=default_llm_config,
                    system_message="You are a helpful AI assistant.",
                )
                
                # 创建群体对话
                groupchat = autogen.GroupChat(
                    agents=[user_proxy, assistant],
                    messages=[],
                    max_round=12,
                )
                
                self._group_chat = groupchat
                
                self._update_status(AdapterStatus.CONNECTED)
                self._connection_id = f"autogen-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                return AdapterResponse.ok({
                    "agents": ["UserProxy", "Assistant"],
                    "max_round": groupchat.max_round,
                    "connection_id": self._connection_id,
                })
                
            except ImportError:
                return AdapterResponse.error(
                    "pyautogen library not installed. Run: pip install pyautogen"
                )
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 AutoGen 连接"""
        try:
            self._group_chat = None
            self._conversations.clear()
            self._agent_configs.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            return AdapterResponse.ok({"status": "disconnected"})
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 AutoGen"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 记录消息到群体对话
            if self._group_chat:
                self._group_chat.messages.append({
                    "sender": message.metadata.get("sender", "User"),
                    "content": message.content,
                    "timestamp": message.timestamp.isoformat(),
                })
            
            # 记录到对话历史
            namespace = self.config.metadata.get("namespace", "default")
            if namespace not in self._conversations:
                self._conversations[namespace] = []
            
            self._conversations[namespace].append({
                "role": message.role,
                "content": message.content,
                "timestamp": message.timestamp.isoformat(),
            })
            
            self._increment_message_count()
            
            return AdapterResponse.ok({
                "status": "sent",
                "message_id": message.message_id,
                "namespace": namespace,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send message error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 AutoGen 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            # 从群体对话获取消息
            if self._group_chat:
                for msg in self._group_chat.messages:
                    yield MemoryMessage(
                        message_id="",
                        content=msg.get("content", ""),
                        role="assistant" if msg.get("sender") != "User" else "user",
                        timestamp=datetime.now(timezone.utc),
                        metadata={"sender": msg.get("sender")},
                    )
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            namespace = self.config.metadata.get("namespace", "default")
            messages = []
            
            # 从对话历史获取消息
            if namespace in self._conversations:
                for msg in self._conversations[namespace]:
                    messages.append(MemoryMessage(
                        message_id="",
                        content=msg.get("content", ""),
                        role=msg.get("role", "user"),
                        timestamp=datetime.fromisoformat(
                            msg.get("timestamp", datetime.now(timezone.utc).isoformat())
                        ),
                    ))
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=namespace,
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "total_messages": len(messages),
                    "group_chat_rounds": len(self._group_chat.messages) if self._group_chat else 0,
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
            namespace = context.namespace
            
            # 清空现有对话历史
            self._conversations[namespace] = []
            
            # 添加新消息
            for msg in context.messages:
                self._conversations[namespace].append({
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(),
                })
            
            # 更新群体对话消息
            if self._group_chat:
                self._group_chat.messages = [
                    {"sender": m.role, "content": m.content}
                    for m in context.messages
                ]
            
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
    
    def add_agent(self, config: AutoGenAgentConfig) -> AdapterResponse:
        """添加 AutoGen 代理"""
        try:
            import autogen
            
            agent = autogen.AssistantAgent(
                name=config.name,
                system_message=config.system_message or "You are a helpful AI assistant.",
                llm_config=config.llm_config,
                human_input_mode=config.human_input_mode,
                max_consecutive_auto_reply=config.max_consecutive_auto_reply,
            )
            
            self._agent_configs[config.name] = config
            
            return AdapterResponse.ok({"agent_name": config.name, "status": "added"})
            
        except Exception as e:
            return AdapterResponse.error(f"Add agent error: {str(e)}")
    
    def get_agents(self) -> List[str]:
        """获取所有代理名称"""
        return list(self._agent_configs.keys())
    
    def clear_conversation(self, namespace: Optional[str] = None):
        """清空对话历史"""
        if namespace:
            self._conversations[namespace] = []
        else:
            self._conversations.clear()


def create_autogen_adapter(
    llm_config: Optional[Dict[str, Any]] = None,
    **kwargs,
) -> AutoGenAdapter:
    """
    创建 AutoGen 适配器实例
    
    Args:
        llm_config: LLM 配置
        **kwargs: 额外配置
    
    Returns:
        AutoGenAdapter
    """
    config = AdapterConfig(
        adapter_name="autogen",
        api_key=kwargs.get("api_key"),
        metadata={
            "llm_config": llm_config,
            **kwargs,
        },
    )
    return AutoGenAdapter(config)
