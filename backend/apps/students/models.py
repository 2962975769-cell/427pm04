from django.db import models
from apps.users.models import User


class Student(models.Model):
    """学生模型"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    student_id = models.CharField('学号', max_length=20, unique=True)
    name = models.CharField('姓名', max_length=50)
    gender = models.CharField('性别', max_length=10, choices=(('male', '男'), ('female', '女')))
    birth_date = models.DateField('出生日期', blank=True, null=True)
    major = models.CharField('专业', max_length=100)
    grade = models.CharField('年级', max_length=20)
    class_name = models.CharField('班级', max_length=50)
    admission_date = models.DateField('入学日期')
    status = models.CharField('状态', max_length=20, choices=(('enrolled', '在读'), ('suspended', '休学'), ('graduated', '毕业'), ('dropped', '退学')))
    contact_address = models.CharField('联系地址', max_length=200, blank=True, null=True)
    emergency_contact = models.CharField('紧急联系人', max_length=50, blank=True, null=True)
    emergency_phone = models.CharField('紧急联系电话', max_length=11, blank=True, null=True)

    class Meta:
        verbose_name = '学生'
        verbose_name_plural = '学生'

    def __str__(self):
        return f'{self.name} ({self.student_id})'
