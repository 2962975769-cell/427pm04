from rest_framework import serializers
from .models import Student
from apps.users.serializers import UserSerializer


class StudentSerializer(serializers.ModelSerializer):
    """学生序列化器"""
    user = UserSerializer()

    class Meta:
        model = Student
        fields = ['id', 'user', 'student_id', 'name', 'gender', 'birth_date', 'major', 'grade', 'class_name', 'admission_date', 'status', 'contact_address', 'emergency_contact', 'emergency_phone']


class StudentCreateSerializer(serializers.ModelSerializer):
    """学生创建序列化器"""
    class Meta:
        model = Student
        fields = ['user', 'student_id', 'name', 'gender', 'birth_date', 'major', 'grade', 'class_name', 'admission_date', 'status', 'contact_address', 'emergency_contact', 'emergency_phone']


class StudentUpdateSerializer(serializers.ModelSerializer):
    """学生更新序列化器"""
    class Meta:
        model = Student
        fields = ['name', 'gender', 'birth_date', 'major', 'grade', 'class_name', 'status', 'contact_address', 'emergency_contact', 'emergency_phone']
