from django.db import models
from apps.users.models import User


class Teacher(models.Model):
    """教师模型"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    teacher_id = models.CharField('工号', max_length=20, unique=True)
    name = models.CharField('姓名', max_length=50)
    gender = models.CharField('性别', max_length=10, choices=(('male', '男'), ('female', '女')))
    birth_date = models.DateField('出生日期', blank=True, null=True)
    title = models.CharField('职称', max_length=50, choices=(('lecturer', '讲师'), ('associate_professor', '副教授'), ('professor', '教授')))
    department = models.CharField('所属部门', max_length=100)
    speciality = models.CharField('专业方向', max_length=100, blank=True, null=True)
    hire_date = models.DateField('入职日期')
    status = models.CharField('状态', max_length=20, choices=(('active', '在职'), ('on_leave', '休假'), ('retired', '退休')))
    contact_phone = models.CharField('联系电话', max_length=11, blank=True, null=True)
    email = models.EmailField('邮箱', blank=True, null=True)

    class Meta:
        verbose_name = '教师'
        verbose_name_plural = '教师'

    def __str__(self):
        return f'{self.name} ({self.teacher_id})'
