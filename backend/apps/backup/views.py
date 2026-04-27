from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, APIException
from django.utils import timezone
from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.core.files.base import ContentFile
from contextlib import contextmanager
from typing import Optional, List, Dict, Any, Tuple, IO
import os
import json
import csv
import shutil
import gzip
import tarfile
import hashlib
import sqlite3
import re
from pathlib import Path
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)

from .models import Backup, BackupSchedule, BackupLog
from .serializers import (
    BackupSerializer, BackupCreateSerializer, 
    BackupScheduleSerializer, BackupScheduleCreateSerializer,
    BackupLogSerializer
)


SAFE_TABLE_NAME_PATTERN = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
MAX_ARCHIVE_FILES = 10000
MAX_ARCHIVE_SIZE = 10 * 1024 * 1024 * 1024


class BackupSecurityError(APIException):
    status_code = 400
    default_detail = '安全检查失败'
    default_code = 'security_error'


class BackupInProgressError(APIException):
    status_code = 409
    default_detail = '备份操作正在进行中'
    default_code = 'backup_in_progress'


def is_safe_table_name(table_name: str) -> bool:
    """验证表名是否安全，防止SQL注入"""
    if not table_name:
        return False
    if not SAFE_TABLE_NAME_PATTERN.match(table_name):
        return False
    sqlite_keywords = {
        'ABORT', 'ACTION', 'ADD', 'AFTER', 'ALL', 'ALTER', 'ANALYZE', 'AND', 'AS', 'ASC',
        'ATTACH', 'AUTOINCREMENT', 'BEFORE', 'BEGIN', 'BETWEEN', 'BY', 'CASCADE', 'CASE',
        'CAST', 'CHECK', 'COLLATE', 'COLUMN', 'COMMIT', 'CONFLICT', 'CONSTRAINT', 'CREATE',
        'CROSS', 'CURRENT', 'CURRENT_DATE', 'CURRENT_TIME', 'CURRENT_TIMESTAMP', 'DATABASE',
        'DEFAULT', 'DEFERRABLE', 'DELETE', 'DESC', 'DETACH', 'DISTINCT', 'DO', 'DROP',
        'ELSE', 'END', 'ESCAPE', 'EXCEPT', 'EXCLUSIVE', 'EXISTS', 'EXPLAIN', 'FAIL', 'FILTER',
        'FIRST', 'FOLLOWING', 'FOR', 'FOREIGN', 'FROM', 'FULL', 'GLOB', 'GROUP', 'HAVING',
        'IF', 'IGNORE', 'IMMEDIATE', 'IN', 'INDEX', 'INDEXED', 'INITIALLY', 'INNER', 'INSERT',
        'INSTEAD', 'INTERSECT', 'INTO', 'IS', 'ISNULL', 'JOIN', 'KEY', 'LAST', 'LEFT', 'LIKE',
        'LIMIT', 'MATCH', 'NATURAL', 'NO', 'NOT', 'NOTHING', 'NOTNULL', 'NULL', 'OF', 'OFFSET',
        'ON', 'OR', 'ORDER', 'OUTER', 'OVER', 'PARTITION', 'PLAN', 'PRAGMA', 'PRECEDING',
        'PRIMARY', 'QUERY', 'RAISE', 'RANGE', 'RECURSIVE', 'REFERENCES', 'REGEXP', 'REINDEX',
        'RELEASE', 'RENAME', 'REPLACE', 'RESTRICT', 'RIGHT', 'ROLLBACK', 'ROW', 'ROWS', 'SAVEPOINT',
        'SELECT', 'SET', 'TABLE', 'TEMP', 'TEMPORARY', 'THEN', 'TO', 'TRANSACTION', 'TRIGGER',
        'UNBOUNDED', 'UNION', 'UNIQUE', 'UPDATE', 'USING', 'VACUUM', 'VALUES', 'VIEW', 'VIRTUAL',
        'WHEN', 'WHERE', 'WINDOW', 'WITH', 'WITHOUT'
    }
    if table_name.upper() in sqlite_keywords:
        return False
    return True


def is_safe_path(base_dir: str, target_path: str) -> bool:
    """检查路径是否在基础目录内，防止路径遍历攻击"""
    try:
        base = Path(base_dir).resolve()
        target = Path(target_path).resolve()
        return base in target.parents or target == base
    except (OSError, ValueError):
        return False


def sanitize_filename(filename: str) -> str:
    """清理文件名，移除危险字符"""
    safe_chars = re.sub(r'[^\w\-_.\s]', '', filename)
    safe_chars = safe_chars.replace('..', '')
    safe_chars = safe_chars.replace('/', '_')
    safe_chars = safe_chars.replace('\\', '_')
    return safe_chars.strip()


def validate_archive_security(archive_path: str, max_files: int = MAX_ARCHIVE_FILES, 
                               max_size: int = MAX_ARCHIVE_SIZE) -> Tuple[bool, str]:
    """
    验证归档文件的安全性
    
    检查：
    1. 文件大小限制
    2. 文件数量限制
    3. 路径遍历检测
    4. 符号链接检测
    """
    try:
        if not os.path.exists(archive_path):
            return False, "归档文件不存在"
        
        file_size = os.path.getsize(archive_path)
        if file_size > max_size:
            return False, f"归档文件过大 ({file_size} bytes > {max_size} bytes)"
        
        total_size = 0
        file_count = 0
        
        if tarfile.is_tarfile(archive_path):
            with tarfile.open(archive_path, 'r:*') as tar:
                for member in tar.getmembers():
                    file_count += 1
                    if file_count > max_files:
                        return False, f"归档文件包含过多文件 ({file_count} > {max_files})"
                    
                    if member.islnk() or member.issym():
                        return False, f"检测到符号链接，安全风险"
                    
                    if '..' in member.name or member.name.startswith('/'):
                        return False, f"检测到路径遍历攻击: {member.name}"
                    
                    total_size += member.size
                    if total_size > max_size * 2:
                        return False, f"解压后数据过大 (炸弹压缩攻击)"
        
        elif archive_path.endswith('.gz') and not archive_path.endswith('.tar.gz'):
            with gzip.open(archive_path, 'rb') as f:
                decompressed_size = 0
                while True:
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    decompressed_size += len(chunk)
                    if decompressed_size > max_size:
                        return False, "解压后数据过大 (炸弹压缩攻击)"
        
        return True, "安全检查通过"
        
    except Exception as e:
        logger.error(f"归档安全检查失败: {str(e)}")
        return False, f"安全检查异常: {str(e)}"


@contextmanager
def get_db_connection(db_path: Optional[str] = None):
    """
    上下文管理器，安全地获取和关闭数据库连接
    """
    if db_path is None:
        db_path = _get_database_path()
    
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        yield conn
    except sqlite3.Error as e:
        logger.error(f"数据库连接错误: {str(e)}")
        raise
    finally:
        if conn:
            conn.close()


def _get_database_path() -> str:
    """从Django settings获取数据库路径"""
    databases = getattr(settings, 'DATABASES', {})
    default_db = databases.get('default', {})
    
    if default_db.get('ENGINE') == 'django.db.backends.sqlite3':
        return default_db.get('NAME', 'db.sqlite3')
    
    return os.path.join(settings.BASE_DIR, 'db.sqlite3')


def _format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    if size_bytes is None:
        return "0 B"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"


def _calculate_checksum(file_path: str, algorithm: str = 'sha256') -> str:
    """计算文件校验和"""
    if algorithm == 'sha256':
        hash_obj = hashlib.sha256()
    elif algorithm == 'sha1':
        hash_obj = hashlib.sha1()
    elif algorithm == 'md5':
        hash_obj = hashlib.md5()
    else:
        raise ValueError(f"不支持的哈希算法: {algorithm}")
    
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            hash_obj.update(byte_block)
    
    return hash_obj.hexdigest()


def _get_backup_dir() -> str:
    """获取备份目录"""
    base_dir = getattr(settings, 'BACKUP_DIR', os.path.join(settings.BASE_DIR, 'backups'))
    date_dir = timezone.now().strftime('%Y%m%d')
    backup_dir = os.path.join(base_dir, date_dir)
    os.makedirs(backup_dir, exist_ok=True)
    return backup_dir


def _log_backup_event(backup: Optional[Backup], schedule: Optional[BackupSchedule], 
                      level: str, message: str, details: Optional[Dict[str, Any]] = None,
                      request: Optional[Any] = None) -> BackupLog:
    """
    记录备份日志，包含审计信息
    """
    log_details = details or {}
    
    if request:
        log_details['user_id'] = request.user.id if request.user and request.user.is_authenticated else None
        log_details['user_name'] = request.user.username if request.user and request.user.is_authenticated else None
        log_details['ip_address'] = request.META.get('REMOTE_ADDR')
        log_details['user_agent'] = request.META.get('HTTP_USER_AGENT')
    
    log = BackupLog.objects.create(
        backup=backup,
        schedule=schedule,
        level=level,
        message=message,
        details=log_details
    )
    
    if level == 'error':
        logger.error(f"[Backup] {message}")
    elif level == 'warning':
        logger.warning(f"[Backup] {message}")
    else:
        logger.info(f"[Backup] {message}")
    
    return log


class BackupViewSet(viewsets.ModelViewSet):
    """备份管理视图集"""
    queryset = Backup.objects.all()
    serializer_class = BackupSerializer

    def get_permissions(self) -> List[permissions.BasePermission]:
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve', 'verify', 'logs', 'statistics']:
            return [permissions.IsAdminUser()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self) -> type:
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return BackupCreateSerializer
        return BackupSerializer

    def _check_concurrent_backup(self) -> bool:
        """检查是否有正在进行的备份"""
        return Backup.objects.filter(
            status__in=['pending', 'verifying']
        ).exists()

    def perform_create(self, serializer):
        """执行备份创建"""
        if self._check_concurrent_backup():
            raise BackupInProgressError("当前有备份操作正在进行中，请稍后重试")
        
        backup = serializer.save(
            created_by=self.request.user, 
            status='pending',
            file_path=''
        )
        
        _log_backup_event(
            backup, None, 'info', 
            f'开始创建备份: {backup.name}',
            request=self.request
        )
        
        try:
            self._execute_backup(backup)
        except Exception as e:
            _log_backup_event(
                backup, None, 'error', 
                f'备份创建失败: {str(e)}',
                {'exception': str(e)},
                self.request
            )
            backup.status = 'failed'
            backup.save()
            raise

    def _execute_backup(self, backup: Backup) -> None:
        """执行数据备份"""
        try:
            backup_dir = _get_backup_dir()
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
            
            safe_name = sanitize_filename(backup.name) or f"backup_{timestamp}"
            
            if backup.format == 'sqlite':
                backup_path = self._backup_sqlite(safe_name, backup_dir, timestamp)
            elif backup.format == 'sql':
                backup_path = self._backup_sql(safe_name, backup_dir, timestamp)
            elif backup.format == 'json':
                backup_path = self._backup_json(safe_name, backup_dir, timestamp)
            elif backup.format == 'csv':
                backup_path = self._backup_csv(safe_name, backup_dir, timestamp)
            else:
                raise ValueError(f'不支持的备份格式: {backup.format}')
            
            _log_backup_event(
                backup, None, 'info',
                f'原始备份文件创建完成: {backup_path}'
            )
            
            if backup.is_compressed:
                backup_path = self._compress_file_safe(backup_path, backup)
                _log_backup_event(
                    backup, None, 'info',
                    f'备份文件已压缩: {backup_path}'
                )
            
            if not os.path.exists(backup_path):
                raise Exception('备份文件创建失败')
            
            size_bytes = os.path.getsize(backup_path)
            checksum = _calculate_checksum(backup_path)
            
            backup.file_path = backup_path
            backup.size_bytes = size_bytes
            backup.size = _format_size(size_bytes)
            backup.checksum = checksum
            backup.status = 'completed'
            backup.completed_at = timezone.now()
            backup.save()
            
            _log_backup_event(
                backup, None, 'info',
                f'备份创建成功: {backup_path}, 大小: {backup.size}'
            )
            
            self._cleanup_old_backups()
                
        except Exception as e:
            backup.status = 'failed'
            backup.save()
            _log_backup_event(
                backup, None, 'error',
                f'备份执行失败: {str(e)}',
                {'exception': str(e)}
            )
            raise

    def _get_table_list(self, conn: sqlite3.Connection) -> List[str]:
        """安全获取所有表名"""
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        tables = []
        for row in cursor.fetchall():
            table_name = row[0]
            if is_safe_table_name(table_name):
                tables.append(table_name)
            else:
                logger.warning(f"跳过不安全的表名: {table_name}")
        return tables

    def _backup_sqlite(self, name: str, backup_dir: str, timestamp: str) -> str:
        """SQLite数据库备份"""
        db_path = _get_database_path()
        if not os.path.exists(db_path):
            raise Exception(f'数据库文件不存在: {db_path}')
        
        backup_filename = f'{name}_{timestamp}.db'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        if not is_safe_path(backup_dir, backup_path):
            raise BackupSecurityError("不安全的备份路径")
        
        shutil.copy2(db_path, backup_path)
        
        return backup_path

    def _backup_sql(self, name: str, backup_dir: str, timestamp: str) -> str:
        """SQL格式备份（安全版本）"""
        backup_filename = f'{name}_{timestamp}.sql'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        if not is_safe_path(backup_dir, backup_path):
            raise BackupSecurityError("不安全的备份路径")
        
        db_path = _get_database_path()
        
        with get_db_connection(db_path) as conn:
            cursor = conn.cursor()
            tables = self._get_table_list(conn)
            
            with open(backup_path, 'w', encoding='utf-8') as f:
                f.write(f"-- 教务管理系统数据库备份\n")
                f.write(f"-- 生成时间: {timezone.now().isoformat()}\n\n")
                f.write("PRAGMA foreign_keys=OFF;\n\n")
                
                for table_name in tables:
                    cursor.execute(
                        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                        (table_name,)
                    )
                    result = cursor.fetchone()
                    if result and result[0]:
                        f.write(f'{result[0]};\n\n')
                    
                    cursor.execute(f"SELECT * FROM `{table_name}`")
                    rows = cursor.fetchall()
                    
                    if rows:
                        cursor.execute(f"PRAGMA table_info(`{table_name}`)")
                        columns = [col[1] for col in cursor.fetchall()]
                        
                        for row in rows:
                            values = []
                            for val in row:
                                if val is None:
                                    values.append('NULL')
                                elif isinstance(val, str):
                                    escaped_val = val.replace("'", "''")
                                    values.append(f"'{escaped_val}'")
                                elif isinstance(val, (int, float)):
                                    values.append(str(val))
                                elif isinstance(val, bytes):
                                    hex_val = val.hex()
                                    values.append(f"X'{hex_val}'")
                                else:
                                    escaped_val = str(val).replace("'", "''")
                                    values.append(f"'{escaped_val}'")
                            
                            col_str = ', '.join([f'`{c}`' for c in columns])
                            val_str = ', '.join(values)
                            insert_sql = f"INSERT INTO `{table_name}` ({col_str}) VALUES ({val_str});\n"
                            f.write(insert_sql)
                    
                    f.write('\n')
                
                f.write("PRAGMA foreign_keys=ON;\n")
        
        return backup_path

    def _backup_json(self, name: str, backup_dir: str, timestamp: str) -> str:
        """JSON格式备份（安全版本）"""
        backup_filename = f'{name}_{timestamp}.json'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        if not is_safe_path(backup_dir, backup_path):
            raise BackupSecurityError("不安全的备份路径")
        
        db_path = _get_database_path()
        
        with get_db_connection(db_path) as conn:
            tables = self._get_table_list(conn)
            
            backup_data = {
                'backup_info': {
                    'name': name,
                    'format': 'json',
                    'created_at': timezone.now().isoformat(),
                    'version': '1.0'
                },
                'tables': {}
            }
            
            for table_name in tables:
                cursor = conn.cursor()
                cursor.execute(f"SELECT * FROM `{table_name}`")
                rows = cursor.fetchall()
                
                cursor.execute(f"PRAGMA table_info(`{table_name}`)")
                columns = [col[1] for col in cursor.fetchall()]
                
                backup_data['tables'][table_name] = [
                    {columns[i]: self._json_serialize(row[i]) for i in range(len(columns))}
                    for row in rows
                ]
        
        with open(backup_path, 'w', encoding='utf-8') as f:
            json.dump(backup_data, f, ensure_ascii=False, indent=2, default=str)
        
        return backup_path

    def _json_serialize(self, value: Any) -> Any:
        """安全序列化值为JSON"""
        if isinstance(value, bytes):
            return value.hex()
        return value

    def _backup_csv(self, name: str, backup_dir: str, timestamp: str) -> str:
        """CSV格式备份（安全版本）"""
        csv_dir = os.path.join(backup_dir, f'{name}_{timestamp}')
        
        if not is_safe_path(backup_dir, csv_dir):
            raise BackupSecurityError("不安全的备份路径")
        
        os.makedirs(csv_dir, exist_ok=True)
        
        db_path = _get_database_path()
        
        with get_db_connection(db_path) as conn:
            tables = self._get_table_list(conn)
            
            for table_name in tables:
                safe_table_name = sanitize_filename(table_name)
                csv_path = os.path.join(csv_dir, f'{safe_table_name}.csv')
                
                if not is_safe_path(csv_dir, csv_path):
                    logger.warning(f"跳过不安全的CSV路径: {csv_path}")
                    continue
                
                cursor = conn.cursor()
                cursor.execute(f"SELECT * FROM `{table_name}`")
                rows = cursor.fetchall()
                
                if rows:
                    cursor.execute(f"PRAGMA table_info(`{table_name}`)")
                    columns = [col[1] for col in cursor.fetchall()]
                    
                    with open(csv_path, 'w', encoding='utf-8', newline='') as f:
                        writer = csv.writer(f)
                        writer.writerow(columns)
                        for row in rows:
                            safe_row = [
                                cell.hex() if isinstance(cell, bytes) else cell
                                for cell in row
                            ]
                            writer.writerow(safe_row)
        
        return csv_dir

    def _compress_file_safe(self, file_path: str, backup: Backup) -> str:
        """安全压缩文件"""
        if os.path.isdir(file_path):
            archive_path = f'{file_path}.tar.gz'
            with tarfile.open(archive_path, 'w:gz') as tar:
                for root, dirs, files in os.walk(file_path):
                    for filename in files:
                        full_path = os.path.join(root, filename)
                        if is_safe_path(file_path, full_path):
                            arcname = os.path.relpath(full_path, file_path)
                            if '..' not in arcname and not arcname.startswith('/'):
                                tar.add(full_path, arcname=arcname)
            
            shutil.rmtree(file_path)
            return archive_path
        else:
            gz_path = f'{file_path}.gz'
            with open(file_path, 'rb') as f_in:
                with gzip.open(gz_path, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            
            os.remove(file_path)
            return gz_path

    def _decompress_file_safe(self, file_path: str, backup: Backup) -> str:
        """安全解压文件（防止路径遍历攻击）"""
        base_dir = os.path.dirname(file_path)
        
        is_safe, message = validate_archive_security(file_path)
        if not is_safe:
            _log_backup_event(
                backup, None, 'error',
                f'归档文件安全检查失败: {message}'
            )
            raise BackupSecurityError(f'归档文件安全检查失败: {message}')
        
        if file_path.endswith('.tar.gz'):
            extract_dir = file_path[:-7]
            
            os.makedirs(extract_dir, exist_ok=True)
            
            with tarfile.open(file_path, 'r:*') as tar:
                for member in tar.getmembers():
                    if member.islnk() or member.issym():
                        _log_backup_event(
                            backup, None, 'warning',
                            f'跳过符号链接: {member.name}'
                        )
                        continue
                    
                    if '..' in member.name or member.name.startswith('/'):
                        _log_backup_event(
                            backup, None, 'warning',
                            f'跳过危险路径: {member.name}'
                        )
                        continue
                    
                    target_path = os.path.join(extract_dir, member.name)
                    
                    if not is_safe_path(extract_dir, target_path):
                        _log_backup_event(
                            backup, None, 'warning',
                            f'路径遍历检测，跳过: {member.name}'
                        )
                        continue
                    
                    if member.isdir():
                        os.makedirs(target_path, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(target_path), exist_ok=True)
                        with tar.extractfile(member) as source:
                            with open(target_path, 'wb') as target:
                                shutil.copyfileobj(source, target)
            
            return extract_dir
        
        elif file_path.endswith('.gz') and not file_path.endswith('.tar.gz'):
            extract_path = file_path[:-3]
            
            with gzip.open(file_path, 'rb') as f_in:
                with open(extract_path, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            
            return extract_path
        
        return file_path

    def _cleanup_old_backups(self) -> None:
        """清理旧备份"""
        max_backups = getattr(settings, 'MAX_BACKUP_FILES', 10)
        backups = Backup.objects.filter(status='completed').order_by('-created_at')
        
        if backups.count() > max_backups:
            old_backups = backups[max_backups:]
            for backup in old_backups:
                try:
                    if backup.file_path and os.path.exists(backup.file_path):
                        if os.path.isdir(backup.file_path):
                            shutil.rmtree(backup.file_path)
                        else:
                            os.remove(backup.file_path)
                        _log_backup_event(
                            backup, None, 'info',
                            f'清理旧备份文件: {backup.file_path}'
                        )
                    backup.delete()
                except Exception as e:
                    logger.error(f'清理旧备份失败: {e}')
                    _log_backup_event(
                        backup, None, 'warning',
                        f'清理旧备份失败: {str(e)}'
                    )

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        """恢复备份（安全版本）"""
        backup = self.get_object()
        
        if backup.status != 'completed':
            return Response(
                {'error': '备份未完成，无法恢复'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not os.path.exists(backup.file_path):
            return Response(
                {'error': '备份文件不存在'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        _log_backup_event(
            backup, None, 'info',
            '开始恢复备份',
            request=request
        )
        
        try:
            db_path = _get_database_path()
            
            if os.path.exists(db_path):
                timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
                current_backup = f'{db_path}.{timestamp}.bak'
                shutil.copy2(db_path, current_backup)
                _log_backup_event(
                    backup, None, 'info',
                    f'当前数据库已备份到: {current_backup}'
                )
            else:
                current_backup = None
            
            restore_path = backup.file_path
            if backup.is_compressed:
                restore_path = self._decompress_file_safe(backup.file_path, backup)
            
            if backup.format == 'sqlite':
                self._restore_sqlite(backup, restore_path, db_path)
            elif backup.format == 'sql':
                self._restore_sql(backup, restore_path, db_path)
            elif backup.format == 'json':
                self._restore_json(backup, restore_path, db_path)
            else:
                raise ValueError(f'不支持的恢复格式: {backup.format}')
            
            _log_backup_event(
                backup, None, 'info',
                '备份恢复成功'
            )
            
            return Response({
                'message': '备份恢复成功', 
                'current_backup': current_backup
            })
            
        except BackupSecurityError as e:
            _log_backup_event(
                backup, None, 'error',
                f'备份恢复安全错误: {str(e)}'
            )
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            _log_backup_event(
                backup, None, 'error',
                f'备份恢复失败: {str(e)}'
            )
            return Response(
                {'error': f'恢复失败: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _restore_sqlite(self, backup: Backup, backup_path: str, db_path: str) -> None:
        """恢复SQLite备份"""
        if os.path.isdir(backup_path):
            db_file = None
            for filename in os.listdir(backup_path):
                if filename.endswith('.db'):
                    candidate = os.path.join(backup_path, filename)
                    if is_safe_path(backup_path, candidate):
                        db_file = candidate
                        break
            
            if db_file is None:
                raise Exception('未找到SQLite数据库文件')
            backup_path = db_file
        
        if not os.path.exists(backup_path):
            raise Exception(f'备份文件不存在: {backup_path}')
        
        shutil.copy2(backup_path, db_path)

    def _restore_sql(self, backup: Backup, backup_path: str, db_path: str) -> None:
        """从SQL恢复（安全版本）"""
        if os.path.isdir(backup_path):
            sql_file = None
            for filename in os.listdir(backup_path):
                if filename.endswith('.sql'):
                    candidate = os.path.join(backup_path, filename)
                    if is_safe_path(backup_path, candidate):
                        sql_file = candidate
                        break
            
            if sql_file is None:
                raise Exception('未找到SQL文件')
            backup_path = sql_file
        
        with open(backup_path, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        dangerous_keywords = ['DROP', 'DELETE', 'TRUNCATE', 'ALTER', 'CREATE TABLE']
        for keyword in dangerous_keywords:
            if keyword.upper() in sql_content.upper():
                _log_backup_event(
                    backup, None, 'warning',
                    f'SQL文件包含潜在危险操作: {keyword}'
                )
        
        with get_db_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.executescript(sql_content)
            conn.commit()
        
        _log_backup_event(
            backup, None, 'info',
            f'SQL恢复完成: {backup_path}'
        )

    def _restore_json(self, backup: Backup, backup_path: str, db_path: str) -> None:
        """从JSON恢复（安全版本）"""
        if os.path.isdir(backup_path):
            json_file = None
            for filename in os.listdir(backup_path):
                if filename.endswith('.json'):
                    candidate = os.path.join(backup_path, filename)
                    if is_safe_path(backup_path, candidate):
                        json_file = candidate
                        break
            
            if json_file is None:
                raise Exception('未找到JSON文件')
            backup_path = json_file
        
        with open(backup_path, 'r', encoding='utf-8') as f:
            backup_data = json.load(f)
        
        tables = backup_data.get('tables', {})
        
        with get_db_connection(db_path) as conn:
            cursor = conn.cursor()
            
            for table_name, rows in tables.items():
                if not is_safe_table_name(table_name):
                    _log_backup_event(
                        backup, None, 'warning',
                        f'跳过不安全的表名: {table_name}'
                    )
                    continue
                
                if not rows:
                    continue
                
                columns = list(rows[0].keys())
                placeholders = ', '.join(['?'] * len(columns))
                col_str = ', '.join([f'`{c}`' for c in columns])
                
                cursor.execute(f"DELETE FROM `{table_name}`")
                
                for row in rows:
                    values = [row.get(col) for col in columns]
                    cursor.execute(
                        f"INSERT INTO `{table_name}` ({col_str}) VALUES ({placeholders})",
                        values
                    )
            
            conn.commit()
        
        _log_backup_event(
            backup, None, 'info',
            f'JSON恢复完成: {backup_path}'
        )

    @action(detail=True, methods=['post'])
    def verify(self, request, pk=None):
        """验证备份完整性"""
        backup = self.get_object()
        
        if backup.status != 'completed':
            return Response(
                {'error': '备份未完成，无法验证'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not os.path.exists(backup.file_path):
            return Response(
                {'error': '备份文件不存在'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        _log_backup_event(
            backup, None, 'info',
            '开始验证备份完整性',
            request=request
        )
        
        try:
            current_checksum = _calculate_checksum(backup.file_path)
            is_valid = current_checksum == backup.checksum
            size_bytes = os.path.getsize(backup.file_path)
            
            result = {
                'is_valid': is_valid,
                'backup_id': backup.id,
                'backup_name': backup.name,
                'stored_checksum': backup.checksum,
                'current_checksum': current_checksum,
                'file_size': _format_size(size_bytes),
                'file_size_bytes': size_bytes,
                'verified_at': timezone.now().isoformat()
            }
            
            if is_valid:
                _log_backup_event(
                    backup, None, 'info',
                    '备份验证通过'
                )
            else:
                _log_backup_event(
                    backup, None, 'warning',
                    '备份验证失败 - 校验和不匹配'
                )
            
            return Response(result)
            
        except Exception as e:
            _log_backup_event(
                backup, None, 'error',
                f'备份验证失败: {str(e)}'
            )
            return Response(
                {'error': f'验证失败: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['post'])
    def auto_backup(self, request):
        """自动备份"""
        if self._check_concurrent_backup():
            raise BackupInProgressError("当前有备份操作正在进行中")
        
        backup_name = f'自动备份_{timezone.now().strftime("%Y%m%d_%H%M%S")}'
        
        backup = Backup.objects.create(
            name=backup_name,
            created_by=request.user,
            status='pending',
            backup_type='full',
            format='sqlite',
            is_compressed=True,
            description='系统自动备份'
        )
        
        _log_backup_event(
            backup, None, 'info',
            f'开始自动备份: {backup_name}',
            request=request
        )
        
        try:
            self._execute_backup(backup)
            serializer = self.get_serializer(backup)
            return Response(serializer.data)
        except Exception as e:
            return Response(
                {'error': f'自动备份失败: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """备份统计信息"""
        total_backups = Backup.objects.count()
        completed_backups = Backup.objects.filter(status='completed').count()
        failed_backups = Backup.objects.filter(status='failed').count()
        pending_backups = Backup.objects.filter(status='pending').count()
        
        completed = Backup.objects.filter(status='completed', size_bytes__isnull=False)
        total_size_bytes = sum(b.size_bytes for b in completed)
        
        latest_backup = Backup.objects.filter(
            status='completed'
        ).order_by('-created_at').first()
        
        type_stats = Backup.objects.values('backup_type').annotate(count=Count('id'))
        format_stats = Backup.objects.values('format').annotate(count=Count('id'))
        
        last_7_days = timezone.now() - timedelta(days=7)
        recent_stats = Backup.objects.filter(
            created_at__gte=last_7_days
        ).values('status').annotate(count=Count('id'))
        
        return Response({
            'overview': {
                'total_backups': total_backups,
                'completed_backups': completed_backups,
                'failed_backups': failed_backups,
                'pending_backups': pending_backups,
                'total_size': _format_size(total_size_bytes) if total_size_bytes else '0 B',
                'total_size_bytes': total_size_bytes,
            },
            'latest_backup': {
                'name': latest_backup.name,
                'created_at': latest_backup.created_at.isoformat(),
                'size': latest_backup.size
            } if latest_backup else None,
            'type_statistics': list(type_stats),
            'format_statistics': list(format_stats),
            'last_7_days': list(recent_stats)
        })

    @action(detail=True, methods=['get'])
    def logs(self, request, pk=None):
        """获取备份日志"""
        backup = self.get_object()
        logs = backup.logs.all().order_by('-created_at')
        serializer = BackupLogSerializer(logs, many=True)
        return Response(serializer.data)

    def perform_destroy(self, instance):
        """执行备份删除"""
        _log_backup_event(
            instance, None, 'info',
            '删除备份记录',
            request=self.request
        )
        
        if instance.file_path and os.path.exists(instance.file_path):
            try:
                if os.path.isdir(instance.file_path):
                    shutil.rmtree(instance.file_path)
                else:
                    os.remove(instance.file_path)
                _log_backup_event(
                    instance, None, 'info',
                    f'备份文件已删除: {instance.file_path}'
                )
            except Exception as e:
                _log_backup_event(
                    instance, None, 'warning',
                    f'删除备份文件失败: {str(e)}'
                )
        
        instance.delete()


class BackupScheduleViewSet(viewsets.ModelViewSet):
    """备份调度计划视图集"""
    queryset = BackupSchedule.objects.all()
    serializer_class = BackupScheduleSerializer

    def get_permissions(self) -> List[permissions.BasePermission]:
        """根据操作类型设置权限"""
        return [permissions.IsAdminUser()]

    def get_serializer_class(self) -> type:
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return BackupScheduleCreateSerializer
        return BackupScheduleSerializer

    def perform_create(self, serializer):
        """创建调度计划"""
        schedule = serializer.save(created_by=self.request.user)
        self._calculate_next_run(schedule)
        
        _log_backup_event(
            None, schedule, 'info',
            f'创建备份调度计划: {schedule.name}',
            request=self.request
        )

    def perform_update(self, serializer):
        """更新调度计划"""
        schedule = serializer.save()
        self._calculate_next_run(schedule)
        
        _log_backup_event(
            None, schedule, 'info',
            f'更新备份调度计划: {schedule.name}',
            request=self.request
        )

    def _calculate_next_run(self, schedule: BackupSchedule) -> None:
        """计算下次执行时间"""
        now = timezone.now()
        
        if schedule.frequency == 'daily':
            next_run = now.replace(
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                next_run += timedelta(days=1)
        
        elif schedule.frequency == 'weekly':
            next_run = now.replace(
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            days_ahead = schedule.weekday - now.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            next_run += timedelta(days=days_ahead)
        
        elif schedule.frequency == 'monthly':
            next_run = now.replace(
                day=min(schedule.day_of_month, 28),
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                if next_run.month == 12:
                    next_run = next_run.replace(year=next_run.year + 1, month=1)
                else:
                    next_run = next_run.replace(month=next_run.month + 1)
        
        elif schedule.frequency == 'hourly':
            next_run = now.replace(
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                next_run += timedelta(hours=1)
        else:
            next_run = None
        
        schedule.next_run_at = next_run
        schedule.save()

    @action(detail=True, methods=['post'])
    def run_now(self, request, pk=None):
        """立即执行调度计划"""
        schedule = self.get_object()
        
        if not schedule.is_active:
            return Response(
                {'error': '调度计划未启用'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        _log_backup_event(
            None, schedule, 'info',
            f'手动执行调度计划: {schedule.name}',
            request=request
        )
        
        try:
            backup_name = f'{sanitize_filename(schedule.name)}_{timezone.now().strftime("%Y%m%d_%H%M%S")}'
            
            backup = Backup.objects.create(
                name=backup_name,
                created_by=request.user,
                status='pending',
                backup_type=schedule.backup_type,
                format=schedule.format,
                is_compressed=schedule.is_compressed,
                description=f'由调度计划执行: {schedule.name}'
            )
            
            schedule.last_run_at = timezone.now()
            self._calculate_next_run(schedule)
            schedule.save()
            
            backup_view = BackupViewSet()
            backup_view._execute_backup(backup)
            
            return Response({
                'message': '调度计划执行成功',
                'backup_id': backup.id,
                'backup_name': backup.name
            })
        except Exception as e:
            _log_backup_event(
                None, schedule, 'error',
                f'调度计划执行失败: {str(e)}'
            )
            return Response(
                {'error': f'执行失败: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['post'])
    def toggle(self, request, pk=None):
        """启用/禁用调度计划"""
        schedule = self.get_object()
        schedule.is_active = not schedule.is_active
        schedule.save()
        
        if schedule.is_active:
            self._calculate_next_run(schedule)
        
        _log_backup_event(
            None, schedule, 'info',
            f'调度计划已{"启用" if schedule.is_active else "禁用"}: {schedule.name}',
            request=request
        )
        
        return Response({
            'message': f'调度计划已{"启用" if schedule.is_active else "禁用"}',
            'is_active': schedule.is_active
        })

    @action(detail=False, methods=['get'])
    def upcoming(self, request):
        """获取即将执行的调度计划"""
        now = timezone.now()
        upcoming = BackupSchedule.objects.filter(
            is_active=True,
            next_run_at__isnull=False,
            next_run_at__gte=now
        ).order_by('next_run_at')[:10]
        
        serializer = self.get_serializer(upcoming, many=True)
        return Response(serializer.data)


class BackupLogViewSet(viewsets.ReadOnlyModelViewSet):
    """备份日志视图集（只读）"""
    queryset = BackupLog.objects.all()
    serializer_class = BackupLogSerializer

    def get_permissions(self) -> List[permissions.BasePermission]:
        """设置权限"""
        return [permissions.IsAdminUser()]

    def get_queryset(self):
        """过滤查询集"""
        queryset = super().get_queryset()
        
        backup_id = self.request.query_params.get('backup_id')
        if backup_id:
            queryset = queryset.filter(backup_id=backup_id)
        
        schedule_id = self.request.query_params.get('schedule_id')
        if schedule_id:
            queryset = queryset.filter(schedule_id=schedule_id)
        
        level = self.request.query_params.get('level')
        if level:
            queryset = queryset.filter(level=level)
        
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        
        if start_date:
            queryset = queryset.filter(created_at__gte=start_date)
        if end_date:
            queryset = queryset.filter(created_at__lte=end_date)
        
        return queryset.order_by('-created_at')
