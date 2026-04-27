from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from .models import AttendanceRecord, AttendanceStatistics, AttendanceWarning
from .serializers import AttendanceRecordSerializer, AttendanceRecordCreateSerializer, AttendanceStatisticsSerializer, AttendanceWarningSerializer


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    """考勤记录管理视图集"""
    queryset = AttendanceRecord.objects.all()
    serializer_class = AttendanceRecordSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        elif self.action in ['create', 'update', 'partial_update']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return AttendanceRecordCreateSerializer
        return AttendanceRecordSerializer

    def perform_create(self, serializer):
        """执行考勤记录创建"""
        instance = serializer.save(recorded_by=self.request.user)
        # 自动更新考勤统计
        self.update_attendance_statistics(instance)

    def update_attendance_statistics(self, attendance_record):
        """更新考勤统计"""
        student = attendance_record.student
        schedule = attendance_record.schedule

        # 获取该学生该课程的所有考勤记录
        records = AttendanceRecord.objects.filter(student=student, schedule=schedule)
        total_classes = records.count()
        present_count = records.filter(status='present').count()
        absent_count = records.filter(status='absent').count()
        late_count = records.filter(status='late').count()
        leave_count = records.filter(status='leave').count()

        attendance_rate = present_count / total_classes if total_classes > 0 else 0

        # 创建或更新考勤统计
        statistics, created = AttendanceStatistics.objects.update_or_create(
            student=student,
            schedule=schedule,
            defaults={
                'total_classes': total_classes,
                'present_count': present_count,
                'absent_count': absent_count,
                'late_count': late_count,
                'leave_count': leave_count,
                'attendance_rate': attendance_rate
            }
        )

        # 检查是否需要生成预警
        self.check_attendance_warning(student, schedule, statistics)

    def check_attendance_warning(self, student, schedule, statistics):
        """检查是否需要生成考勤预警"""
        # 缺勤次数超过3次
        if statistics.absent_count >= 3:
            AttendanceWarning.objects.get_or_create(
                student=student,
                schedule=schedule,
                warning_type='absent',
                defaults={
                    'message': f'学生 {student.name} 在 {schedule.course.course_name} 课程中已缺勤 {statistics.absent_count} 次，请注意！',
                    'status': 'active'
                }
            )

        # 迟到次数超过5次
        if statistics.late_count >= 5:
            AttendanceWarning.objects.get_or_create(
                student=student,
                schedule=schedule,
                warning_type='late',
                defaults={
                    'message': f'学生 {student.name} 在 {schedule.course.course_name} 课程中已迟到 {statistics.late_count} 次，请注意！',
                    'status': 'active'
                }
            )

        # 出勤率低于60%
        if statistics.attendance_rate < 0.6:
            AttendanceWarning.objects.get_or_create(
                student=student,
                schedule=schedule,
                warning_type='low_rate',
                defaults={
                    'message': f'学生 {student.name} 在 {schedule.course.course_name} 课程中的出勤率仅为 {statistics.attendance_rate:.2%}，请注意！',
                    'status': 'active'
                }
            )

    @action(detail=False, methods=['get'])
    def my_attendances(self, request):
        """获取当前学生的考勤记录"""
        user = request.user
        try:
            student = user.student_profile
            attendances = AttendanceRecord.objects.filter(student=student)
            serializer = self.get_serializer(attendances, many=True)
            return Response(serializer.data)
        except AttributeError:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def my_courses_attendances(self, request):
        """获取当前教师的课程考勤记录"""
        user = request.user
        try:
            teacher = user.teacher_profile
            schedules = teacher.schedules.all()
            attendances = AttendanceRecord.objects.filter(schedule__in=schedules)
            serializer = self.get_serializer(attendances, many=True)
            return Response(serializer.data)
        except AttributeError:
            return Response({'error': 'Teacher profile not found'}, status=404)


class AttendanceStatisticsViewSet(viewsets.ModelViewSet):
    """考勤统计管理视图集"""
    queryset = AttendanceStatistics.objects.all()
    serializer_class = AttendanceStatisticsSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class AttendanceWarningViewSet(viewsets.ModelViewSet):
    """考勤预警管理视图集"""
    queryset = AttendanceWarning.objects.all()
    serializer_class = AttendanceWarningSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    @action(detail=True, methods=['post'])
    def handle(self, request, pk=None):
        """处理考勤预警"""
        warning = self.get_object()
        warning.status = 'handled'
        warning.handled_at = timezone.now()
        warning.handled_by = request.user
        warning.save()
        serializer = self.get_serializer(warning)
        return Response(serializer.data)
