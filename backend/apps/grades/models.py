from django.db import models
from apps.selections.models import CourseSelection


class GradeRecord(models.Model):
    """成绩记录模型"""
    selection = models.OneToOneField(CourseSelection, on_delete=models.CASCADE, related_name='grade_record')
    regular_score = models.FloatField('平时成绩', blank=True, null=True)
    midterm_score = models.FloatField('期中成绩', blank=True, null=True)
    final_score = models.FloatField('期末成绩', blank=True, null=True)
    total_score = models.FloatField('总评成绩', blank=True, null=True)
    grade = models.CharField('等级', max_length=10, choices=(('A', '优秀'), ('B', '良好'), ('C', '中等'), ('D', '及格'), ('F', '不及格')), blank=True, null=True)
    status = models.CharField('状态', max_length=20, choices=(('draft', '草稿'), ('submitted', '已提交'), ('approved', '已审核')))
    submitted_at = models.DateTimeField('提交时间', blank=True, null=True)
    approved_at = models.DateTimeField('审核时间', blank=True, null=True)
    approved_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='approved_grades', blank=True, null=True)

    class Meta:
        verbose_name = '成绩记录'
        verbose_name_plural = '成绩记录'

    def __str__(self):
        return f'{self.selection.student.name} - {self.selection.schedule.course.course_name} ({self.total_score})'


class GradeStatistics(models.Model):
    """成绩统计模型"""
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='grade_statistics')
    semester = models.CharField('学期', max_length=20)
    average_score = models.FloatField('平均分')
    highest_score = models.FloatField('最高分')
    lowest_score = models.FloatField('最低分')
    pass_rate = models.FloatField('及格率')
    excellent_rate = models.FloatField('优秀率')
    data_count = models.IntegerField('数据条数')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '成绩统计'
        verbose_name_plural = '成绩统计'

    def __str__(self):
        return f'{self.course.course_name} ({self.semester}) 统计'
