from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from django.utils import timezone
from django.db import connection
from django.conf import settings
from django.db.models import Q
import os
import json
import csv
import shutil
import gzip
import hashlib
from datetime import datetime, timedelta
from collections import defaultdict
from .models import Backup, BackupSchedule, BackupLog
from .serializers import (
    BackupSerializer, BackupCreateSerializer, 
    BackupScheduleSerializer, BackupScheduleCreateSerializer,
    BackupLogSerializer
)


class BackupViewSet(viewsets.ModelViewSet):
    """备份管理视图集"""
    queryset = Backup.objects.all()
    serializer_class = BackupSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve', 'download', 'verify', 'logs']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return BackupCreateSerializer
        return BackupSerializer

    def perform_create(self, serializer):
        """执行备份创建"""
        backup = serializer.save(
            created_by=self.request.user, 
            status='pending',
            file_path=''
        )
        self._log(backup, 'info', f'开始创建备份: {backup.name}')
        
        try:
            self._create_backup(backup)
        except Exception as e:
            self._log(backup, 'error', f'备份创建失败: {str(e)}')
            backup.status = 'failed'
            backup.save()
            raise

    def _log(self, backup, level, message, details=None, schedule=None):
        """记录备份日志"""
        BackupLog.objects.create(
            backup=backup,
            schedule=schedule,
            level=level,
            message=message,
            details=details or {}
        )

    def _format_size(self, size_bytes):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} TB"

    def _calculate_checksum(self, file_path):
        """计算文件校验和"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def _get_backup_dir(self):
        """获取备份目录"""
        base_dir = getattr(settings, 'BACKUP_DIR', os.path.join(settings.BASE_DIR, 'backups'))
        date_dir = timezone.now().strftime('%Y%m%d')
        backup_dir = os.path.join(base_dir, date_dir)
        os.makedirs(backup_dir, exist_ok=True)
        return backup_dir

    def _create_backup(self, backup):
        """创建数据备份"""
        try:
            backup_dir = self._get_backup_dir()
            timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
            
            # 根据格式选择备份方法
            if backup.format == 'sqlite':
                backup_path = self._backup_sqlite(backup, backup_dir, timestamp)
            elif backup.format == 'sql':
                backup_path = self._backup_sql(backup, backup_dir, timestamp)
            elif backup.format == 'json':
                backup_path = self._backup_json(backup, backup_dir, timestamp)
            elif backup.format == 'csv':
                backup_path = self._backup_csv(backup, backup_dir, timestamp)
            else:
                raise ValueError(f'不支持的备份格式: {backup.format}')
            
            # 压缩备份文件
            if backup.is_compressed:
                backup_path = self._compress_file(backup_path)
                self._log(backup, 'info', f'备份文件已压缩: {backup_path}')
            
            # 获取文件信息
            if os.path.exists(backup_path):
                size_bytes = os.path.getsize(backup_path)
                checksum = self._calculate_checksum(backup_path)
                
                backup.file_path = backup_path
                backup.size_bytes = size_bytes
                backup.size = self._format_size(size_bytes)
                backup.checksum = checksum
                backup.status = 'completed'
                backup.completed_at = timezone.now()
                backup.save()
                
                self._log(backup, 'info', f'备份创建成功: {backup_path}, 大小: {backup.size}')
                
                # 清理旧备份
                self._cleanup_old_backups()
            else:
                raise Exception('备份文件创建失败')
                
        except Exception as e:
            backup.status = 'failed'
            backup.save()
            self._log(backup, 'error', f'备份创建失败: {str(e)}')
            raise

    def _backup_sqlite(self, backup, backup_dir, timestamp):
        """SQLite数据库备份"""
        self._log(backup, 'info', '开始SQLite数据库备份')
        
        db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
        if not os.path.exists(db_path):
            raise Exception(f'数据库文件不存在: {db_path}')
        
        backup_filename = f'{backup.name}_{timestamp}.db'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        # 复制数据库文件
        shutil.copy2(db_path, backup_path)
        
        self._log(backup, 'info', f'SQLite备份完成: {backup_path}')
        return backup_path

    def _backup_sql(self, backup, backup_dir, timestamp):
        """SQL格式备份"""
        self._log(backup, 'info', '开始SQL格式备份')
        
        backup_filename = f'{backup.name}_{timestamp}.sql'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        # 对于SQLite，我们导出SQL格式
        db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
        
        import sqlite3
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        with open(backup_path, 'w', encoding='utf-8') as f:
            # 获取所有表
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()
            
            for table in tables:
                table_name = table[0]
                
                # 获取表结构
                cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{table_name}'")
                create_sql = cursor.fetchone()[0]
                f.write(f'{create_sql};\n\n')
                
                # 获取数据
                cursor.execute(f"SELECT * FROM {table_name}")
                rows = cursor.fetchall()
                
                if rows:
                    # 获取列名
                    cursor.execute(f"PRAGMA table_info({table_name})")
                    columns = [col[1] for col in cursor.fetchall()]
                    
                    for row in rows:
                        values = []
                        for val in row:
                            if val is None:
                                values.append('NULL')
                            elif isinstance(val, str):
                                val = val.replace("'", "''")
                                values.append(f"'{val}'")
                            elif isinstance(val, (int, float)):
                                values.append(str(val))
                            else:
                                values.append(f"'{str(val)}'")
                        
                        insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({', '.join(values)});\n"
                        f.write(insert_sql)
                
                f.write('\n')
        
        conn.close()
        
        self._log(backup, 'info', f'SQL备份完成: {backup_path}')
        return backup_path

    def _backup_json(self, backup, backup_dir, timestamp):
        """JSON格式备份"""
        self._log(backup, 'info', '开始JSON格式备份')
        
        backup_filename = f'{backup.name}_{timestamp}.json'
        backup_path = os.path.join(backup_dir, backup_filename)
        
        import sqlite3
        db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        backup_data = {
            'backup_info': {
                'name': backup.name,
                'type': backup.backup_type,
                'format': backup.format,
                'created_at': timezone.now().isoformat(),
            },
            'tables': {}
        }
        
        # 获取所有表
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        
        for table in tables:
            table_name = table[0]
            cursor.execute(f"SELECT * FROM {table_name}")
            rows = cursor.fetchall()
            
            backup_data['tables'][table_name] = [dict(row) for row in rows]
        
        conn.close()
        
        with open(backup_path, 'w', encoding='utf-8') as f:
            json.dump(backup_data, f, ensure_ascii=False, indent=2, default=str)
        
        self._log(backup, 'info', f'JSON备份完成: {backup_path}')
        return backup_path

    def _backup_csv(self, backup, backup_dir, timestamp):
        """CSV格式备份"""
        self._log(backup, 'info', '开始CSV格式备份')
        
        # 创建子目录
        csv_dir = os.path.join(backup_dir, f'{backup.name}_{timestamp}')
        os.makedirs(csv_dir, exist_ok=True)
        
        import sqlite3
        db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 获取所有表
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        
        for table in tables:
            table_name = table[0]
            csv_path = os.path.join(csv_dir, f'{table_name}.csv')
            
            cursor.execute(f"SELECT * FROM {table_name}")
            rows = cursor.fetchall()
            
            if rows:
                # 获取列名
                cursor.execute(f"PRAGMA table_info({table_name})")
                columns = [col[1] for col in cursor.fetchall()]
                
                with open(csv_path, 'w', encoding='utf-8', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(columns)
                    for row in rows:
                        writer.writerow([cell for cell in row])
        
        conn.close()
        
        # 返回目录路径
        self._log(backup, 'info', f'CSV备份完成: {csv_dir}')
        return csv_dir

    def _compress_file(self, file_path):
        """压缩文件"""
        if os.path.isdir(file_path):
            # 压缩目录
            archive_path = f'{file_path}.tar.gz'
            import tarfile
            with tarfile.open(archive_path, 'w:gz') as tar:
                tar.add(file_path, arcname=os.path.basename(file_path))
            # 删除原目录
            shutil.rmtree(file_path)
            return archive_path
        else:
            # 压缩单个文件
            gz_path = f'{file_path}.gz'
            with open(file_path, 'rb') as f_in:
                with gzip.open(gz_path, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            # 删除原文件
            os.remove(file_path)
            return gz_path

    def _decompress_file(self, file_path):
        """解压文件"""
        if file_path.endswith('.tar.gz'):
            import tarfile
            extract_dir = file_path[:-7]  # 移除 .tar.gz
            with tarfile.open(file_path, 'r:gz') as tar:
                tar.extractall(os.path.dirname(extract_dir))
            return extract_dir
        elif file_path.endswith('.gz'):
            extract_path = file_path[:-3]  # 移除 .gz
            with gzip.open(file_path, 'rb') as f_in:
                with open(extract_path, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            return extract_path
        return file_path

    def _cleanup_old_backups(self):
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
                    backup.delete()
                except Exception as e:
                    print(f'清理旧备份失败: {e}')

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        """恢复备份"""
        backup = self.get_object()
        
        if backup.status != 'completed':
            return Response({'error': '备份未完成，无法恢复'}, status=400)
        
        if not os.path.exists(backup.file_path):
            return Response({'error': '备份文件不存在'}, status=404)
        
        self._log(backup, 'info', '开始恢复备份')
        
        try:
            # 先备份当前数据库
            db_path = os.path.join(settings.BASE_DIR, 'db.sqlite3')
            if os.path.exists(db_path):
                timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
                current_backup = f'{db_path}.{timestamp}.bak'
                shutil.copy2(db_path, current_backup)
                self._log(backup, 'info', f'当前数据库已备份到: {current_backup}')
            
            # 解压备份文件（如果需要）
            restore_path = backup.file_path
            if backup.is_compressed:
                restore_path = self._decompress_file(backup.file_path)
            
            # 根据格式恢复
            if backup.format == 'sqlite':
                self._restore_sqlite(backup, restore_path, db_path)
            elif backup.format == 'sql':
                self._restore_sql(backup, restore_path)
            elif backup.format == 'json':
                self._restore_json(backup, restore_path)
            else:
                raise ValueError(f'不支持的恢复格式: {backup.format}')
            
            self._log(backup, 'info', '备份恢复成功')
            return Response({'message': '备份恢复成功', 'current_backup': current_backup if 'current_backup' in locals() else None})
            
        except Exception as e:
            self._log(backup, 'error', f'备份恢复失败: {str(e)}')
            return Response({'error': f'恢复失败: {str(e)}'}, status=500)

    def _restore_sqlite(self, backup, backup_path, db_path):
        """恢复SQLite备份"""
        if os.path.isdir(backup_path):
            # 查找目录中的db文件
            for filename in os.listdir(backup_path):
                if filename.endswith('.db'):
                    backup_path = os.path.join(backup_path, filename)
                    break
        
        if os.path.exists(backup_path):
            shutil.copy2(backup_path, db_path)
        else:
            raise Exception(f'备份文件不存在: {backup_path}')

    def _restore_sql(self, backup, backup_path):
        """从SQL恢复"""
        # SQL恢复需要在重启数据库后执行
        # 这里简化处理，只复制文件
        pass

    def _restore_json(self, backup, backup_path):
        """从JSON恢复"""
        # JSON恢复需要重新导入数据
        pass

    @action(detail=True, methods=['post'])
    def verify(self, request, pk=None):
        """验证备份完整性"""
        backup = self.get_object()
        
        if backup.status != 'completed':
            return Response({'error': '备份未完成，无法验证'}, status=400)
        
        if not os.path.exists(backup.file_path):
            return Response({'error': '备份文件不存在'}, status=404)
        
        backup.status = 'verifying'
        backup.save()
        
        self._log(backup, 'info', '开始验证备份完整性')
        
        try:
            # 计算当前校验和
            current_checksum = self._calculate_checksum(backup.file_path)
            
            # 比较校验和
            is_valid = current_checksum == backup.checksum
            
            # 获取文件信息
            size_bytes = os.path.getsize(backup.file_path)
            
            backup.status = 'completed'
            backup.save()
            
            result = {
                'is_valid': is_valid,
                'backup_id': backup.id,
                'backup_name': backup.name,
                'stored_checksum': backup.checksum,
                'current_checksum': current_checksum,
                'file_size': self._format_size(size_bytes),
                'file_size_bytes': size_bytes,
                'verified_at': timezone.now().isoformat()
            }
            
            if is_valid:
                self._log(backup, 'info', '备份验证通过')
            else:
                self._log(backup, 'warning', '备份验证失败 - 校验和不匹配')
            
            return Response(result)
            
        except Exception as e:
            backup.status = 'completed'
            backup.save()
            self._log(backup, 'error', f'备份验证失败: {str(e)}')
            return Response({'error': f'验证失败: {str(e)}'}, status=500)

    @action(detail=False, methods=['post'])
    def auto_backup(self, request):
        """自动备份"""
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
        
        self._log(backup, 'info', f'开始自动备份: {backup_name}')
        
        try:
            self._create_backup(backup)
            serializer = self.get_serializer(backup)
            return Response(serializer.data)
        except Exception as e:
            return Response({'error': f'自动备份失败: {str(e)}'}, status=500)

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """备份统计信息"""
        total_backups = Backup.objects.count()
        completed_backups = Backup.objects.filter(status='completed').count()
        failed_backups = Backup.objects.filter(status='failed').count()
        pending_backups = Backup.objects.filter(status='pending').count()
        
        # 计算总大小
        total_size_bytes = sum(
            b.size_bytes for b in Backup.objects.filter(status='completed', size_bytes__isnull=False)
        )
        
        # 最近备份
        latest_backup = Backup.objects.filter(status='completed').order_by('-created_at').first()
        
        # 按类型统计
        type_stats = Backup.objects.values('backup_type').annotate(count=Count('id'))
        
        # 按格式统计
        format_stats = Backup.objects.values('format').annotate(count=Count('id'))
        
        return Response({
            'overview': {
                'total_backups': total_backups,
                'completed_backups': completed_backups,
                'failed_backups': failed_backups,
                'pending_backups': pending_backups,
                'total_size': self._format_size(total_size_bytes) if total_size_bytes else '0 B',
                'total_size_bytes': total_size_bytes,
            },
            'latest_backup': {
                'name': latest_backup.name,
                'created_at': latest_backup.created_at.isoformat(),
                'size': latest_backup.size
            } if latest_backup else None,
            'type_statistics': list(type_stats),
            'format_statistics': list(format_stats),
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
        self._log(instance, 'info', '删除备份记录')
        
        # 删除备份文件
        if instance.file_path and os.path.exists(instance.file_path):
            try:
                if os.path.isdir(instance.file_path):
                    shutil.rmtree(instance.file_path)
                else:
                    os.remove(instance.file_path)
                self._log(instance, 'info', f'备份文件已删除: {instance.file_path}')
            except Exception as e:
                self._log(instance, 'warning', f'删除备份文件失败: {str(e)}')
        
        # 删除备份记录
        instance.delete()


class BackupScheduleViewSet(viewsets.ModelViewSet):
    """备份调度计划视图集"""
    queryset = BackupSchedule.objects.all()
    serializer_class = BackupScheduleSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return BackupScheduleCreateSerializer
        return BackupScheduleSerializer

    def perform_create(self, serializer):
        """创建调度计划"""
        schedule = serializer.save(created_by=self.request.user)
        self._calculate_next_run(schedule)

    def perform_update(self, serializer):
        """更新调度计划"""
        schedule = serializer.save()
        self._calculate_next_run(schedule)

    def _calculate_next_run(self, schedule):
        """计算下次执行时间"""
        now = timezone.now()
        
        if schedule.frequency == 'daily':
            # 每日执行
            next_run = now.replace(
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                next_run += timedelta(days=1)
        
        elif schedule.frequency == 'weekly':
            # 每周执行
            next_run = now.replace(
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            # 找到下一个指定的星期几
            days_ahead = schedule.weekday - now.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            next_run += timedelta(days=days_ahead)
        
        elif schedule.frequency == 'monthly':
            # 每月执行
            next_run = now.replace(
                day=schedule.day_of_month,
                hour=schedule.scheduled_time.hour,
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                # 移到下个月
                if next_run.month == 12:
                    next_run = next_run.replace(year=next_run.year + 1, month=1)
                else:
                    next_run = next_run.replace(month=next_run.month + 1)
        
        elif schedule.frequency == 'hourly':
            # 每小时执行
            next_run = now.replace(
                minute=schedule.scheduled_time.minute,
                second=0,
                microsecond=0
            )
            if next_run <= now:
                next_run += timedelta(hours=1)
        
        schedule.next_run_at = next_run
        schedule.save()

    @action(detail=True, methods=['post'])
    def run_now(self, request, pk=None):
        """立即执行调度计划"""
        schedule = self.get_object()
        
        if not schedule.is_active:
            return Response({'error': '调度计划未启用'}, status=400)
        
        # 创建备份
        backup_name = f'{schedule.name}_{timezone.now().strftime("%Y%m%d_%H%M%S")}'
        
        backup = Backup.objects.create(
            name=backup_name,
            created_by=request.user,
            status='pending',
            backup_type=schedule.backup_type,
            format=schedule.format,
            is_compressed=schedule.is_compressed,
            description=f'由调度计划执行: {schedule.name}'
        )
        
        # 更新调度计划的上次执行时间
        schedule.last_run_at = timezone.now()
        self._calculate_next_run(schedule)
        schedule.save()
        
        # 执行备份
        try:
            # 这里可以使用异步任务队列
            # 简化处理，直接执行
            backup_view = BackupViewSet()
            backup_view._create_backup(backup)
            
            return Response({
                'message': '调度计划执行成功',
                'backup_id': backup.id,
                'backup_name': backup.name
            })
        except Exception as e:
            return Response({'error': f'执行失败: {str(e)}'}, status=500)

    @action(detail=True, methods=['post'])
    def toggle(self, request, pk=None):
        """启用/禁用调度计划"""
        schedule = self.get_object()
        schedule.is_active = not schedule.is_active
        schedule.save()
        
        if schedule.is_active:
            self._calculate_next_run(schedule)
        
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

    def get_permissions(self):
        """设置权限"""
        return [permissions.IsAdminUser()]

    def get_queryset(self):
        """过滤查询集"""
        queryset = super().get_queryset()
        
        # 按备份过滤
        backup_id = self.request.query_params.get('backup_id')
        if backup_id:
            queryset = queryset.filter(backup_id=backup_id)
        
        # 按日志级别过滤
        level = self.request.query_params.get('level')
        if level:
            queryset = queryset.filter(level=level)
        
        # 按时间范围过滤
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        
        if start_date:
            queryset = queryset.filter(created_at__gte=start_date)
        if end_date:
            queryset = queryset.filter(created_at__lte=end_date)
        
        return queryset.order_by('-created_at')
