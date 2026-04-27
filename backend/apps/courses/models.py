from django.db import models
from apps.teachers.models import Teacher


class Course(models.Model):
    """课程模型"""
    course_code = models.CharField('课程代码', max_length=20, unique=True)
    course_name = models.CharField('课程名称', max_length=100)
    credit = models.FloatField('学分')
    hours = models.IntegerField('学时')
    type = models.CharField('课程类型', max_length=20, choices=(('compulsory', '必修'), ('elective', '选修')))
    department = models.CharField('开课部门', max_length=100)
    description = models.TextField('课程描述', blank=True, null=True)
    status = models.CharField('状态', max_length=20, choices=(('active', '活跃'), ('inactive', '不活跃')))
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '课程'
        verbose_name_plural = '课程'

    def __str__(self):
        return f'{self.course_name} ({self.course_code})'


class CourseOutline(models.Model):
    """课程大纲模型"""
    course = models.OneToOneField(Course, on_delete=models.CASCADE, related_name='outline')
    teaching_objectives = models.TextField('教学目标')
    teaching_content = models.TextField('教学内容')
    teaching_method = models.TextField('教学方法')
    assessment_method = models.TextField('考核方式')
    textbook = models.CharField('教材', max_length=200, blank=True, null=True)
    reference_books = models.TextField('参考书目', blank=True, null=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '课程大纲'
        verbose_name_plural = '课程大纲'

    def __str__(self):
        return f'{self.course.course_name} 大纲'


class CourseTeacher(models.Model):
    """课程教师关联模型"""
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='teachers')
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='courses')
    role = models.CharField('角色', max_length=20, choices=(('main', '主讲'), ('assistant', '助教')))
    semester = models.CharField('学期', max_length=20)

    class Meta:
        verbose_name = '课程教师'
        verbose_name_plural = '课程教师'
        unique_together = ('course', 'teacher', 'semester')

    def __str__(self):
        return f'{self.teacher.name} - {self.course.course_name} ({self.semester})'
