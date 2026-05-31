"""
影分身Agent记忆协同系统 - 命令行工具

用法:
    shadowclone init          初始化记忆池
    shadowclone write         写入记忆
    shadowclone search        搜索记忆
    shadowclone stats         查看统计
    shadowclone rebuild       重建索引
"""

import argparse
import sys
from pathlib import Path

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from memory_pool import MemoryPool, MemoryLayer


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
    
    print("重建FAISS索引...")
    pool.index.rebuild()
    print("✓ 索引重建完成")


def main():
    parser = argparse.ArgumentParser(
        prog="shadowclone",
        description="影分身Agent记忆协同系统"
    )
    subparsers = parser.add_subparsers(dest="command", help="命令")
    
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
    p_write.add_argument("--agent", required=True, help="来源Agent")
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
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    args.func(args)


if __name__ == "__main__":
    main()
