from django.db import models
from apps.schedules.models import Schedule
from apps.students.models import Student
from apps.teachers.models import Teacher


class EvaluationIndicator(models.Model):
    """评价指标模型"""
    name = models.CharField('指标名称', max_length=100)
    description = models.TextField('指标描述', blank=True, null=True)
    weight = models.FloatField('权重', default=1.0)
    is_active = models.BooleanField('是否激活', default=True)

    class Meta:
        verbose_name = '评价指标'
        verbose_name_plural = '评价指标'

    def __str__(self):
        return self.name


class Evaluation(models.Model):
    """评价模型"""
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='evaluations')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='evaluations')
    overall_score = models.FloatField('总体评分')
    comment = models.TextField('评价内容', blank=True, null=True)
    anonymous = models.BooleanField('是否匿名', default=True)
    status = models.CharField('状态', max_length=20, choices=(('draft', '草稿'), ('submitted', '已提交')))
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    submitted_at = models.DateTimeField('提交时间', blank=True, null=True)

    class Meta:
        verbose_name = '评价'
        verbose_name_plural = '评价'
        unique_together = ('schedule', 'student')

    def __str__(self):
        return f'{self.student.name} 对 {self.schedule.course.course_name} 的评价'


class EvaluationDetail(models.Model):
    """评价详情模型"""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name='details')
    indicator = models.ForeignKey(EvaluationIndicator, on_delete=models.CASCADE, related_name='evaluation_details')
    score = models.FloatField('评分')

    class Meta:
        verbose_name = '评价详情'
        verbose_name_plural = '评价详情'

    def __str__(self):
        return f'{self.evaluation} - {self.indicator.name}: {self.score}'


class Feedback(models.Model):
    """反馈模型"""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name='feedbacks')
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='feedbacks')
    content = models.TextField('反馈内容')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '反馈'
        verbose_name_plural = '反馈'

    def __str__(self):
        return f'{self.teacher.name} 对 {self.evaluation} 的反馈'


class EvaluationStatistics(models.Model):
    """评价统计模型"""
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='evaluation_statistics')
    average_score = models.FloatField('平均评分')
    total_evaluations = models.IntegerField('评价数量')
    detail_statistics = models.JSONField('详细统计', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '评价统计'
        verbose_name_plural = '评价统计'

    def __str__(self):
        return f'{self.schedule.course.course_name} 评价统计'
