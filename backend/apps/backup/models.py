from django.db import models
from django.utils import timezone
from django.conf import settings
import os


class Backup(models.Model):
    """备份模型"""
    
    TYPE_CHOICES = (
        ('full', '完整备份'),
        ('incremental', '增量备份'),
        ('differential', '差异备份'),
    )
    
    FORMAT_CHOICES = (
        ('sqlite', 'SQLite数据库文件'),
        ('sql', 'SQL导出文件'),
        ('json', 'JSON格式'),
        ('csv', 'CSV格式'),
    )
    
    name = models.CharField('备份名称', max_length=100)
    file_path = models.CharField('备份文件路径', max_length=255)
    size = models.CharField('备份文件大小', max_length=50, blank=True, null=True)
    size_bytes = models.BigIntegerField('文件大小（字节）', blank=True, null=True)
    status = models.CharField('状态', max_length=20, choices=(
        ('pending', '备份中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('verifying', '验证中'),
    ))
    backup_type = models.CharField('备份类型', max_length=20, choices=TYPE_CHOICES, default='full')
    format = models.CharField('备份格式', max_length=20, choices=FORMAT_CHOICES, default='sqlite')
    checksum = models.CharField('校验和', max_length=64, blank=True, null=True)
    description = models.TextField('备份描述', blank=True, null=True)
    is_compressed = models.BooleanField('是否压缩', default=True)
    data_range_start = models.DateTimeField('数据范围开始', blank=True, null=True)
    data_range_end = models.DateTimeField('数据范围结束', blank=True, null=True)
    
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='created_backups', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)

    class Meta:
        verbose_name = '备份'
        verbose_name_plural = '备份'
        ordering = ['-created_at']

    def __str__(self):
        return self.name
    
    def get_backup_dir(self):
        """获取备份目录"""
        base_dir = getattr(settings, 'BACKUP_DIR', 'backups')
        date_dir = timezone.now().strftime('%Y%m%d')
        return os.path.join(base_dir, date_dir)


class BackupSchedule(models.Model):
    """备份调度计划模型"""
    
    FREQUENCY_CHOICES = (
        ('daily', '每日'),
        ('weekly', '每周'),
        ('monthly', '每月'),
        ('hourly', '每小时'),
    )
    
    WEEKDAY_CHOICES = (
        (0, '周一'),
        (1, '周二'),
        (2, '周三'),
        (3, '周四'),
        (4, '周五'),
        (5, '周六'),
        (6, '周日'),
    )
    
    name = models.CharField('计划名称', max_length=100)
    frequency = models.CharField('执行频率', max_length=20, choices=FREQUENCY_CHOICES, default='daily')
    scheduled_time = models.TimeField('执行时间', default='02:00:00')
    weekday = models.IntegerField('执行星期', choices=WEEKDAY_CHOICES, default=0, blank=True, null=True)
    day_of_month = models.IntegerField('执行日期', default=1, blank=True, null=True)
    
    backup_type = models.CharField('备份类型', max_length=20, choices=Backup.TYPE_CHOICES, default='full')
    format = models.CharField('备份格式', max_length=20, choices=Backup.FORMAT_CHOICES, default='sqlite')
    is_compressed = models.BooleanField('是否压缩', default=True)
    retention_days = models.IntegerField('保留天数', default=30)
    
    is_active = models.BooleanField('是否启用', default=True)
    last_run_at = models.DateTimeField('上次执行时间', blank=True, null=True)
    next_run_at = models.DateTimeField('下次执行时间', blank=True, null=True)
    
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='backup_schedules', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '备份调度计划'
        verbose_name_plural = '备份调度计划'

    def __str__(self):
        return self.name


class BackupLog(models.Model):
    """备份日志模型"""
    
    LEVEL_CHOICES = (
        ('info', '信息'),
        ('warning', '警告'),
        ('error', '错误'),
        ('debug', '调试'),
    )
    
    backup = models.ForeignKey(Backup, on_delete=models.CASCADE, related_name='logs', blank=True, null=True)
    schedule = models.ForeignKey(BackupSchedule, on_delete=models.SET_NULL, related_name='logs', blank=True, null=True)
    level = models.CharField('日志级别', max_length=20, choices=LEVEL_CHOICES, default='info')
    message = models.TextField('日志消息')
    details = models.JSONField('详细信息', blank=True, null=True)
    
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '备份日志'
        verbose_name_plural = '备份日志'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_level_display()}: {self.message[:50]}'
