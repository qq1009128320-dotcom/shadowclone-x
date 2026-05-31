"""
影分身 Agent 记忆协同系统 - 性能基准测试

测试项目：
1. 大批量写入性能（1 万、10 万、100 万条目）
2. 向量搜索性能
3. 并发读写压力测试
4. 回流性能测试
"""

import asyncio
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
import random
import string

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from memory_pool import MemoryPool, MemoryLayer


@dataclass
class BenchmarkResult:
    """基准测试结果"""
    name: str
    description: str
    duration_seconds: float
    operations: int
    ops_per_second: float
    
    # 延迟统计（毫秒）
    latency_min_ms: float = 0.0
    latency_max_ms: float = 0.0
    latency_avg_ms: float = 0.0
    latency_p50_ms: float = 0.0
    latency_p95_ms: float = 0.0
    latency_p99_ms: float = 0.0
    
    # 详细数据
    latencies: List[float] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "duration_seconds": round(self.duration_seconds, 3),
            "operations": self.operations,
            "ops_per_second": round(self.ops_per_second, 2),
            "latency": {
                "min_ms": round(self.latency_min_ms, 3),
                "max_ms": round(self.latency_max_ms, 3),
                "avg_ms": round(self.latency_avg_ms, 3),
                "p50_ms": round(self.latency_p50_ms, 3),
                "p95_ms": round(self.latency_p95_ms, 3),
                "p99_ms": round(self.latency_p99_ms, 3),
            },
        }


def generate_random_content(length: int = 100) -> str:
    """生成随机内容"""
    words = ["测试", "记忆", "数据", "内容", "条目", "Agent", "协同", "系统"]
    return "".join(random.choices(words, k=length // 2))


def generate_random_entry(
    layer: MemoryLayer,
    index: int,
) -> Dict[str, Any]:
    """生成随机记忆条目"""
    domains = ["tech", "finance", "project", "warehouse", "general"]
    namespaces = [f"ns-{i}" for i in range(10)]
    agents = [f"agent-{i}" for i in range(5)]
    
    return {
        "content": f"{generate_random_content()} - 条目 {index}",
        "layer": layer,
        "domain": random.choice(domains),
        "namespace": random.choice(namespaces),
        "source_agent": random.choice(agents),
        "confidence": round(random.uniform(0.5, 1.0), 2),
    }


class WriteBenchmark:
    """写入性能基准测试"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.results: List[BenchmarkResult] = []
    
    async def test_single_write(self, count: int = 100) -> BenchmarkResult:
        """测试单次写入性能"""
        pool = MemoryPool(self.db_path)
        
        latencies = []
        start_time = time.time()
        
        for i in range(count):
            entry_start = time.time()
            
            pool.write(
                content=generate_random_content(),
                layer=MemoryLayer.L2,
                domain="benchmark",
                namespace="single",
                source_agent="benchmark-agent",
                confidence=0.9,
            )
            
            latencies.append((time.time() - entry_start) * 1000)
        
        duration = time.time() - start_time
        
        result = BenchmarkResult(
            name="single_write",
            description=f"单次写入 {count} 条记忆",
            duration_seconds=duration,
            operations=count,
            ops_per_second=count / duration if duration > 0 else 0,
            latencies=latencies,
        )
        
        self._calc_latency_stats(result)
        self.results.append(result)
        
        return result
    
    async def test_batch_write(self, count: int = 1000, batch_size: int = 100) -> BenchmarkResult:
        """测试批量写入性能"""
        pool = MemoryPool(self.db_path)
        
        # 准备数据
        entries = [
            generate_random_entry(MemoryLayer.L2, i)
            for i in range(count)
        ]
        
        start_time = time.time()
        latencies = []
        
        # 分批写入
        for i in range(0, count, batch_size):
            batch = entries[i:i + batch_size]
            
            batch_start = time.time()
            pool.write_batch(batch)
            latencies.append((time.time() - batch_start) * 1000)
        
        duration = time.time() - start_time
        
        result = BenchmarkResult(
            name="batch_write",
            description=f"批量写入 {count} 条记忆（每批 {batch_size} 条）",
            duration_seconds=duration,
            operations=count,
            ops_per_second=count / duration if duration > 0 else 0,
            latencies=latencies,
        )
        
        self._calc_latency_stats(result)
        self.results.append(result)
        
        return result
    
    def _calc_latency_stats(self, result: BenchmarkResult):
        """计算延迟统计"""
        if not result.latencies:
            return
        
        latencies = sorted(result.latencies)
        
        result.latency_min_ms = min(latencies)
        result.latency_max_ms = max(latencies)
        result.latency_avg_ms = statistics.mean(latencies)
        result.latency_p50_ms = statistics.median(latencies)
        
        if len(latencies) > 1:
            p95_idx = int(len(latencies) * 0.95)
            p99_idx = int(len(latencies) * 0.99)
            result.latency_p95_ms = latencies[min(p95_idx, len(latencies) - 1)]
            result.latency_p99_ms = latencies[min(p99_idx, len(latencies) - 1)]


class SearchBenchmark:
    """搜索性能基准测试"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.results: List[BenchmarkResult] = []
    
    async def test_vector_search(self, count: int = 100) -> BenchmarkResult:
        """测试向量搜索性能"""
        pool = MemoryPool(self.db_path)
        
        # 先写入一些数据
        for i in range(1000):
            pool.write(
                content=generate_random_content(),
                layer=MemoryLayer.L1,
                domain="benchmark",
                namespace="search",
                source_agent="benchmark-agent",
                confidence=0.9,
            )
        
        latencies = []
        start_time = time.time()
        
        for i in range(count):
            query = generate_random_content(20)
            
            query_start = time.time()
            results = pool.search(query=query, top_k=10)
            latencies.append((time.time() - query_start) * 1000)
        
        duration = time.time() - start_time
        
        result = BenchmarkResult(
            name="vector_search",
            description=f"向量搜索 {count} 次",
            duration_seconds=duration,
            operations=count,
            ops_per_second=count / duration if duration > 0 else 0,
            latencies=latencies,
        )
        
        self._calc_latency_stats(result)
        self.results.append(result)
        
        return result
    
    def _calc_latency_stats(self, result: BenchmarkResult):
        """计算延迟统计"""
        if not result.latencies:
            return
        
        latencies = sorted(result.latencies)
        
        result.latency_min_ms = min(latencies)
        result.latency_max_ms = max(latencies)
        result.latency_avg_ms = statistics.mean(latencies)
        result.latency_p50_ms = statistics.median(latencies)
        
        if len(latencies) > 1:
            p95_idx = int(len(latencies) * 0.95)
            p99_idx = int(len(latencies) * 0.99)
            result.latency_p95_ms = latencies[min(p95_idx, len(latencies) - 1)]
            result.latency_p99_ms = latencies[min(p99_idx, len(latencies) - 1)]


class ConcurrencyBenchmark:
    """并发性能基准测试"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.results: List[BenchmarkResult] = []
    
    async def test_concurrent_write(self, count: int = 1000, concurrency: int = 10) -> BenchmarkResult:
        """测试并发写入性能"""
        latencies = []
        start_time = time.time()
        
        async def write_batch(batch_id: int):
            pool = MemoryPool(self.db_path)
            batch_start = time.time()
            
            entries = [
                generate_random_entry(MemoryLayer.L2, batch_id * 100 + i)
                for i in range(100)
            ]
            
            pool.write_batch(entries)
            
            latencies.append((time.time() - batch_start) * 1000)
        
        # 并发执行
        tasks = [write_batch(i) for i in range(concurrency)]
        await asyncio.gather(*tasks)
        
        duration = time.time() - start_time
        total_ops = count
        
        result = BenchmarkResult(
            name="concurrent_write",
            description=f"并发写入 {count} 条（{concurrency} 个并发）",
            duration_seconds=duration,
            operations=total_ops,
            ops_per_second=total_ops / duration if duration > 0 else 0,
            latencies=latencies,
        )
        
        self._calc_latency_stats(result)
        self.results.append(result)
        
        return result
    
    async def test_concurrent_read_write(self, write_count: int = 500, read_count: int = 500, concurrency: int = 10) -> BenchmarkResult:
        """测试并发读写性能"""
        latencies = []
        start_time = time.time()
        
        async def worker(worker_id: int):
            pool = MemoryPool(self.db_path)
            
            # 写入
            for i in range(write_count // concurrency):
                entry_start = time.time()
                pool.write(
                    content=generate_random_content(),
                    layer=MemoryLayer.L2,
                    domain="benchmark",
                    namespace="concurrent",
                    source_agent=f"worker-{worker_id}",
                    confidence=0.9,
                )
                latencies.append((time.time() - entry_start) * 1000)
            
            # 读取
            for i in range(read_count // concurrency):
                query_start = time.time()
                pool.search(query="测试", top_k=5)
                latencies.append((time.time() - query_start) * 1000)
        
        # 并发执行
        tasks = [worker(i) for i in range(concurrency)]
        await asyncio.gather(*tasks)
        
        duration = time.time() - start_time
        total_ops = write_count + read_count
        
        result = BenchmarkResult(
            name="concurrent_read_write",
            description=f"并发读写 {write_count} 写 + {read_count} 读（{concurrency} 个并发）",
            duration_seconds=duration,
            operations=total_ops,
            ops_per_second=total_ops / duration if duration > 0 else 0,
            latencies=latencies,
        )
        
        self._calc_latency_stats(result)
        self.results.append(result)
        
        return result
    
    def _calc_latency_stats(self, result: BenchmarkResult):
        """计算延迟统计"""
        if not result.latencies:
            return
        
        latencies = sorted(result.latencies)
        
        result.latency_min_ms = min(latencies)
        result.latency_max_ms = max(latencies)
        result.latency_avg_ms = statistics.mean(latencies)
        result.latency_p50_ms = statistics.median(latencies)
        
        if len(latencies) > 1:
            p95_idx = int(len(latencies) * 0.95)
            p99_idx = int(len(latencies) * 0.99)
            result.latency_p95_ms = latencies[min(p95_idx, len(latencies) - 1)]
            result.latency_p99_ms = latencies[min(p99_idx, len(latencies) - 1)]


class BenchmarkRunner:
    """基准测试运行器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.results: Dict[str, List[BenchmarkResult]] = {
            "write": [],
            "search": [],
            "concurrency": [],
        }
    
    async def run_all(self, skip_large: bool = False) -> Dict[str, Any]:
        """运行所有基准测试"""
        print("=" * 70)
        print("影分身系统 - 性能基准测试")
        print("=" * 70)
        
        # 写入测试
        print("\n📊 写入性能测试...")
        write_bench = WriteBenchmark(self.db_path)
        
        result = await write_bench.test_single_write(100)
        print(f"  ✅ 单次写入 100 条: {result.ops_per_second:.1f} ops/s, 平均延迟 {result.latency_avg_ms:.2f}ms")
        
        result = await write_bench.test_batch_write(1000, 100)
        print(f"  ✅ 批量写入 1000 条: {result.ops_per_second:.1f} ops/s, 平均延迟 {result.latency_avg_ms:.2f}ms")
        
        if not skip_large:
            result = await write_bench.test_batch_write(10000, 500)
            print(f"  ✅ 批量写入 10000 条: {result.ops_per_second:.1f} ops/s, 平均延迟 {result.latency_avg_ms:.2f}ms")
        
        self.results["write"] = write_bench.results
        
        # 搜索测试
        print("\n📊 搜索性能测试...")
        search_bench = SearchBenchmark(self.db_path)
        
        result = await search_bench.test_vector_search(100)
        print(f"  ✅ 向量搜索 100 次: {result.ops_per_second:.1f} ops/s, 平均延迟 {result.latency_avg_ms:.2f}ms")
        
        self.results["search"] = search_bench.results
        
        # 并发测试
        print("\n📊 并发性能测试...")
        concurrency_bench = ConcurrencyBenchmark(self.db_path)
        
        result = await concurrency_bench.test_concurrent_write(1000, 10)
        print(f"  ✅ 并发写入 1000 条: {result.ops_per_second:.1f} ops/s")
        
        result = await concurrency_bench.test_concurrent_read_write(500, 500, 10)
        print(f"  ✅ 并发读写: {result.ops_per_second:.1f} ops/s")
        
        self.results["concurrency"] = concurrency_bench.results
        
        # 汇总报告
        print("\n" + "=" * 70)
        print("📈 基准测试报告")
        print("=" * 70)
        
        report = self.generate_report()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        
        return report
    
    def generate_report(self) -> Dict[str, Any]:
        """生成测试报告"""
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "database": self.db_path,
            "tests": {
                category: [r.to_dict() for r in results]
                for category, results in self.results.items()
            },
            "summary": self._generate_summary(),
        }
    
    def _generate_summary(self) -> Dict[str, Any]:
        """生成摘要"""
        all_results = [
            r for results in self.results.values()
            for r in results
        ]
        
        if not all_results:
            return {}
        
        return {
            "total_tests": len(all_results),
            "total_duration_seconds": sum(r.duration_seconds for r in all_results),
            "best_ops_per_second": max(r.ops_per_second for r in all_results),
            "worst_latency_p99_ms": max(r.latency_p99_ms for r in all_results),
        }


async def run_benchmarks(db_path: str = "/tmp/benchmark_test.db"):
    """运行基准测试（便捷函数）"""
    runner = BenchmarkRunner(db_path)
    return await runner.run_all()


if __name__ == "__main__":
    import tempfile
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "benchmark.db"
        asyncio.run(run_benchmarks(str(db_path)))
