from rest_framework import serializers
from .models import CourseSelection, SelectionPeriod, SelectionRule
from apps.students.serializers import StudentSerializer
from apps.schedules.serializers import ScheduleSerializer


class CourseSelectionSerializer(serializers.ModelSerializer):
    """选课记录序列化器"""
    student = StudentSerializer()
    schedule = ScheduleSerializer()

    class Meta:
        model = CourseSelection
        fields = ['id', 'student', 'schedule', 'selection_time', 'status', 'grade']


class CourseSelectionCreateSerializer(serializers.ModelSerializer):
    """选课记录创建序列化器"""
    class Meta:
        model = CourseSelection
        fields = ['schedule']


class SelectionPeriodSerializer(serializers.ModelSerializer):
    """选课周期序列化器"""
    class Meta:
        model = SelectionPeriod
        fields = ['id', 'name', 'semester', 'start_time', 'end_time', 'status']


class SelectionRuleSerializer(serializers.ModelSerializer):
    """选课规则序列化器"""
    class Meta:
        model = SelectionRule
        fields = ['id', 'name', 'semester', 'max_credit', 'min_credit', 'max_courses', 'is_active']
