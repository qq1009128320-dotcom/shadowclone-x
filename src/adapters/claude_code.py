"""
影分身Agent记忆协同系统 - Claude Code 适配器

适配 Claude Code CLI 的记忆协议。
Claude Code 是 Anthropic 的 CLI 工具，支持 MCP 和工具调用。

协议特性：
- Claude Code CLI (stdio 通信)
- MCP (Model Context Protocol) 集成
- 工具调用 (Tool Use)
- 代码编辑 (Code Editing)
- 会话管理 (Session Management)
"""

import json
import subprocess
import asyncio
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass, field
import hashlib

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)


@dataclass
class ClaudeCodeToolCall:
    """Claude Code 工具调用"""
    tool_call_id: str
    name: str
    input: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.tool_call_id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.input),
            },
        }


@dataclass
class ClaudeCodeMessage(MemoryMessage):
    """Claude Code 特定消息格式"""
    tool_calls: Optional[List[ClaudeCodeToolCall]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None
    stop_reason: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.tool_calls:
            base["tool_calls"] = [tc.to_dict() for tc in self.tool_calls]
        if self.tool_results:
            base["tool_results"] = self.tool_results
        if self.stop_reason:
            base["stop_reason"] = self.stop_reason
        return base


class ClaudeCodeAdapter(AdapterBase):
    """Claude Code 适配器"""
    
    DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._process: Optional[subprocess.Popen] = None
        self._session_id: Optional[str] = None
        self._conversation_history: List[Dict[str, Any]] = []
        self._pending_tool_calls: Dict[str, Dict[str, Any]] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Claude Code CLI
        
        通过 stdio 启动 Claude Code 进程。
        """
        try:
            # 获取 Claude Code CLI 路径
            claude_code_path = self.config.metadata.get("claude_code_path", "claude")
            
            # 启动 Claude Code 进程
            self._process = subprocess.Popen(
                [claude_code_path, "--acp", "--stdio"],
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
                return AdapterResponse.error(f"Failed to start Claude Code: {stderr}")
            
            # 生成会话ID
            self._session_id = hashlib.sha256(
                f"{datetime.now().isoformat()}".encode()
            ).hexdigest()[:16]
            
            # 发送初始化消息
            init_msg = {
                "jsonrpc": "2.0",
                "id": "init-001",
                "method": "initialize",
                "params": {
                    "protocolVersion": "1.0",
                    "sessionId": self._session_id,
                    "capabilities": {
                        "tools": True,
                        "streaming": True,
                        "code_editing": True,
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
                "model": self.config.model or self.DEFAULT_MODEL,
                "connection_id": self._connection_id,
            })
            
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 Claude Code 连接"""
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
            
            self._conversation_history.clear()
            self._pending_tool_calls.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._session_id = None
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Claude Code"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 转换为 Claude Code 消息
            cc_msg = ClaudeCodeMessage(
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
                    "message": cc_msg.to_dict(),
                },
            }
            
            self._send_json(request)
            self._increment_message_count()
            
            # 添加到历史
            self._conversation_history.append({
                "role": message.role,
                "content": message.content,
            })
            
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
        """接收 Claude Code 消息流"""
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
                    
                    # 处理工具调用
                    elif "result" in data and "tool_calls" in data.get("result", {}):
                        # 工具调用，等待结果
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
            messages = [MemoryMessage.from_dict(m) for m in self._conversation_history]
            
            context = MemoryContext(
                context_id=context_id,
                messages=messages,
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "session_id": self._session_id,
                    "total_messages": len(messages),
                    "model": self.config.model or self.DEFAULT_MODEL,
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
            # 更新对话历史
            self._conversation_history = [
                {"role": m.role, "content": m.content}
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
        """执行工具调用"""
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
    
    def clear_history(self):
        """清空对话历史"""
        self._conversation_history.clear()


def create_claude_code_adapter(
    claude_code_path: str = "claude",
    model: Optional[str] = None,
    timeout: int = 30,
    **kwargs,
) -> ClaudeCodeAdapter:
    """
    创建 Claude Code 适配器实例
    
    Args:
        claude_code_path: Claude Code CLI 路径
        model: Claude 模型名称
        timeout: 超时时间
        **kwargs: 额外配置
    
    Returns:
        ClaudeCodeAdapter
    """
    config = AdapterConfig(
        adapter_name="claude_code",
        model=model,
        timeout=timeout,
        metadata={
            "claude_code_path": claude_code_path,
            **kwargs,
        },
    )
    return ClaudeCodeAdapter(config)
