"""
影分身Agent记忆协同系统 - 命令行工具

用法:
    shadowclone init              初始化记忆池
    shadowclone write             写入记忆
    shadowclone search            搜索记忆
    shadowclone stats             查看统计
    shadowclone rebuild           重建索引
    shadowclone adapter list      列出可用适配器
    shadowclone adapter create    创建适配器实例
    shadowclone adapter test      测试适配器连接
    shadowclone adapter info      查看适配器详情
"""

import argparse
import json
import sys
from pathlib import Path
from datetime import datetime

# 添加 src 到路径
current_dir = Path(__file__).parent  # src/cli/
project_root = current_dir.parent.parent  # 项目根目录
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

# 确保项目根目录也在路径中
sys.path.insert(0, str(project_root))

from src.memory_pool import MemoryPool, MemoryLayer
from src.adapters import (
    AdapterFactory, create_adapter, get_available_adapters,
    AdapterStatus,
)


def cmd_init(args):
    """初始化记忆池"""
    db_path = args.db_path or "memory.db"
    pool = MemoryPool(db_path)
    print(f"✓ 记忆池已初始化: {db_path}")
    print(f"  数据库: {db_path}")
    print(f"  索引: {Path(db_path).parent / 'memory_index.faiss'}")


def cmd_write(args):
    """写入记忆"""
    db_path = args.db_path or "memory.db"
    pool = MemoryPool(db_path)
    
    layer = MemoryLayer(args.layer)
    
    entry = pool.write(
        content=args.content,
        layer=layer,
        domain=args.domain,
        namespace=args.namespace,
        source_agent=args.agent,
        tags=args.tags.split(",") if args.tags else None,
        confidence=args.confidence,
    )
    
    print(f"✓ 记忆已写入")
    print(f"  ID: {entry.id}")
    print(f"  层级: {entry.layer.value}")
    print(f"  领域: {entry.domain}")
    print(f"  命名空间: {entry.namespace}")


def cmd_search(args):
    """搜索记忆"""
    db_path = args.db_path or "memory.db"
    pool = MemoryPool(db_path)
    
    results = pool.search(
        query=args.query,
        layer=MemoryLayer(args.layer) if args.layer else None,
        domain=args.domain,
        top_k=args.top_k,
        use_vector=not args.keyword_only,
    )
    
    print(f"找到 {len(results)} 条记忆:")
    for i, entry in enumerate(results, 1):
        print(f"\n{i}. [{entry.layer.value}] {entry.domain}")
        print(f"   ID: {entry.id[:12]}...")
        print(f"   置信度: {entry.confidence:.2f}")
        print(f"   内容: {entry.content[:100]}...")


def cmd_stats(args):
    """查看统计"""
    db_path = args.db_path or "memory.db"
    pool = MemoryPool(db_path)
    
    stats = pool.get_stats()
    
    print("=== 记忆池统计 ===")
    print(f"\n存储统计:")
    for key, value in stats["storage"].items():
        print(f"  {key}: {value}")
    
    print(f"\n索引统计:")
    for key, value in stats["index"].items():
        print(f"  {key}: {value}")


def cmd_rebuild(args):
    """重建索引"""
    db_path = args.db_path or "memory.db"
    pool = MemoryPool(db_path)
    
    print("重建 FAISS 索引...")
    pool.index.rebuild()
    print("✓ 索引重建完成")


# ==================== 适配器命令 ====================

def cmd_adapter_list(args):
    """列出可用适配器"""
    adapters = get_available_adapters()
    
    print("=" * 70)
    print(f"影分身系统 - 可用适配器 (共 {len(adapters)} 个)")
    print("=" * 70)
    
    for name, info in adapters.items():
        print(f"\n[{name}]")
        print(f"  描述: {info['description']}")
        print(f"  所需配置: {', '.join(info['required_config']) if info['required_config'] else '无'}")
        if info['default_model']:
            print(f"  默认模型: {info['default_model']}")
    
    print("\n" + "=" * 70)


def cmd_adapter_create(args):
    """创建适配器实例"""
    adapter_name = args.adapter
    
    adapters = get_available_adapters()
    if adapter_name not in adapters:
        print(f"❌ 未知适配器: {adapter_name}")
        print(f"可用适配器: {', '.join(adapters.keys())}")
        sys.exit(1)
    
    # 构建配置
    config_dict = {"adapter_name": adapter_name}
    
    # 从参数添加配置
    if args.api_key:
        config_dict["api_key"] = args.api_key
    if args.model:
        config_dict["model"] = args.model
    if args.timeout:
        config_dict["timeout"] = args.timeout
    
    # 添加额外参数
    if args.extra:
        for extra in args.extra:
            if "=" in extra:
                key, value = extra.split("=", 1)
                config_dict[key] = value
    
    try:
        adapter = create_adapter(adapter_name, **config_dict)
        print(f"✓ 适配器创建成功")
        print(f"  名称: {adapter.config.adapter_name}")
        print(f"  状态: {adapter.status.value}")
        print(f"  类型: {type(adapter).__name__}")
        
        # 输出配置 JSON
        if args.json:
            print(f"\n配置 JSON:")
            print(json.dumps(adapter.config.to_dict(), indent=2))
            
    except Exception as e:
        print(f"❌ 创建失败: {e}")
        sys.exit(1)


def cmd_adapter_test(args):
    """测试适配器连接"""
    adapter_name = args.adapter
    
    adapters = get_available_adapters()
    if adapter_name not in adapters:
        print(f"❌ 未知适配器: {adapter_name}")
        sys.exit(1)
    
    # 构建配置
    config_dict = {"adapter_name": adapter_name}
    
    if args.api_key:
        config_dict["api_key"] = args.api_key
    if args.model:
        config_dict["model"] = args.model
    
    # 添加额外参数
    if args.extra:
        for extra in args.extra:
            if "=" in extra:
                key, value = extra.split("=", 1)
                config_dict[key] = value
    
    try:
        adapter = create_adapter(adapter_name, **config_dict)
        print(f"正在连接 {adapter_name}...")
        
        # 异步连接
        import asyncio
        response = asyncio.run(adapter.connect())
        
        if response.success:
            print(f"✓ 连接成功")
            print(f"  连接 ID: {adapter.connection_id}")
            print(f"  状态: {adapter.status.value}")
            
            if response.data:
                print(f"\n响应数据:")
                print(json.dumps(response.data, indent=2, default=str))
        else:
            print(f"❌ 连接失败: {response.error}")
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        sys.exit(1)


def cmd_adapter_info(args):
    """查看适配器详情"""
    adapter_name = args.adapter
    
    adapters = get_available_adapters()
    if adapter_name not in adapters:
        print(f"❌ 未知适配器: {adapter_name}")
        sys.exit(1)
    
    info = adapters[adapter_name]
    
    print("=" * 70)
    print(f"适配器详情: {adapter_name}")
    print("=" * 70)
    print(f"\n名称: {info.name}")
    print(f"描述: {info.description}")
    print(f"所需配置: {info.required_config}")
    if info.default_model:
        print(f"默认模型: {info.default_model}")
    
    # 显示类信息
    print(f"\n类名: {info.adapter_class.__name__}")
    print(f"模块: {info.adapter_class.__module__}")
    
    # 显示支持的方法
    methods = [m for m in dir(info.adapter_class) if not m.startswith('_') and callable(getattr(info.adapter_class, m))]
    print(f"\n支持的方法:")
    for method in sorted(methods):
        print(f"  - {method}")
    
    print("\n" + "=" * 70)


def main():
    parser = argparse.ArgumentParser(
        prog="shadowclone",
        description="影分身 Agent 记忆协同系统 v0.3.0"
    )
    subparsers = parser.add_subparsers(dest="command", help="命令")
    
    # ==================== 记忆池命令 ====================
    
    # init
    p_init = subparsers.add_parser("init", help="初始化记忆池")
    p_init.add_argument("--db-path", help="数据库路径")
    p_init.set_defaults(func=cmd_init)
    
    # write
    p_write = subparsers.add_parser("write", help="写入记忆")
    p_write.add_argument("content", help="记忆内容")
    p_write.add_argument("--layer", required=True, choices=["l0", "l1", "l2"], help="记忆层级")
    p_write.add_argument("--domain", required=True, help="领域")
    p_write.add_argument("--namespace", required=True, help="命名空间")
    p_write.add_argument("--agent", required=True, help="来源 Agent")
    p_write.add_argument("--tags", help="标签（逗号分隔）")
    p_write.add_argument("--confidence", type=float, default=0.8, help="置信度")
    p_write.add_argument("--db-path", help="数据库路径")
    p_write.set_defaults(func=cmd_write)
    
    # search
    p_search = subparsers.add_parser("search", help="搜索记忆")
    p_search.add_argument("query", help="查询文本")
    p_search.add_argument("--layer", choices=["l0", "l1", "l2"], help="层级过滤")
    p_search.add_argument("--domain", help="领域过滤")
    p_search.add_argument("--top-k", type=int, default=10, help="返回数量")
    p_search.add_argument("--keyword-only", action="store_true", help="仅关键词搜索")
    p_search.add_argument("--db-path", help="数据库路径")
    p_search.set_defaults(func=cmd_search)
    
    # stats
    p_stats = subparsers.add_parser("stats", help="查看统计")
    p_stats.add_argument("--db-path", help="数据库路径")
    p_stats.set_defaults(func=cmd_stats)
    
    # rebuild
    p_rebuild = subparsers.add_parser("rebuild", help="重建索引")
    p_rebuild.add_argument("--db-path", help="数据库路径")
    p_rebuild.set_defaults(func=cmd_rebuild)
    
    # ==================== 适配器命令 ====================
    
    adapter_subparsers = subparsers.add_parser("adapter", help="适配器管理").add_subparsers(dest="adapter_command", help="适配器命令")
    
    # adapter list
    p_adapter_list = adapter_subparsers.add_parser("list", help="列出可用适配器")
    p_adapter_list.set_defaults(func=cmd_adapter_list)
    
    # adapter create
    p_adapter_create = adapter_subparsers.add_parser("create", help="创建适配器实例")
    p_adapter_create.add_argument("adapter", help="适配器名称")
    p_adapter_create.add_argument("--api-key", help="API 密钥")
    p_adapter_create.add_argument("--model", help="模型名称")
    p_adapter_create.add_argument("--timeout", type=int, default=30, help="超时时间")
    p_adapter_create.add_argument("--extra", action="append", help="额外配置 (key=value)")
    p_adapter_create.add_argument("--json", action="store_true", help="输出 JSON 配置")
    p_adapter_create.set_defaults(func=cmd_adapter_create)
    
    # adapter test
    p_adapter_test = adapter_subparsers.add_parser("test", help="测试适配器连接")
    p_adapter_test.add_argument("adapter", help="适配器名称")
    p_adapter_test.add_argument("--api-key", help="API 密钥")
    p_adapter_test.add_argument("--model", help="模型名称")
    p_adapter_test.add_argument("--extra", action="append", help="额外配置 (key=value)")
    p_adapter_test.set_defaults(func=cmd_adapter_test)
    
    # adapter info
    p_adapter_info = adapter_subparsers.add_parser("info", help="查看适配器详情")
    p_adapter_info.add_argument("adapter", help="适配器名称")
    p_adapter_info.set_defaults(func=cmd_adapter_info)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    # 处理 adapter 子命令
    if args.command == "adapter" and not args.adapter_command:
        parser.print_help()
        sys.exit(1)
    
    args.func(args)


if __name__ == "__main__":
    main()
