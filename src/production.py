"""
影分身 Agent 记忆协同系统 - 生产环境加固

功能：
- 数据库备份和恢复
- 数据完整性检查
- 审计日志
- 监控指标
- 故障恢复
"""

import asyncio
import hashlib
import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
import shutil
import gzip

logger = logging.getLogger("shadowclone.production")


@dataclass
class BackupInfo:
    """备份信息"""
    backup_id: str
    backup_path: str
    db_path: str
    size_bytes: int
    created_at: datetime
    checksum: str
    compressed: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "backup_id": self.backup_id,
            "backup_path": self.backup_path,
            "db_path": self.db_path,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at.isoformat(),
            "checksum": self.checksum,
            "compressed": self.compressed,
        }


@dataclass
class AuditEntry:
    """审计日志条目"""
    id: str
    timestamp: datetime
    action: str
    actor: str
    resource: str
    resource_id: Optional[str]
    details: Dict[str, Any]
    success: bool
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "action": self.action,
            "actor": self.actor,
            "resource": self.resource,
            "resource_id": self.resource_id,
            "details": self.details,
            "success": self.success,
            "error_message": self.error_message,
        }


class DatabaseBackup:
    """数据库备份管理器"""
    
    def __init__(
        self,
        db_path: str,
        backup_dir: str,
        max_backups: int = 7,
        compress: bool = True,
    ):
        self.db_path = Path(db_path)
        self.backup_dir = Path(backup_dir)
        self.max_backups = max_backups
        self.compress = compress
        
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._backups: List[BackupInfo] = []
        self._load_backup_history()
    
    def _compute_checksum(self, file_path: Path) -> str:
        """计算文件校验和"""
        sha256 = hashlib.sha256()
        
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        
        return sha256.hexdigest()
    
    def _load_backup_history(self):
        """加载备份历史"""
        history_file = self.backup_dir / "backup_history.json"
        
        if history_file.exists():
            try:
                with open(history_file, 'r') as f:
                    data = json.load(f)
                    self._backups = [
                        BackupInfo(
                            backup_id=b["backup_id"],
                            backup_path=b["backup_path"],
                            db_path=b["db_path"],
                            size_bytes=b["size_bytes"],
                            created_at=datetime.fromisoformat(b["created_at"]),
                            checksum=b["checksum"],
                            compressed=b.get("compressed", False),
                        )
                        for b in data.get("backups", [])
                    ]
            except Exception as e:
                logger.warning(f"Failed to load backup history: {e}")
    
    def _save_backup_history(self):
        """保存备份历史"""
        history_file = self.backup_dir / "backup_history.json"
        
        with open(history_file, 'w') as f:
            json.dump({
                "backups": [b.to_dict() for b in self._backups],
                "max_backups": self.max_backups,
            }, f, indent=2)
    
    async def create_backup(self) -> BackupInfo:
        """
        创建备份
        
        Returns:
            备份信息
        """
        if not self.db_path.exists():
            raise FileNotFoundError(f"Database not found: {self.db_path}")
        
        backup_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_filename = f"memory_{backup_id}.db"
        
        if self.compress:
            backup_filename += ".gz"
        
        backup_path = self.backup_dir / backup_filename
        
        # 执行备份
        start_time = time.time()
        
        try:
            # 先复制到临时文件
            temp_path = backup_path.with_suffix('.tmp')
            shutil.copy2(self.db_path, temp_path)
            
            if self.compress:
                with open(temp_path, 'rb') as f_in:
                    with gzip.open(backup_path, 'wb') as f_out:
                        shutil.copyfileobj(f_in, f_out)
                temp_path.unlink()
            else:
                temp_path.rename(backup_path)
            
            # 计算校验和
            checksum = self._compute_checksum(backup_path)
            
            # 获取文件大小
            size_bytes = backup_path.stat().st_size
            
            backup_info = BackupInfo(
                backup_id=backup_id,
                backup_path=str(backup_path),
                db_path=str(self.db_path),
                size_bytes=size_bytes,
                created_at=datetime.now(timezone.utc),
                checksum=checksum,
                compressed=self.compress,
            )
            
            # 记录备份
            self._backups.append(backup_info)
            
            # 清理旧备份
            self._cleanup_old_backups()
            
            # 保存历史
            self._save_backup_history()
            
            duration = time.time() - start_time
            logger.info(
                f"Backup created: {backup_id}, size={size_bytes}, "
                f"duration={duration:.2f}s"
            )
            
            return backup_info
            
        except Exception as e:
            logger.error(f"Backup failed: {e}")
            # 清理临时文件
            if 'temp_path' in locals() and temp_path.exists():
                temp_path.unlink()
            raise
    
    async def restore_backup(self, backup_id: str) -> bool:
        """
        恢复备份
        
        Args:
            backup_id: 备份 ID
        
        Returns:
            是否成功
        """
        backup = next(
            (b for b in self._backups if b.backup_id == backup_id),
            None,
        )
        
        if not backup:
            raise ValueError(f"Backup not found: {backup_id}")
        
        if not Path(backup.backup_path).exists():
            raise FileNotFoundError(f"Backup file not found: {backup.backup_path}")
        
        logger.info(f"Restoring backup: {backup_id}")
        
        try:
            # 创建当前数据库的备份（以防恢复失败）
            current_backup = await self.create_backup()
            logger.info(f"Created pre-restore backup: {current_backup.backup_id}")
            
            # 恢复数据库
            if backup.compressed:
                with gzip.open(backup.backup_path, 'rb') as f_in:
                    with open(self.db_path, 'wb') as f_out:
                        shutil.copyfileobj(f_in, f_out)
            else:
                shutil.copy2(backup.backup_path, self.db_path)
            
            # 验证校验和
            restored_checksum = self._compute_checksum(self.db_path)
            if restored_checksum != backup.checksum:
                logger.error("Checksum mismatch after restore!")
                # 尝试恢复预恢复备份
                await self.restore_backup(current_backup.backup_id)
                raise ValueError("Checksum mismatch")
            
            logger.info(f"Backup restored successfully: {backup_id}")
            return True
            
        except Exception as e:
            logger.error(f"Restore failed: {e}")
            raise
    
    def _cleanup_old_backups(self):
        """清理旧备份"""
        if len(self._backups) <= self.max_backups:
            return
        
        # 按创建时间排序，保留最新的
        self._backups.sort(key=lambda b: b.created_at, reverse=True)
        
        for old_backup in self._backups[self.max_backups:]:
            try:
                Path(old_backup.backup_path).unlink()
                logger.info(f"Removed old backup: {old_backup.backup_id}")
            except Exception as e:
                logger.warning(f"Failed to remove old backup: {e}")
        
        self._backups = self._backups[:self.max_backups]
    
    def list_backups(self) -> List[BackupInfo]:
        """列出所有备份"""
        return sorted(self._backups, key=lambda b: b.created_at, reverse=True)
    
    def verify_backup(self, backup_id: str) -> bool:
        """验证备份完整性"""
        backup = next(
            (b for b in self._backups if b.backup_id == backup_id),
            None,
        )
        
        if not backup:
            return False
        
        if not Path(backup.backup_path).exists():
            return False
        
        try:
            checksum = self._compute_checksum(Path(backup.backup_path))
            return checksum == backup.checksum
        except Exception:
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """获取备份统计"""
        total_size = sum(b.size_bytes for b in self._backups)
        
        return {
            "total_backups": len(self._backups),
            "max_backups": self.max_backups,
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "latest_backup": self._backups[0].to_dict() if self._backups else None,
        }


class AuditLogger:
    """审计日志"""
    
    def __init__(self, log_path: str, max_entries: int = 100000):
        self.log_path = Path(log_path)
        self.max_entries = max_entries
        
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: List[AuditEntry] = []
        self._load_entries()
    
    def _load_entries(self):
        """加载审计日志"""
        history_file = self.log_path / "audit_history.json"
        
        if history_file.exists():
            try:
                with open(history_file, 'r') as f:
                    data = json.load(f)
                    self._entries = [
                        AuditEntry(
                            id=e["id"],
                            timestamp=datetime.fromisoformat(e["timestamp"]),
                            action=e["action"],
                            actor=e["actor"],
                            resource=e["resource"],
                            resource_id=e.get("resource_id"),
                            details=e["details"],
                            success=e["success"],
                            error_message=e.get("error_message"),
                        )
                        for e in data.get("entries", [])
                    ]
            except Exception as e:
                logger.warning(f"Failed to load audit history: {e}")
    
    def _save_entries(self):
        """保存审计日志"""
        history_file = self.log_path / "audit_history.json"
        
        # 限制条目数
        if len(self._entries) > self.max_entries:
            self._entries = self._entries[-self.max_entries:]
        
        with open(history_file, 'w') as f:
            json.dump({
                "entries": [e.to_dict() for e in self._entries],
                "max_entries": self.max_entries,
            }, f, indent=2)
    
    def log(
        self,
        action: str,
        actor: str,
        resource: str,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> AuditEntry:
        """
        记录审计日志
        
        Args:
            action: 动作（write, read, delete, update, reflow, backup, restore）
            actor: 执行者
            resource: 资源类型
            resource_id: 资源 ID
            details: 详细信息
            success: 是否成功
            error_message: 错误信息
        
        Returns:
            审计条目
        """
        import uuid
        
        entry = AuditEntry(
            id=str(uuid.uuid4()),
            timestamp=datetime.now(timezone.utc),
            action=action,
            actor=actor,
            resource=resource,
            resource_id=resource_id,
            details=details or {},
            success=success,
            error_message=error_message,
        )
        
        self._entries.append(entry)
        self._save_entries()
        
        return entry
    
    def query(
        self,
        action: Optional[str] = None,
        actor: Optional[str] = None,
        resource: Optional[str] = None,
        success: Optional[bool] = None,
        limit: int = 100,
    ) -> List[AuditEntry]:
        """
        查询审计日志
        
        Args:
            action: 动作过滤
            actor: 执行者过滤
            resource: 资源类型过滤
            success: 成功状态过滤
            limit: 返回数量
        
        Returns:
            审计条目列表
        """
        results = self._entries
        
        if action:
            results = [e for e in results if e.action == action]
        if actor:
            results = [e for e in results if e.actor == actor]
        if resource:
            results = [e for e in results if e.resource == resource]
        if success is not None:
            results = [e for e in results if e.success == success]
        
        # 按时间倒序
        results.sort(key=lambda e: e.timestamp, reverse=True)
        
        return results[:limit]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取审计统计"""
        action_counts = {}
        success_count = 0
        failure_count = 0
        
        for entry in self._entries:
            action_counts[entry.action] = action_counts.get(entry.action, 0) + 1
            if entry.success:
                success_count += 1
            else:
                failure_count += 1
        
        return {
            "total_entries": len(self._entries),
            "max_entries": self.max_entries,
            "action_counts": action_counts,
            "success_count": success_count,
            "failure_count": failure_count,
            "success_rate": round(
                success_count / (success_count + failure_count) * 100
                if (success_count + failure_count) > 0 else 0, 2
            ),
        }


class IntegrityChecker:
    """数据完整性检查器"""
    
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
    
    def check_integrity(self) -> Dict[str, Any]:
        """
        检查数据库完整性
        
        Returns:
            检查结果
        """
        results = {
            "passed": True,
            "checks": [],
            "errors": [],
        }
        
        if not self.db_path.exists():
            results["passed"] = False
            results["errors"].append("Database file not found")
            return results
        
        try:
            conn = sqlite3.connect(str(self.db_path))
            
            # 1. 数据库完整性检查
            integrity_result = conn.execute("PRAGMA integrity_check").fetchone()
            if integrity_result[0] != "ok":
                results["passed"] = False
                results["errors"].append(f"Integrity check failed: {integrity_result[0]}")
            results["checks"].append({
                "name": "integrity_check",
                "passed": integrity_result[0] == "ok",
                "detail": integrity_result[0],
            })
            
            # 2. 外键检查
            fk_result = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_result:
                results["passed"] = False
                results["errors"].append(f"Foreign key violations: {len(fk_result)}")
            results["checks"].append({
                "name": "foreign_key_check",
                "passed": len(fk_result) == 0,
                "detail": f"{len(fk_result)} violations",
            })
            
            # 3. 表存在性检查
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            expected_tables = [
                "memory_entries", "task_memories", "project_memories",
                "permissions", "audit_log",
            ]
            
            existing_tables = [t[0] for t in tables]
            missing_tables = [t for t in expected_tables if t not in existing_tables]
            
            if missing_tables:
                results["passed"] = False
                results["errors"].append(f"Missing tables: {missing_tables}")
            results["checks"].append({
                "name": "table_check",
                "passed": len(missing_tables) == 0,
                "detail": f"Found {len(existing_tables)} tables",
            })
            
            # 4. 数据一致性检查
            entry_count = conn.execute(
                "SELECT COUNT(*) FROM memory_entries"
            ).fetchone()[0]
            results["checks"].append({
                "name": "data_count",
                "passed": True,
                "detail": f"{entry_count} entries",
            })
            
            conn.close()
            
        except Exception as e:
            results["passed"] = False
            results["errors"].append(f"Check error: {str(e)}")
        
        return results


class ProductionManager:
    """生产环境管理器"""
    
    def __init__(
        self,
        db_path: str,
        backup_dir: str,
        audit_log_dir: str,
    ):
        self.backup = DatabaseBackup(db_path, backup_dir)
        self.audit = AuditLogger(audit_log_dir)
        self.integrity = IntegrityChecker(db_path)
        
        self._stats = {
            "backups_created": 0,
            "restores_performed": 0,
            "integrity_checks": 0,
        }
    
    async def create_backup(self) -> BackupInfo:
        """创建备份"""
        info = await self.backup.create_backup()
        self._stats["backups_created"] += 1
        
        # 记录审计
        self.audit.log(
            action="backup",
            actor="system",
            resource="database",
            resource_id=info.backup_id,
            details={"size_bytes": info.size_bytes},
            success=True,
        )
        
        return info
    
    async def restore_backup(self, backup_id: str) -> bool:
        """恢复备份"""
        success = await self.backup.restore_backup(backup_id)
        
        if success:
            self._stats["restores_performed"] += 1
            
            self.audit.log(
                action="restore",
                actor="system",
                resource="database",
                resource_id=backup_id,
                success=True,
            )
        
        return success
    
    def check_integrity(self) -> Dict[str, Any]:
        """检查完整性"""
        results = self.integrity.check_integrity()
        self._stats["integrity_checks"] += 1
        
        self.audit.log(
            action="integrity_check",
            actor="system",
            resource="database",
            details=results,
            success=results["passed"],
        )
        
        return results
    
    def get_status(self) -> Dict[str, Any]:
        """获取系统状态"""
        return {
            "backups": self.backup.get_stats(),
            "audit": self.audit.get_stats(),
            "manager_stats": self._stats,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
