from rest_framework import serializers
from .models import AttendanceRecord, AttendanceStatistics, AttendanceWarning
from apps.schedules.serializers import ScheduleSerializer
from apps.students.serializers import StudentSerializer
from apps.users.serializers import UserSerializer


class AttendanceRecordSerializer(serializers.ModelSerializer):
    """考勤记录序列化器"""
    schedule = ScheduleSerializer()
    student = StudentSerializer()
    recorded_by = UserSerializer()

    class Meta:
        model = AttendanceRecord
        fields = ['id', 'schedule', 'student', 'date', 'status', 'reason', 'recorded_by', 'created_at']


class AttendanceRecordCreateSerializer(serializers.ModelSerializer):
    """考勤记录创建序列化器"""
    class Meta:
        model = AttendanceRecord
        fields = ['schedule', 'student', 'date', 'status', 'reason']


class AttendanceStatisticsSerializer(serializers.ModelSerializer):
    """考勤统计序列化器"""
    student = StudentSerializer()
    schedule = ScheduleSerializer()

    class Meta:
        model = AttendanceStatistics
        fields = ['id', 'student', 'schedule', 'total_classes', 'present_count', 'absent_count', 'late_count', 'leave_count', 'attendance_rate', 'updated_at']


class AttendanceWarningSerializer(serializers.ModelSerializer):
    """考勤预警序列化器"""
    student = StudentSerializer()
    schedule = ScheduleSerializer()
    handled_by = UserSerializer()

    class Meta:
        model = AttendanceWarning
        fields = ['id', 'student', 'schedule', 'warning_type', 'message', 'status', 'created_at', 'handled_at', 'handled_by']
