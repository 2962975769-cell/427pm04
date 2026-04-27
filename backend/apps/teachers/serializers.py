from rest_framework import serializers
from .models import Teacher
from apps.users.serializers import UserSerializer


class TeacherSerializer(serializers.ModelSerializer):
    """教师序列化器"""
    user = UserSerializer()

    class Meta:
        model = Teacher
        fields = ['id', 'user', 'teacher_id', 'name', 'gender', 'birth_date', 'title', 'department', 'speciality', 'hire_date', 'status', 'contact_phone', 'email']


class TeacherCreateSerializer(serializers.ModelSerializer):
    """教师创建序列化器"""
    class Meta:
        model = Teacher
        fields = ['user', 'teacher_id', 'name', 'gender', 'birth_date', 'title', 'department', 'speciality', 'hire_date', 'status', 'contact_phone', 'email']


class TeacherUpdateSerializer(serializers.ModelSerializer):
    """教师更新序列化器"""
    class Meta:
        model = Teacher
        fields = ['name', 'gender', 'birth_date', 'title', 'department', 'speciality', 'status', 'contact_phone', 'email']
