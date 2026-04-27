from rest_framework import serializers
from .models import EvaluationIndicator, Evaluation, EvaluationDetail, Feedback, EvaluationStatistics
from apps.schedules.serializers import ScheduleSerializer
from apps.students.serializers import StudentSerializer
from apps.teachers.serializers import TeacherSerializer


class EvaluationIndicatorSerializer(serializers.ModelSerializer):
    """评价指标序列化器"""
    class Meta:
        model = EvaluationIndicator
        fields = ['id', 'name', 'description', 'weight', 'is_active']


class EvaluationDetailSerializer(serializers.ModelSerializer):
    """评价详情序列化器"""
    indicator = EvaluationIndicatorSerializer()

    class Meta:
        model = EvaluationDetail
        fields = ['id', 'indicator', 'score']


class EvaluationSerializer(serializers.ModelSerializer):
    """评价序列化器"""
    schedule = ScheduleSerializer()
    student = StudentSerializer()
    details = EvaluationDetailSerializer(many=True)

    class Meta:
        model = Evaluation
        fields = ['id', 'schedule', 'student', 'overall_score', 'comment', 'anonymous', 'status', 'created_at', 'submitted_at', 'details']


class EvaluationCreateSerializer(serializers.ModelSerializer):
    """评价创建序列化器"""
    details = EvaluationDetailSerializer(many=True)

    class Meta:
        model = Evaluation
        fields = ['schedule', 'overall_score', 'comment', 'anonymous', 'details']

    def create(self, validated_data):
        """创建评价及详情"""
        details_data = validated_data.pop('details')
        evaluation = Evaluation.objects.create(**validated_data)
        for detail_data in details_data:
            EvaluationDetail.objects.create(evaluation=evaluation, **detail_data)
        return evaluation


class FeedbackSerializer(serializers.ModelSerializer):
    """反馈序列化器"""
    evaluation = EvaluationSerializer()
    teacher = TeacherSerializer()

    class Meta:
        model = Feedback
        fields = ['id', 'evaluation', 'teacher', 'content', 'created_at']


class FeedbackCreateSerializer(serializers.ModelSerializer):
    """反馈创建序列化器"""
    class Meta:
        model = Feedback
        fields = ['evaluation', 'content']


class EvaluationStatisticsSerializer(serializers.ModelSerializer):
    """评价统计序列化器"""
    schedule = ScheduleSerializer()

    class Meta:
        model = EvaluationStatistics
        fields = ['id', 'schedule', 'average_score', 'total_evaluations', 'detail_statistics', 'created_at', 'updated_at']
