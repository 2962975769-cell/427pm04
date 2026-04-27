from django.db import models
from django.utils import timezone
import os


class ReportTemplate(models.Model):
    """报表模板模型"""
    name = models.CharField('模板名称', max_length=100)
    type = models.CharField('报表类型', max_length=20, choices=(
        ('grade', '成绩报表'),
        ('attendance', '考勤报表'),
        ('evaluation', '评价报表'),
        ('student', '学生报表'),
        ('teacher', '教师报表'),
        ('course', '课程报表')
    ))
    description = models.TextField('模板描述', blank=True, null=True)
    is_active = models.BooleanField('是否激活', default=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '报表模板'
        verbose_name_plural = '报表模板'

    def __str__(self):
        return self.name


class Report(models.Model):
    """报表模型"""
    template = models.ForeignKey(ReportTemplate, on_delete=models.SET_NULL, related_name='reports', blank=True, null=True)
    name = models.CharField('报表名称', max_length=100)
    type = models.CharField('报表类型', max_length=20, choices=(
        ('grade', '成绩报表'),
        ('attendance', '考勤报表'),
        ('evaluation', '评价报表'),
        ('student', '学生报表'),
        ('teacher', '教师报表'),
        ('course', '课程报表')
    ))
    parameters = models.JSONField('报表参数', blank=True, null=True)
    file_path = models.CharField('文件路径', max_length=255, blank=True, null=True)
    status = models.CharField('状态', max_length=20, choices=(
        ('pending', '生成中'),
        ('completed', '已完成'),
        ('failed', '失败')
    ))
    created_by = models.ForeignKey('users.User', on_delete=models.SET_NULL, related_name='created_reports', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)

    class Meta:
        verbose_name = '报表'
        verbose_name_plural = '报表'

    def __str__(self):
        return self.name


class DashboardWidget(models.Model):
    """仪表盘组件模型"""
    name = models.CharField('组件名称', max_length=100)
    type = models.CharField('组件类型', max_length=20, choices=(
        ('chart', '图表'),
        ('table', '表格'),
        ('metric', '指标')
    ))
    data_source = models.CharField('数据源', max_length=50)
    configuration = models.JSONField('配置', blank=True, null=True)
    is_active = models.BooleanField('是否激活', default=True)

    class Meta:
        verbose_name = '仪表盘组件'
        verbose_name_plural = '仪表盘组件'

    def __str__(self):
        return self.name
