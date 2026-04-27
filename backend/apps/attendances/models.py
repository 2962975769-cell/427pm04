from django.db import models
from apps.schedules.models import Schedule
from apps.students.models import Student


class AttendanceRecord(models.Model):
    """考勤记录模型"""
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='attendances')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendances')
    date = models.DateField('考勤日期')
    status = models.CharField('状态', max_length=20, choices=(('present', '出勤'), ('absent', '缺勤'), ('late', '迟到'), ('leave', '请假')))
    reason = models.TextField('原因', blank=True, null=True)
    recorded_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='recorded_attendances', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '考勤记录'
        verbose_name_plural = '考勤记录'
        unique_together = ('schedule', 'student', 'date')

    def __str__(self):
        return f'{self.student.name} - {self.schedule.course.course_name} - {self.date} ({self.get_status_display()})'


class AttendanceStatistics(models.Model):
    """考勤统计模型"""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_statistics')
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='attendance_statistics')
    total_classes = models.IntegerField('总课时')
    present_count = models.IntegerField('出勤次数')
    absent_count = models.IntegerField('缺勤次数')
    late_count = models.IntegerField('迟到次数')
    leave_count = models.IntegerField('请假次数')
    attendance_rate = models.FloatField('出勤率')
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '考勤统计'
        verbose_name_plural = '考勤统计'
        unique_together = ('student', 'schedule')

    def __str__(self):
        return f'{self.student.name} - {self.schedule.course.course_name} 考勤统计'


class AttendanceWarning(models.Model):
    """考勤预警模型"""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='warnings')
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='warnings')
    warning_type = models.CharField('预警类型', max_length=20, choices=(('absent', '缺勤预警'), ('late', '迟到预警'), ('low_rate', '出勤率低预警')))
    message = models.TextField('预警信息')
    status = models.CharField('状态', max_length=20, choices=(('active', '未处理'), ('handled', '已处理')))
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    handled_at = models.DateTimeField('处理时间', blank=True, null=True)
    handled_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='handled_warnings', blank=True, null=True)

    class Meta:
        verbose_name = '考勤预警'
        verbose_name_plural = '考勤预警'

    def __str__(self):
        return f'{self.student.name} - {self.get_warning_type_display()}'
