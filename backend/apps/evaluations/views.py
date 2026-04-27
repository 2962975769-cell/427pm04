from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from .models import EvaluationIndicator, Evaluation, EvaluationDetail, Feedback, EvaluationStatistics
from .serializers import EvaluationIndicatorSerializer, EvaluationSerializer, EvaluationCreateSerializer, FeedbackSerializer, FeedbackCreateSerializer, EvaluationStatisticsSerializer


class EvaluationIndicatorViewSet(viewsets.ModelViewSet):
    """评价指标管理视图集"""
    queryset = EvaluationIndicator.objects.all()
    serializer_class = EvaluationIndicatorSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class EvaluationViewSet(viewsets.ModelViewSet):
    """评价管理视图集"""
    queryset = Evaluation.objects.all()
    serializer_class = EvaluationSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        elif self.action in ['create', 'submit', 'my_evaluations']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return EvaluationCreateSerializer
        return EvaluationSerializer

    def perform_create(self, serializer):
        """执行评价创建"""
        serializer.save(student=self.request.user.student_profile, status='draft')

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        """提交评价"""
        evaluation = self.get_object()
        evaluation.status = 'submitted'
        evaluation.submitted_at = timezone.now()
        evaluation.save()
        serializer = self.get_serializer(evaluation)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def my_evaluations(self, request):
        """获取当前学生的评价"""
        user = request.user
        try:
            student = user.student_profile
            evaluations = Evaluation.objects.filter(student=student)
            serializer = self.get_serializer(evaluations, many=True)
            return Response(serializer.data)
        except AttributeError:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def my_courses_evaluations(self, request):
        """获取当前教师的课程评价"""
        user = request.user
        try:
            teacher = user.teacher_profile
            schedules = teacher.schedules.all()
            evaluations = Evaluation.objects.filter(schedule__in=schedules, status='submitted')
            serializer = self.get_serializer(evaluations, many=True)
            return Response(serializer.data)
        except AttributeError:
            return Response({'error': 'Teacher profile not found'}, status=404)


class FeedbackViewSet(viewsets.ModelViewSet):
    """反馈管理视图集"""
    queryset = Feedback.objects.all()
    serializer_class = FeedbackSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        elif self.action == 'create':
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return FeedbackCreateSerializer
        return FeedbackSerializer

    def perform_create(self, serializer):
        """执行反馈创建"""
        serializer.save(teacher=self.request.user.teacher_profile)


class EvaluationStatisticsViewSet(viewsets.ModelViewSet):
    """评价统计管理视图集"""
    queryset = EvaluationStatistics.objects.all()
    serializer_class = EvaluationStatisticsSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    @action(detail=False, methods=['post'])
    def calculate_statistics(self, request):
        """计算评价统计"""
        schedule_id = request.data.get('schedule_id')

        # 获取该课程的所有已提交评价
        evaluations = Evaluation.objects.filter(schedule_id=schedule_id, status='submitted')

        if not evaluations.exists():
            return Response({'error': 'No evaluations found for this course'}, status=404)

        # 计算总体统计
        total_evaluations = evaluations.count()
        average_score = sum(eval.overall_score for eval in evaluations) / total_evaluations

        # 计算详细统计
        detail_statistics = {}
        indicators = EvaluationIndicator.objects.filter(is_active=True)
        for indicator in indicators:
            scores = []
            for eval in evaluations:
                detail = eval.details.filter(indicator=indicator).first()
                if detail:
                    scores.append(detail.score)
            if scores:
                detail_statistics[indicator.name] = {
                    'average': sum(scores) / len(scores),
                    'count': len(scores)
                }

        # 创建或更新统计记录
        statistics, created = EvaluationStatistics.objects.update_or_create(
            schedule_id=schedule_id,
            defaults={
                'average_score': average_score,
                'total_evaluations': total_evaluations,
                'detail_statistics': detail_statistics
            }
        )

        serializer = self.get_serializer(statistics)
        return Response(serializer.data)
