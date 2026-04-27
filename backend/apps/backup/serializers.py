from rest_framework import serializers
from .models import Backup, BackupSchedule, BackupLog
from apps.users.serializers import UserSerializer


class BackupSerializer(serializers.ModelSerializer):
    """备份序列化器"""
    created_by = UserSerializer(read_only=True)

    class Meta:
        model = Backup
        fields = [
            'id', 'name', 'file_path', 'size', 'size_bytes', 
            'status', 'backup_type', 'format', 'checksum', 
            'description', 'is_compressed', 'data_range_start', 
            'data_range_end', 'created_by', 'created_at', 'completed_at'
        ]
        read_only_fields = ['file_path', 'size', 'size_bytes', 'status', 'checksum', 'created_by', 'created_at', 'completed_at']


class BackupCreateSerializer(serializers.ModelSerializer):
    """备份创建序列化器"""
    
    class Meta:
        model = Backup
        fields = ['name', 'backup_type', 'format', 'description', 'is_compressed', 'data_range_start', 'data_range_end']


class BackupScheduleSerializer(serializers.ModelSerializer):
    """备份调度计划序列化器"""
    created_by = UserSerializer(read_only=True)
    
    class Meta:
        model = BackupSchedule
        fields = [
            'id', 'name', 'frequency', 'scheduled_time', 'weekday', 
            'day_of_month', 'backup_type', 'format', 'is_compressed', 
            'retention_days', 'is_active', 'last_run_at', 'next_run_at',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ['last_run_at', 'next_run_at', 'created_by', 'created_at', 'updated_at']


class BackupScheduleCreateSerializer(serializers.ModelSerializer):
    """备份调度计划创建序列化器"""
    
    class Meta:
        model = BackupSchedule
        fields = [
            'name', 'frequency', 'scheduled_time', 'weekday', 
            'day_of_month', 'backup_type', 'format', 'is_compressed', 
            'retention_days', 'is_active'
        ]


class BackupLogSerializer(serializers.ModelSerializer):
    """备份日志序列化器"""
    
    class Meta:
        model = BackupLog
        fields = [
            'id', 'backup', 'schedule', 'level', 'message', 
            'details', 'created_at'
        ]
        read_only_fields = ['created_at']
