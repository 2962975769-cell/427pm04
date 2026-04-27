from django.db import models
from apps.courses.models import Course
from apps.teachers.models import Teacher


class Classroom(models.Model):
    """教室模型"""
    room_code = models.CharField('教室编号', max_length=20, unique=True)
    room_name = models.CharField('教室名称', max_length=50)
    capacity = models.IntegerField('容量')
    type = models.CharField('类型', max_length=20, choices=(('classroom', '普通教室'), ('lab', '实验室'), ('lecture', '报告厅')))
    location = models.CharField('位置', max_length=100)
    status = models.CharField('状态', max_length=20, choices=(('available', '可用'), ('maintenance', '维护中')))

    class Meta:
        verbose_name = '教室'
        verbose_name_plural = '教室'

    def __str__(self):
        return f'{self.room_name} ({self.room_code})'


class TimeSlot(models.Model):
    """时间段模型"""
    day_of_week = models.IntegerField('星期', choices=((1, '周一'), (2, '周二'), (3, '周三'), (4, '周四'), (5, '周五'), (6, '周六'), (7, '周日')))
    start_time = models.TimeField('开始时间')
    end_time = models.TimeField('结束时间')
    slot_code = models.CharField('时间段编码', max_length=20, unique=True)

    class Meta:
        verbose_name = '时间段'
        verbose_name_plural = '时间段'

    def __str__(self):
        return f'{self.get_day_of_week_display()} {self.start_time}-{self.end_time}'


class Schedule(models.Model):
    """排课模型"""
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='schedules')
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='schedules')
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name='schedules')
    time_slot = models.ForeignKey(TimeSlot, on_delete=models.CASCADE, related_name='schedules')
    semester = models.CharField('学期', max_length=20)
    class_name = models.CharField('教学班', max_length=50, blank=True, null=True)
    student_count = models.IntegerField('学生人数', default=0)
    status = models.CharField('状态', max_length=20, choices=(('scheduled', '已排课'), ('cancelled', '已取消')))
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '排课'
        verbose_name_plural = '排课'
        unique_together = ('classroom', 'time_slot', 'semester')

    def __str__(self):
        return f'{self.course.course_name} - {self.teacher.name} - {self.classroom.room_name} ({self.semester})'
