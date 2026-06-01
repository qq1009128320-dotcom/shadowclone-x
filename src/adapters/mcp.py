"""
影分身Agent记忆协同系统 - MCP 协议适配器

适配 Model Context Protocol (MCP) 标准协议。
MCP 是一个开放标准，用于 AI 模型与工具/数据源之间的安全通信。

协议特性：
- MCP JSON-RPC 2.0 协议
- 工具注册与发现 (Tools)
- 资源访问 (Resources)
- 提示词模板 (Prompts)
- 通知与事件 (Notifications)
- 进度跟踪 (Progress)
"""

import json
import asyncio
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, AsyncIterator
from dataclasses import dataclass, field
import hashlib
from enum import Enum

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)


class MCPMethod(str, Enum):
    """MCP 方法名"""
    INITIALIZE = "initialize"
    INITIALIZE_RESULT = "initialize"
    NOTIFIED_INITIALIZED = "notifications/initialized"
    TOOLS_LIST = "tools/list"
    TOOLS_CALL = "tools/call"
    RESOURCES_LIST = "resources/list"
    RESOURCES_READ = "resources/read"
    PROMPTS_LIST = "prompts/list"
    PROMPTS_GET = "prompts/get"
    COMPLETION_COMPLETE = "completion/complete"
    LOGGING_SET_LEVEL = "logging/setLevel"


class MCPErrorCode(Enum):
    """MCP 错误码"""
    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603
    TIMEOUT = -32000


@dataclass
class MCPTool:
    """MCP 工具定义"""
    name: str
    description: str
    input_schema: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


@dataclass
class MCPResource:
    """MCP 资源定义"""
    uri: str
    name: str
    description: Optional[str] = None
    mime_type: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        result = {"uri": self.uri, "name": self.name}
        if self.description:
            result["description"] = self.description
        if self.mime_type:
            result["mimeType"] = self.mime_type
        return result


@dataclass
class MCPMessage(MemoryMessage):
    """MCP 特定消息格式"""
    jsonrpc: str = "2.0"
    id: Optional[str] = None
    method: Optional[str] = None
    params: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, Any]] = None
    
    def to_mcp_request(self) -> Dict[str, Any]:
        """转换为 MCP 请求格式"""
        return {
            "jsonrpc": self.jsonrpc,
            "id": self.id,
            "method": self.method,
            "params": self.params,
        }
    
    def to_mcp_response(self) -> Dict[str, Any]:
        """转换为 MCP 响应格式"""
        result = {
            "jsonrpc": self.jsonrpc,
            "id": self.id,
        }
        if self.result is not None:
            result["result"] = self.result
        if self.error is not None:
            result["error"] = self.error
        return result
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base["jsonrpc"] = self.jsonrpc
        if self.id:
            base["id"] = self.id
        if self.method:
            base["method"] = self.method
        if self.params:
            base["params"] = self.params
        if self.result:
            base["result"] = self.result
        if self.error:
            base["error"] = self.error
        return base


@dataclass
class MCPNotification:
    """MCP 通知"""
    method: str
    params: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        result = {"jsonrpc": "2.0", "method": self.method}
        if self.params:
            result["params"] = self.params
        return result


class MCPAdapter(AdapterBase):
    """MCP 协议适配器"""
    
    PROTOCOL_VERSION = "1.0"
    MCP_VERSION = "2024-11-05"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._transport: Optional[Any] = None  # stdio, SSE, or WebSocket
        self._session_id: Optional[str] = None
        self._server_info: Optional[Dict[str, Any]] = None
        self._tools: List[MCPTool] = []
        self._resources: List[MCPResource] = []
        self._prompts: List[Dict[str, Any]] = []
        self._message_queue: asyncio.Queue = asyncio.Queue()
        self._request_id_counter = 0
        self._pending_requests: Dict[str, asyncio.Future] = {}
        self._notification_handlers: Dict[str, callable] = {}
    
    async def connect(self) -> AdapterResponse:
        """
        连接 MCP 服务器
        
        支持三种传输方式：
        1. stdio - 通过子进程启动 MCP 服务器
        2. SSE (Server-Sent Events) - HTTP 长连接
        3. WebSocket - WebSocket 连接
        """
        try:
            transport_type = self.config.metadata.get("transport", "stdio")
            
            if transport_type == "stdio":
                return await self._connect_stdio()
            elif transport_type == "sse":
                return await self._connect_sse()
            elif transport_type == "websocket":
                return await self._connect_websocket()
            else:
                return AdapterResponse.error(f"Unknown transport type: {transport_type}")
                
        except Exception as e:
            self._update_status(AdapterStatus.ERROR)
            self._increment_error_count()
            return AdapterResponse.error(f"Connection error: {str(e)}")
    
    async def _connect_stdio(self) -> AdapterResponse:
        """通过 stdio 连接 MCP 服务器"""
        try:
            import subprocess
            
            # 获取 MCP 服务器命令
            server_command = self.config.metadata.get("server_command")
            
            if not server_command:
                return AdapterResponse.error("MCP server command not provided")
            
            if isinstance(server_command, str):
                server_command = [server_command]
            
            # 启动子进程
            self._transport = subprocess.Popen(
                server_command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            
            # 生成会话 ID
            self._session_id = hashlib.sha256(
                f"{datetime.now().isoformat()}".encode()
            ).hexdigest()[:16]
            
            # 发送 initialize 请求
            init_msg = MCPMessage(
                jsonrpc="2.0",
                id=f"init-{self._session_id}",
                method=MCPMethod.INITIALIZE.value,
                params={
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {},
                        "resources": {},
                        "prompts": {},
                    },
                    "clientInfo": {
                        "name": "shadowclone-mcp-client",
                        "version": "0.2.0",
                    },
                },
            )
            
            self._send_json(init_msg.to_mcp_request())
            
            # 等待 initialize 响应
            response = await self._receive_json(timeout=10)
            
            if "error" in response:
                return AdapterResponse.error(f"Initialize failed: {response['error']}")
            
            # 解析服务器信息
            result = response.get("result", {})
            self._server_info = {
                "protocolVersion": result.get("protocolVersion"),
                "serverInfo": result.get("serverInfo"),
                "capabilities": result.get("capabilities", {}),
            }
            
            # 发送 initialized 通知
            initialized_notification = MCPNotification(
                method=MCPMethod.NOTIFIED_INITIALIZED.value,
            )
            self._send_json(initialized_notification.to_dict())
            
            self._update_status(AdapterStatus.CONNECTED)
            self._connection_id = self._session_id
            
            # 获取工具列表
            await self._refresh_tools()
            
            return AdapterResponse.ok({
                "session_id": self._session_id,
                "server_info": self._server_info,
                "transport": "stdio",
            })
            
        except Exception as e:
            return AdapterResponse.error(f"stdio connection error: {str(e)}")
    
    async def _connect_sse(self) -> AdapterResponse:
        """通过 SSE 连接 MCP 服务器"""
        try:
            import httpx
            
            sse_url = self.config.metadata.get("sse_url")
            
            if not sse_url:
                return AdapterResponse.error("SSE URL not provided")
            
            # 创建 HTTP 客户端
            self._transport = httpx.AsyncClient(timeout=self.config.timeout)
            
            # 发送 initialize 请求
            init_msg = MCPMessage(
                jsonrpc="2.0",
                id="init-sse",
                method=MCPMethod.INITIALIZE.value,
                params={
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "shadowclone-mcp-client",
                        "version": "0.2.0",
                    },
                },
            )
            
            response = await self._transport.post(
                sse_url,
                json=init_msg.to_mcp_request(),
            )
            
            if response.status_code != 200:
                return AdapterResponse.error(f"SSE connection failed: {response.status_code}")
            
            result = response.json().get("result", {})
            self._server_info = {
                "protocolVersion": result.get("protocolVersion"),
                "serverInfo": result.get("serverInfo"),
            }
            
            self._update_status(AdapterStatus.CONNECTED)
            self._connection_id = hashlib.sha256(sse_url.encode()).hexdigest()[:16]
            
            return AdapterResponse.ok({
                "connection_id": self._connection_id,
                "transport": "sse",
                "sse_url": sse_url,
            })
            
        except ImportError:
            return AdapterResponse.error("httpx not installed. Run: pip install httpx")
        except Exception as e:
            return AdapterResponse.error(f"SSE connection error: {str(e)}")
    
    async def _connect_websocket(self) -> AdapterResponse:
        """通过 WebSocket 连接 MCP 服务器"""
        try:
            import websockets
            
            ws_url = self.config.metadata.get("websocket_url")
            
            if not ws_url:
                return AdapterResponse.error("WebSocket URL not provided")
            
            # 建立 WebSocket 连接
            self._transport = await websockets.connect(ws_url)
            
            # 发送 initialize 请求
            init_msg = MCPMessage(
                jsonrpc="2.0",
                id="init-ws",
                method=MCPMethod.INITIALIZE.value,
                params={
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "shadowclone-mcp-client",
                        "version": "0.2.0",
                    },
                },
            )
            
            await self._transport.send(json.dumps(init_msg.to_mcp_request()))
            
            # 等待响应
            response_str = await asyncio.wait_for(
                self._transport.recv(),
                timeout=10,
            )
            response = json.loads(response_str)
            
            if "error" in response:
                return AdapterResponse.error(f"Initialize failed: {response['error']}")
            
            self._update_status(AdapterStatus.CONNECTED)
            self._connection_id = hashlib.sha256(ws_url.encode()).hexdigest()[:16]
            
            return AdapterResponse.ok({
                "connection_id": self._connection_id,
                "transport": "websocket",
                "websocket_url": ws_url,
            })
            
        except ImportError:
            return AdapterResponse.error("websockets not installed. Run: pip install websockets")
        except Exception as e:
            return AdapterResponse.error(f"WebSocket connection error: {str(e)}")
    
    async def disconnect(self) -> AdapterResponse:
        """断开 MCP 连接"""
        try:
            if self._transport:
                if hasattr(self._transport, 'close'):
                    await self._transport.close()
                elif hasattr(self._transport, 'terminate'):
                    self._transport.terminate()
                    self._transport.wait()
            
            self._transport = None
            self._session_id = None
            self._server_info = None
            self._tools.clear()
            self._resources.clear()
            self._prompts.clear()
            self._pending_requests.clear()
            
            self._update_status(AdapterStatus.CLOSED)
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送 MCP 请求"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 生成请求 ID
            self._request_id_counter += 1
            request_id = f"req-{self._request_id_counter}"
            
            # 创建 MCP 消息
            mcp_msg = MCPMessage(
                jsonrpc="2.0",
                id=request_id,
                method=message.metadata.get("method"),
                params=message.metadata.get("params"),
            )
            
            # 发送请求
            self._send_json(mcp_msg.to_mcp_request())
            
            # 等待响应
            response = await self._receive_json(timeout=self.config.timeout)
            
            if "error" in response:
                self._increment_error_count()
                return AdapterResponse.error(response["error"].get("message", "Unknown error"))
            
            self._increment_message_count()
            
            return AdapterResponse.ok(
                response.get("result"),
                {"request_id": request_id},
            )
            
        except asyncio.TimeoutError:
            self._increment_error_count()
            return AdapterResponse.error("Request timeout")
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Send error: {str(e)}")
    
    async def receive_message(self) -> AsyncIterator[MemoryMessage]:
        """接收 MCP 消息流"""
        if self._status != AdapterStatus.CONNECTED:
            return
        
        try:
            while self._status == AdapterStatus.CONNECTED:
                try:
                    msg = await asyncio.wait_for(
                        self._message_queue.get(),
                        timeout=1.0,
                    )
                    yield msg
                except asyncio.TimeoutError:
                    continue
                    
        except Exception:
            pass
    
    async def get_context(self, context_id: str) -> AdapterResponse:
        """获取记忆上下文"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            context = MemoryContext(
                context_id=context_id,
                messages=[],
                namespace=self.config.metadata.get("namespace", "default"),
                domain=self.config.metadata.get("domain", "default"),
                layer="l1",
                metadata={
                    "server_info": self._server_info,
                    "tools_count": len(self._tools),
                    "resources_count": len(self._resources),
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
            self.config.metadata["namespace"] = context.namespace
            self.config.metadata["domain"] = context.domain
            
            return AdapterResponse.ok({
                "status": "updated",
                "context_id": context.context_id,
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Update context error: {str(e)}")
    
    def _send_json(self, data: Dict[str, Any]):
        """发送 JSON 消息"""
        if self._transport:
            if hasattr(self._transport, 'stdin') and self._transport.stdin:
                message = json.dumps(data) + "\n"
                self._transport.stdin.write(message)
                self._transport.stdin.flush()
            elif hasattr(self._transport, 'send'):
                asyncio.create_task(self._transport.send(json.dumps(data)))
    
    async def _receive_json(self, timeout: int = 30) -> Dict[str, Any]:
        """接收 JSON 响应"""
        if self._transport:
            if hasattr(self._transport, 'stdout') and self._transport.stdout:
                loop = asyncio.get_event_loop()
                
                def read_line():
                    return self._transport.stdout.readline()
                
                try:
                    line = await asyncio.wait_for(
                        loop.run_in_executor(None, read_line),
                        timeout=timeout,
                    )
                    if line:
                        return json.loads(line.strip())
                except asyncio.TimeoutError:
                    pass
            elif hasattr(self._transport, 'recv'):
                try:
                    message = await asyncio.wait_for(
                        self._transport.recv(),
                        timeout=timeout,
                    )
                    return json.loads(message)
                except asyncio.TimeoutError:
                    pass
        
        return {"error": {"code": MCPErrorCode.TIMEOUT.value, "message": "Timeout"}}
    
    async def _refresh_tools(self):
        """刷新工具列表"""
        try:
            request_id = f"tools-{self._request_id_counter}"
            
            request = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": MCPMethod.TOOLS_LIST.value,
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=10)
            
            if "result" in response:
                tools_data = response["result"].get("tools", [])
                self._tools = [
                    MCPTool(
                        name=t["name"],
                        description=t.get("description", ""),
                        input_schema=t.get("inputSchema", {}),
                    )
                    for t in tools_data
                ]
                
        except Exception:
            pass
    
    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> AdapterResponse:
        """调用 MCP 工具"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 检查工具是否存在
            tool_exists = any(t.name == tool_name for t in self._tools)
            if not tool_exists:
                return AdapterResponse.error(f"Tool not found: {tool_name}")
            
            self._request_id_counter += 1
            request_id = f"tool-{self._request_id_counter}"
            
            request = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": MCPMethod.TOOLS_CALL.value,
                "params": {
                    "name": tool_name,
                    "arguments": arguments,
                },
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=self.config.timeout)
            
            if "error" in response:
                self._increment_error_count()
                return AdapterResponse.error(response["error"].get("message", "Tool execution failed"))
            
            result = response.get("result", {})
            
            return AdapterResponse.ok({
                "content": result.get("content", []),
                "isError": result.get("isError", False),
            }, {"request_id": request_id})
            
        except asyncio.TimeoutError:
            self._increment_error_count()
            return AdapterResponse.error("Tool call timeout")
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Tool call error: {str(e)}")
    
    async def read_resource(self, uri: str) -> AdapterResponse:
        """读取 MCP 资源"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            request = {
                "jsonrpc": "2.0",
                "id": f"resource-{self._request_id_counter}",
                "method": MCPMethod.RESOURCES_READ.value,
                "params": {"uri": uri},
            }
            
            self._send_json(request)
            response = await self._receive_json(timeout=10)
            
            if "error" in response:
                return AdapterResponse.error(response["error"].get("message", "Resource read failed"))
            
            result = response.get("result", {})
            
            return AdapterResponse.ok({
                "contents": result.get("contents", []),
            })
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Resource read error: {str(e)}")
    
    def list_tools(self) -> List[Dict[str, Any]]:
        """列出所有可用工具"""
        return [t.to_dict() for t in self._tools]
    
    def list_resources(self) -> List[Dict[str, Any]]:
        """列出所有可用资源"""
        return [r.to_dict() for r in self._resources]
    
    def register_notification_handler(self, method: str, handler: callable):
        """注册通知处理器"""
        self._notification_handlers[method] = handler
    
    def get_server_info(self) -> Optional[Dict[str, Any]]:
        """获取服务器信息"""
        return self._server_info.copy() if self._server_info else None


def create_mcp_adapter(
    server_command: Optional[List[str]] = None,
    transport: str = "stdio",
    sse_url: Optional[str] = None,
    websocket_url: Optional[str] = None,
    **kwargs,
) -> MCPAdapter:
    """
    创建 MCP 适配器实例
    
    Args:
        server_command: MCP 服务器命令（stdio 模式）
        transport: 传输方式 (stdio, sse, websocket)
        sse_url: SSE 端点 URL
        websocket_url: WebSocket URL
        **kwargs: 额外配置
    
    Returns:
        MCPAdapter
    """
    config = AdapterConfig(
        adapter_name="mcp",
        metadata={
            "server_command": server_command,
            "transport": transport,
            "sse_url": sse_url,
            "websocket_url": websocket_url,
            **kwargs,
        },
    )
    return MCPAdapter(config)
