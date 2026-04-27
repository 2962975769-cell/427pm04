from django.db import models
from apps.students.models import Student
from apps.schedules.models import Schedule


class CourseSelection(models.Model):
    """选课记录模型"""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='selections')
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='selections')
    selection_time = models.DateTimeField('选课时间', auto_now_add=True)
    status = models.CharField('状态', max_length=20, choices=(('selected', '已选'), ('dropped', '已退'), ('completed', '已完成')))
    grade = models.FloatField('成绩', blank=True, null=True)

    class Meta:
        verbose_name = '选课记录'
        verbose_name_plural = '选课记录'
        unique_together = ('student', 'schedule')

    def __str__(self):
        return f'{self.student.name} - {self.schedule.course.course_name} ({self.schedule.semester})'


class SelectionPeriod(models.Model):
    """选课周期模型"""
    name = models.CharField('名称', max_length=100)
    semester = models.CharField('学期', max_length=20)
    start_time = models.DateTimeField('开始时间')
    end_time = models.DateTimeField('结束时间')
    status = models.CharField('状态', max_length=20, choices=(('upcoming', '即将开始'), ('active', '进行中'), ('ended', '已结束')))

    class Meta:
        verbose_name = '选课周期'
        verbose_name_plural = '选课周期'

    def __str__(self):
        return f'{self.name} ({self.semester})'


class SelectionRule(models.Model):
    """选课规则模型"""
    name = models.CharField('规则名称', max_length=100)
    semester = models.CharField('学期', max_length=20)
    max_credit = models.FloatField('最大学分')
    min_credit = models.FloatField('最小学分')
    max_courses = models.IntegerField('最多课程数')
    is_active = models.BooleanField('是否激活', default=True)

    class Meta:
        verbose_name = '选课规则'
        verbose_name_plural = '选课规则'

    def __str__(self):
        return f'{self.name} ({self.semester})'
