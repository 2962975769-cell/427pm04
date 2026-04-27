from rest_framework import serializers
from .models import GradeRecord, GradeStatistics
from apps.selections.serializers import CourseSelectionSerializer
from apps.users.serializers import UserSerializer


class GradeRecordSerializer(serializers.ModelSerializer):
    """成绩记录序列化器"""
    selection = CourseSelectionSerializer()
    approved_by = UserSerializer()

    class Meta:
        model = GradeRecord
        fields = ['id', 'selection', 'regular_score', 'midterm_score', 'final_score', 'total_score', 'grade', 'status', 'submitted_at', 'approved_at', 'approved_by']


class GradeRecordCreateSerializer(serializers.ModelSerializer):
    """成绩记录创建序列化器"""
    class Meta:
        model = GradeRecord
        fields = ['selection', 'regular_score', 'midterm_score', 'final_score', 'total_score', 'grade']


class GradeRecordUpdateSerializer(serializers.ModelSerializer):
    """成绩记录更新序列化器"""
    class Meta:
        model = GradeRecord
        fields = ['regular_score', 'midterm_score', 'final_score', 'total_score', 'grade']


class GradeStatisticsSerializer(serializers.ModelSerializer):
    """成绩统计序列化器"""
    class Meta:
        model = GradeStatistics
        fields = ['id', 'course', 'semester', 'average_score', 'highest_score', 'lowest_score', 'pass_rate', 'excellent_rate', 'data_count', 'created_at']
