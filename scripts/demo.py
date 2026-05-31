"""
影分身Agent记忆协同系统 - Phase 1 演示脚本

演示共享记忆池的核心功能：
1. 写入记忆（L0全局、L1领域、L2任务）
2. 搜索记忆（向量搜索 + 关键词搜索）
3. 统计信息
"""

import sys
from pathlib import Path
from datetime import datetime, timezone

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from memory_pool import MemoryPool, MemoryLayer, create_memory_pool


def main():
    print("=" * 60)
    print("影分身Agent记忆协同系统 - Phase 1 演示")
    print("=" * 60)
    
    # 创建记忆池
    db_path = "/tmp/shadowclone_demo.db"
    pool = create_memory_pool(db_path)
    
    print("\n[1] 写入记忆条目...")
    
    # L0 全局知识
    entry1 = pool.write(
        content="研发支出需全部费用化处理，不得资本化",
        layer=MemoryLayer.L0_GLOBAL,
        domain="finance",
        namespace="system",
        source_agent="hermes",
        tags=["policy", "finance"],
        confidence=1.0,
    )
    print(f"  ✓ L0 全局知识: {entry1.id[:12]}...")
    
    entry2 = pool.write(
        content="会计周期设定为上月25日至本月25日",
        layer=MemoryLayer.L0_GLOBAL,
        domain="finance",
        namespace="system",
        source_agent="hermes",
        tags=["policy", "accounting"],
        confidence=1.0,
    )
    print(f"  ✓ L0 全局知识: {entry2.id[:12]}...")
    
    # L1 领域知识
    entry3 = pool.write(
        content="客户ABC公司，主要采购水产冻品，账期30天，信用良好",
        layer=MemoryLayer.L1_DOMAIN,
        domain="customer",
        namespace="sales-team",
        source_agent="hermes",
        tags=["customer", "wholesale"],
        confidence=0.9,
    )
    print(f"  ✓ L1 领域知识: {entry3.id[:12]}...")
    
    entry4 = pool.write(
        content="2025年Q1电商推广费559万，销售服务费248万",
        layer=MemoryLayer.L1_DOMAIN,
        domain="finance",
        namespace="finance-team",
        source_agent="hermes",
        tags=["finance", "q1-2025"],
        confidence=0.95,
    )
    print(f"  ✓ L1 领域知识: {entry4.id[:12]}...")
    
    # L2 任务记忆
    entry5 = pool.write(
        content="完成客户ABC公司财务数据分析，生成4张报表",
        layer=MemoryLayer.L2_TASK,
        domain="finance",
        namespace="task-abc-analysis",
        source_agent="hermes",
        tags=["task", "completed"],
        confidence=0.8,
    )
    print(f"  ✓ L2 任务记忆: {entry5.id[:12]}...")
    
    print("\n[2] 搜索记忆...")
    
    # 搜索财务相关
    results = pool.search("财务", domain="finance", top_k=3)
    print(f"\n  搜索'财务' (domain=finance):")
    for i, entry in enumerate(results, 1):
        print(f"    {i}. [{entry.layer.value}] {entry.domain}")
        print(f"       {entry.content[:60]}...")
    
    # 搜索客户相关
    results = pool.search("客户", top_k=3)
    print(f"\n  搜索'客户':")
    for i, entry in enumerate(results, 1):
        print(f"    {i}. [{entry.layer.value}] {entry.domain}")
        print(f"       {entry.content[:60]}...")
    
    print("\n[3] 记忆池统计...")
    stats = pool.get_stats()
    
    print(f"\n  存储统计:")
    print(f"    总条目数: {stats['storage']['total_count']}")
    print(f"    L0全局: {stats['storage']['l0_count']}")
    print(f"    L1领域: {stats['storage']['l1_count']}")
    print(f"    L2任务: {stats['storage']['l2_count']}")
    
    print(f"\n  各领域分布:")
    for domain, count in stats['storage'].get('top_domains', {}).items():
        print(f"    {domain}: {count}")
    
    print(f"\n  索引统计:")
    print(f"    向量数: {stats['index']['total_vectors']}")
    print(f"    索引大小: {stats['index']['index_file_size_mb']:.2f} MB")
    
    print("\n" + "=" * 60)
    print("演示完成 ✓")
    print("=" * 60)
    
    pool.close()


if __name__ == "__main__":
    main()
