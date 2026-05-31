"""
影分身Agent记忆协同系统 - 跨平台适配器单元测试
"""

import pytest
from datetime import datetime, timezone

from src.adapters import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
    HermesAdapter, ClaudeAdapter, OpenAIAdapter,
    AdapterFactory,
    create_adapter, get_available_adapters,
)


class TestAdapterConfig:
    """适配器配置测试"""
    
    def test_config_defaults(self):
        """测试配置默认值"""
        config = AdapterConfig(adapter_name="test")
        
        assert config.adapter_name == "test"
        assert config.api_key is None
        assert config.timeout == 30
        assert config.max_retries == 3
    
    def test_config_from_dict(self):
        """测试从字典创建配置"""
        data = {
            "adapter_name": "hermes",
            "api_key": "test-key",
            "model": "gpt-4",
            "timeout": 60,
            "metadata": {"key": "value"},
        }
        
        config = AdapterConfig.from_dict(data)
        
        assert config.adapter_name == "hermes"
        assert config.api_key == "test-key"
        assert config.model == "gpt-4"
        assert config.timeout == 60
        assert config.metadata["key"] == "value"
    
    def test_config_to_dict(self):
        """测试配置转字典"""
        config = AdapterConfig(
            adapter_name="test",
            api_key="secret",
            model="model-x",
            timeout=45,
        )
        
        data = config.to_dict()
        
        assert data["adapter_name"] == "test"
        assert data["api_key"] == "secret"
        assert data["model"] == "model-x"
        assert data["timeout"] == 45


class TestMemoryMessage:
    """记忆消息测试"""
    
    def test_message_creation(self):
        """测试消息创建"""
        now = datetime.now(timezone.utc)
        msg = MemoryMessage(
            message_id="msg-001",
            content="Hello, world!",
            role="user",
            timestamp=now,
        )
        
        assert msg.message_id == "msg-001"
        assert msg.content == "Hello, world!"
        assert msg.role == "user"
        assert msg.timestamp == now
    
    def test_message_from_dict(self):
        """测试从字典创建消息"""
        data = {
            "message_id": "msg-002",
            "content": "Test content",
            "role": "assistant",
            "timestamp": "2026-05-31T12:00:00Z",
            "metadata": {"source": "test"},
        }
        
        msg = MemoryMessage.from_dict(data)
        
        assert msg.message_id == "msg-002"
        assert msg.content == "Test content"
        assert msg.role == "assistant"
        assert msg.metadata["source"] == "test"
    
    def test_message_to_dict(self):
        """测试消息转字典"""
        now = datetime.now(timezone.utc)
        msg = MemoryMessage(
            message_id="msg-003",
            content="Content",
            role="system",
            timestamp=now,
            metadata={"key": "value"},
        )
        
        data = msg.to_dict()
        
        assert data["message_id"] == "msg-003"
        assert data["content"] == "Content"
        assert data["role"] == "system"
        assert data["metadata"]["key"] == "value"


class TestMemoryContext:
    """记忆上下文测试"""
    
    def test_context_creation(self):
        """测试上下文创建"""
        ctx = MemoryContext(
            context_id="ctx-001",
            messages=[],
            namespace="test-ns",
            domain="test-domain",
            layer="l1",
        )
        
        assert ctx.context_id == "ctx-001"
        assert ctx.namespace == "test-ns"
        assert ctx.domain == "test-domain"
        assert ctx.layer == "l1"
        assert ctx.get_last_message() is None
    
    def test_context_with_messages(self):
        """测试带消息的上下文"""
        msg = MemoryMessage(
            message_id="msg-001",
            content="Test",
            role="user",
            timestamp=datetime.now(timezone.utc),
        )
        
        ctx = MemoryContext(
            context_id="ctx-002",
            messages=[msg],
            namespace="test-ns",
            domain="test-domain",
            layer="l2",
        )
        
        assert ctx.get_last_message() == msg
        assert len(ctx.messages) == 1
    
    def test_context_to_dict(self):
        """测试上下文转字典"""
        msg = MemoryMessage(
            message_id="msg-001",
            content="Test",
            role="user",
            timestamp=datetime.now(timezone.utc),
        )
        
        ctx = MemoryContext(
            context_id="ctx-003",
            messages=[msg],
            namespace="test-ns",
            domain="test-domain",
            layer="l1",
            metadata={"extra": "data"},
        )
        
        data = ctx.to_dict()
        
        assert data["context_id"] == "ctx-003"
        assert data["namespace"] == "test-ns"
        assert data["messages"][0]["content"] == "Test"


class TestAdapterResponse:
    """适配器响应测试"""
    
    def test_ok_response(self):
        """测试成功响应"""
        response = AdapterResponse.ok({"key": "value"})
        
        assert response.success is True
        assert response.data == {"key": "value"}
        assert response.error is None
    
    def test_error_response(self):
        """测试错误响应"""
        response = AdapterResponse.error("Something went wrong")
        
        assert response.success is False
        assert response.data is None
        assert response.error == "Something went wrong"
    
    def test_response_with_metadata(self):
        """测试带元数据的响应"""
        response = AdapterResponse.ok(
            {"result": "ok"},
            metadata={"request_id": "req-001"},
        )
        
        assert response.metadata["request_id"] == "req-001"


class TestAdapterFactory:
    """适配器工厂测试"""
    
    def test_list_adapters(self):
        """测试列出适配器"""
        adapters = AdapterFactory.list_adapters()
        
        assert "hermes" in adapters
        assert "claude" in adapters
        assert "openai" in adapters
    
    def test_get_available_adapters(self):
        """测试获取可用适配器"""
        adapters = get_available_adapters()
        
        assert len(adapters) >= 3
    
    def test_create_hermes_adapter(self):
        """测试创建 Hermes 适配器"""
        adapter = AdapterFactory.create(
            "hermes",
            hermes_path="/usr/local/bin/hermes",
            timeout=60,
        )
        
        assert isinstance(adapter, HermesAdapter)
        assert adapter.config.adapter_name == "hermes"
        assert adapter.config.metadata["hermes_path"] == "/usr/local/bin/hermes"
    
    def test_create_claude_adapter(self):
        """测试创建 Claude 适配器"""
        adapter = AdapterFactory.create(
            "claude",
            api_key="test-key",
            model="claude-3-5-sonnet-20241022",
        )
        
        assert isinstance(adapter, ClaudeAdapter)
        assert adapter.config.api_key == "test-key"
        assert adapter.config.model == "claude-3-5-sonnet-20241022"
    
    def test_create_openai_adapter(self):
        """测试创建 OpenAI 适配器"""
        adapter = AdapterFactory.create(
            "openai",
            api_key="test-key",
            model="gpt-4o",
        )
        
        assert isinstance(adapter, OpenAIAdapter)
        assert adapter.config.api_key == "test-key"
        assert adapter.config.model == "gpt-4o"
    
    def test_create_unknown_adapter(self):
        """测试创建未知适配器"""
        with pytest.raises(ValueError, match="Unknown adapter"):
            AdapterFactory.create("unknown_adapter")
    
    def test_create_with_default_config(self):
        """测试使用默认配置创建适配器"""
        adapter = AdapterFactory.create("hermes")
        
        assert isinstance(adapter, HermesAdapter)
        assert adapter.config.timeout == 30
    
    def test_adapter_class_retrieval(self):
        """测试获取适配器类"""
        cls = AdapterFactory.get_adapter_class("claude")
        
        assert cls == ClaudeAdapter


class TestAdapterStatus:
    """适配器状态测试"""
    
    def test_status_values(self):
        """测试状态枚举值"""
        assert AdapterStatus.DISCONNECTED.value == "disconnected"
        assert AdapterStatus.CONNECTING.value == "connecting"
        assert AdapterStatus.CONNECTED.value == "connected"
        assert AdapterStatus.ERROR.value == "error"
        assert AdapterStatus.CLOSED.value == "closed"


class TestHermesAdapter:
    """Hermes 适配器测试（模拟）"""
    
    def test_hermes_adapter_creation(self):
        """测试 Hermes 适配器创建"""
        config = AdapterConfig(
            adapter_name="hermes",
            metadata={"hermes_path": "/usr/bin/hermes"},
        )
        adapter = HermesAdapter(config)
        
        assert adapter.status == AdapterStatus.DISCONNECTED
        assert adapter.config.metadata["hermes_path"] == "/usr/bin/hermes"
    
    def test_hermes_default_toolsets(self):
        """测试 Hermes 默认工具集"""
        assert "terminal" in HermesAdapter.DEFAULT_TOOLSETS
        assert "memory" in HermesAdapter.DEFAULT_TOOLSETS


class TestClaudeAdapter:
    """Claude 适配器测试（模拟）"""
    
    def test_claude_adapter_creation(self):
        """测试 Claude 适配器创建"""
        config = AdapterConfig(
            adapter_name="claude",
            api_key="test-key",
            model="claude-3-5-sonnet-20241022",
        )
        adapter = ClaudeAdapter(config)
        
        assert adapter.status == AdapterStatus.DISCONNECTED
        assert adapter.config.api_key == "test-key"
    
    def test_claude_supported_models(self):
        """测试 Claude 支持模型"""
        assert "claude-3-5-sonnet-20241022" in ClaudeAdapter.SUPPORTED_MODELS
        assert "claude-3-opus-20240229" in ClaudeAdapter.SUPPORTED_MODELS
    
    def test_claude_default_model(self):
        """测试 Claude 默认模型"""
        assert ClaudeAdapter.DEFAULT_MODEL == "claude-3-5-sonnet-20241022"


class TestOpenAIAdapter:
    """OpenAI 适配器测试（模拟）"""
    
    def test_openai_adapter_creation(self):
        """测试 OpenAI 适配器创建"""
        config = AdapterConfig(
            adapter_name="openai",
            api_key="test-key",
            model="gpt-4o",
        )
        adapter = OpenAIAdapter(config)
        
        assert adapter.status == AdapterStatus.DISCONNECTED
        assert adapter.config.api_key == "test-key"
    
    def test_openai_supported_models(self):
        """测试 OpenAI 支持模型"""
        assert "gpt-4o" in OpenAIAdapter.SUPPORTED_MODELS
        assert "gpt-4o-mini" in OpenAIAdapter.SUPPORTED_MODELS
    
    def test_openai_default_model(self):
        """测试 OpenAI 默认模型"""
        assert OpenAIAdapter.DEFAULT_MODEL == "gpt-4o"


class TestAdapterProtocol:
    """适配器协议测试"""
    
    def test_adapter_base_is_abstract(self):
        """测试 AdapterBase 是抽象类"""
        with pytest.raises(TypeError):
            AdapterBase(AdapterConfig(adapter_name="test"))
    
    def test_memory_message_role_validation(self):
        """测试消息角色验证"""
        valid_roles = ["user", "assistant", "system", "tool"]
        
        for role in valid_roles:
            msg = MemoryMessage(
                message_id="test",
                content="test",
                role=role,
                timestamp=datetime.now(timezone.utc),
            )
            assert msg.role == role
    
    def test_adapter_config_metadata(self):
        """测试配置元数据"""
        config = AdapterConfig(
            adapter_name="test",
            metadata={
                "custom_field": "custom_value",
                "nested": {"key": "value"},
            },
        )
        
        assert config.metadata["custom_field"] == "custom_value"
        assert config.metadata["nested"]["key"] == "value"
