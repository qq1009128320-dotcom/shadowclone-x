"""
影分身Agent记忆协同系统 - Hermes Agent 适配器

适配 Hermes Agent 平台的记忆协议。
Hermes Agent 使用 stdio 通信，支持工具调用和消息传递。

协议特性：
- JSON-RPC 风格的消息格式
- 工具调用（tool_calls）支持
- 流式响应（streaming）
- 会话管理（session）
"""

import json
import subprocess
import asyncio
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)


@dataclass
class HermesToolCall:
    """Hermes 工具调用"""
    tool_call_id: str
    name: str
    arguments: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool_call_id": self.tool_call_id,
            "name": self.name,
            "arguments": self.arguments,
        }


@dataclass
class HermesMessage(MemoryMessage):
    """Hermes 特定消息格式"""
    tool_calls: Optional[List[HermesToolCall]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.tool_calls:
            base["tool_calls"] = [tc.to_dict() for tc in self.tool_calls]
        if self.tool_results:
            base["tool_results"] = self.tool_results
        return base


class HermesAdapter(AdapterBase):
    """Hermes Agent 适配器"""
    
    # Hermes 协议版本
    PROTOCOL_VERSION = "1.0"
    
    # 默认工具集
    DEFAULT_TOOLSETS = [
        "terminal",
        "file",
        "web",
        "memory",
        "delegate_task",
    ]
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._process: Optional[subprocess.Popen] = None
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._session_id: Optional[str] = None
        self._pending_requests: Dict[str, asyncio.Future] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Hermes Agent
        
        通过 stdio 启动 Hermes CLI 或连接到现有进程。
        """
        try:
            # 获取 Hermes CLI 路径
            hermes_path = self.config.metadata.get("hermes_path", "hermes")
            
            # 启动 Hermes 进程
            self._process = subprocess.Popen(
                [hermes_path, "--acp", "--stdio"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            
            # 等待连接就绪
            await asyncio.sleep(0.5)
            
            if self._process.poll() is not None:
                stderr = self._process.stderr.read() if self._process.stderr else ""
                return AdapterResponse.error(f"Failed to start Hermes: {stderr}")
            
            # 生成会话ID
            import uuid
            self._session_id = str(uuid.uuid4())
            
            # 发送初始化消息
            init_msg = {
                "jsonrpc": "2.0",
                "id": "init-001",
                "method": "initialize",
                "params": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "sessionId": self._session_id,
                    "capabilities": {
                        "tools": self.DEFAULT_TOOLSETS,
                        "streaming": True,
                    },
                },
            }
            
            self._send_json(init_msg)
            
            # 等待初始化响应
            response = await self._receive_json(timeout=10)
            
            if response.get("error"):
                return AdapterResponse.error(f"Initialization failed: {response['error']}")
            
            self._update_status(AdapterStatus.CONNECTED)
            self._connection_id = self._session_id
            
            return AdapterResponse.ok({
                "session_id": self._session_id,
                "protocol_version": self.PROTOCOL_VERSION,
                "toolsets": self.DEFAULT_TOOLSETS,
            })
            
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 Hermes 连接"""
        try:
            if self._process:
                # 发送关闭消息
                close_msg = {
                    "jsonrpc": "2.0",
                    "id": "close-001",
                    "method": "shutdown",
                }
                self._send_json(close_msg)
                
                # 等待进程退出
                await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(None, self._process.wait),
                    timeout=5,
                )
                
                if self._process.stdout:
                    self._process.stdout.close()
                if self._process.stderr:
                    self._process.stderr.close()
                
                self._process = None
            
            self._update_status(AdapterStatus.CLOSED)
            self._session_id = None
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Hermes"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 转换为 Hermes 消息格式
            hermes_msg = HermesMessage(
                message_id=message.message_id,
                content=message.content,
                role=message.role,
                timestamp=message.timestamp,
                metadata=message.metadata,
            )
            
            # 构建请求
            request = {
                "jsonrpc": "2.0",
                "id": f"msg-{self._message_count + 1}",
                "method": "message",
                "params": {
                    "sessionId": self._session_id,
                    "message": hermes_msg.to_dict(),
                    "toolsets": self.DEFAULT_TOOLSETS,
                },
            }
            
            self._send_json(request)
            self._increment_message_count()
            
            # 等待响应
            response = await self._receive_json(timeout=self.config.timeout)
            
            if response.get("error"):
                self._increment_error_count()
                return AdapterResponse.error(response["error"]["message"])
            
            return AdapterResponse.ok(
                response.get("result", {}),
                {"request_id": request["id"]},
            )
            
        except asyncio.TimeoutError:
            self._increment_error_count()
            return AdapterResponse.error("Request timeout")
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 Hermes 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            while self._status == AdapterStatus.CONNECTED and self._process:
                # 读取一行输出
                line = await asyncio.get_event_loop().run_in_executor(
                    None, self._process.stdout.readline
                )
                
                if not line:
                    break
                
                try:
                    data = json.loads(line.strip())
                    
                    # 解析为 MemoryMessage
                    if "result" in data and "message" in data.get("result", {}):
                        msg_data = data["result"]["message"]
                        msg = MemoryMessage.from_dict(msg_data)
                        self._increment_message_count()
                        yield msg
                    
                    # 处理工具调用结果
                    elif "result" in data and "tool_results" in data.get("result", {}):
                        # 工具结果，不直接作为消息返回
                        pass
                    
                except json.JSONDecodeError:
                    continue
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            request = {
                "jsonrpc": "2.0",
                "id": f"context-{context_id}",
                "method": "getContext",
                "params": {
                    "sessionId": self._session_id,
                    "contextId": context_id,
                },
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=self.config.timeout)
            
            if response.get("error"):
                return AdapterResponse.error(response["error"]["message"])
            
            result = response.get("result", {})
            context = MemoryContext(
                context_id=result.get("context_id", context_id),
                messages=[MemoryMessage.from_dict(m) for m in result.get("messages", [])],
                namespace=result.get("namespace", ""),
                domain=result.get("domain", ""),
                layer=result.get("layer", "l1"),
                metadata=result.get("metadata", {}),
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
            request = {
                "jsonrpc": "2.0",
                "id": f"update-{context.context_id}",
                "method": "updateContext",
                "params": {
                    "sessionId": self._session_id,
                    "context": context.to_dict(),
                },
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=self.config.timeout)
            
            if response.get("error"):
                return AdapterResponse.error(response["error"]["message"])
            
            return AdapterResponse.ok(response.get("result", {}))
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def _send_json(self, data: Dict[str, Any]):
        """发送 JSON 消息"""
        if self._process and self._process.stdin:
            message = json.dumps(data) + "\n"
            self._process.stdin.write(message)
            self._process.stdin.flush()
    
    async def _receive_json(self, timeout: int = 30) -> Dict[str, Any]:
        """接收 JSON 响应"""
        loop = asyncio.get_event_loop()
        
        def read_line():
            if self._process and self._process.stdout:
                return self._process.stdout.readline()
            return None
        
        try:
            line = await asyncio.wait_for(
                loop.run_in_executor(None, read_line),
                timeout=timeout,
            )
            
            if line:
                return json.loads(line.strip())
            return {}
            
        except asyncio.TimeoutError:
            return {"error": {"message": "Timeout"}}
    
    async def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> AdapterResponse:
        """
        执行工具调用
        
        Args:
            tool_name: 工具名称
            arguments: 工具参数
            
        Returns:
            AdapterResponse
        """
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            request = {
                "jsonrpc": "2.0",
                "id": f"tool-{tool_name}-{self._message_count}",
                "method": "executeTool",
                "params": {
                    "sessionId": self._session_id,
                    "toolName": tool_name,
                    "arguments": arguments,
                },
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=self.config.timeout)
            
            if response.get("error"):
                return AdapterResponse.error(response["error"]["message"])
            
            return AdapterResponse.ok(response.get("result", {}))
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Tool execution error: {str(e)}")


def create_hermes_adapter(
    hermes_path: str = "hermes",
    model: Optional[str] = None,
    timeout: int = 30,
    **kwargs,
) -> HermesAdapter:
    """
    创建 Hermes 适配器实例
    
    Args:
        hermes_path: Hermes CLI 路径
        model: 模型名称
        timeout: 超时时间
        **kwargs: 额外配置
        
    Returns:
        HermesAdapter
    """
    config = AdapterConfig(
        adapter_name="hermes",
        model=model,
        timeout=timeout,
        metadata={
            "hermes_path": hermes_path,
            **kwargs,
        },
    )
    return HermesAdapter(config)
