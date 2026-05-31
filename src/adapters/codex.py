"""
影分身Agent记忆协同系统 - Codex 适配器

适配 OpenAI Codex CLI 的记忆协议。
Codex 是 OpenAI 的代码生成模型，支持 CLI 工具。

协议特性：
- Codex CLI (stdio 通信)
- 代码生成 (Code Generation)
- 代码补全 (Code Completion)
- 代码解释 (Code Explanation)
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
class CodexCodeBlock:
    """Codex 代码块"""
    language: str
    content: str
    start_line: int = 0
    end_line: Optional[int] = None


@dataclass
class CodexMessage(MemoryMessage):
    """Codex 特定消息格式"""
    code_blocks: Optional[List[CodexCodeBlock]] = None
    completion_type: Optional[str] = None  # "generate", "complete", "explain"
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        if self.code_blocks:
            base["code_blocks"] = [
                {"language": cb.language, "content": cb.content}
                for cb in self.code_blocks
            ]
        if self.completion_type:
            base["completion_type"] = self.completion_type
        return base


class CodexAdapter(AdapterBase):
    """Codex 适配器"""
    
    DEFAULT_MODEL = "codex-plus"
    
    def __init__(self, config: AdapterConfig):
        super().__init__(config)
        self._process: Optional[subprocess.Popen] = None
        self._session_id: Optional[str] = None
        self._conversation_history: List[Dict[str, Any]] = []
        self._generated_codes: List[CodexCodeBlock] = []
    
    async def connect(self) -> AdapterResponse:
        """
        连接 Codex CLI
        
        通过 stdio 启动 Codex 进程。
        """
        try:
            # 获取 Codex CLI 路径
            codex_path = self.config.metadata.get("codex_path", "codex")
            
            # 启动 Codex 进程
            self._process = subprocess.Popen(
                [codex_path, "--stdio"],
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
                return AdapterResponse.error(f"Failed to start Codex: {stderr}")
            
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
                    "model": self.config.model or self.DEFAULT_MODEL,
                    "capabilities": {
                        "code_generation": True,
                        "code_completion": True,
                        "code_explanation": True,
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
        """断开 Codex 连接"""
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
            self._generated_codes.clear()
            self._update_status(AdapterStatus.CLOSED)
            self._session_id = None
            self._connection_id = None
            
            return AdapterResponse.ok({"status": "disconnected"})
            
        except Exception as e:
            self._increment_error_count()
            return AdapterResponse.error(f"Disconnect error: {str(e)}")
    
    async def send_message(self, message: MemoryMessage) -> AdapterResponse:
        """发送消息到 Codex"""
        if self._status != AdapterStatus.CONNECTED:
            return AdapterResponse.error("Not connected")
        
        try:
            # 转换为 Codex 消息
            codex_msg = CodexMessage(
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
                    "message": codex_msg.to_dict(),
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
        """接收 Codex 消息流"""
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
                    
                    # 处理代码块
                    elif "result" in data and "code_blocks" in data.get("result", {}):
                        # 代码块，保存到生成代码列表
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
                    "generated_codes": len(self._generated_codes),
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
    
    def add_generated_code(self, code_block: CodexCodeBlock):
        """添加生成的代码块"""
        self._generated_codes.append(code_block)
    
    def get_generated_codes(self) -> List[CodexCodeBlock]:
        """获取所有生成的代码块"""
        return self._generated_codes.copy()
    
    def clear_generated_codes(self):
        """清空生成的代码"""
        self._generated_codes.clear()
    
    def clear_history(self):
        """清空对话历史"""
        self._conversation_history.clear()


def create_codex_adapter(
    codex_path: str = "codex",
    model: Optional[str] = None,
    timeout: int = 30,
    **kwargs,
) -> CodexAdapter:
    """
    创建 Codex 适配器实例
    
    Args:
        codex_path: Codex CLI 路径
        model: Codex 模型名称
        timeout: 超时时间
        **kwargs: 额外配置
    
    Returns:
        CodexAdapter
    """
    config = AdapterConfig(
        adapter_name="codex",
        model=model,
        timeout=timeout,
        metadata={
            "codex_path": codex_path,
            **kwargs,
        },
    )
    return CodexAdapter(config)
