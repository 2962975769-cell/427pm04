from rest_framework import serializers
from .models import Course, CourseOutline, CourseTeacher
from apps.teachers.serializers import TeacherSerializer


class CourseSerializer(serializers.ModelSerializer):
    """课程序列化器"""
    class Meta:
        model = Course
        fields = ['id', 'course_code', 'course_name', 'credit', 'hours', 'type', 'department', 'description', 'status', 'created_at', 'updated_at']


class CourseOutlineSerializer(serializers.ModelSerializer):
    """课程大纲序列化器"""
    course = CourseSerializer()

    class Meta:
        model = CourseOutline
        fields = ['id', 'course', 'teaching_objectives', 'teaching_content', 'teaching_method', 'assessment_method', 'textbook', 'reference_books', 'created_at', 'updated_at']


class CourseTeacherSerializer(serializers.ModelSerializer):
    """课程教师序列化器"""
    course = CourseSerializer()
    teacher = TeacherSerializer()

    class Meta:
        model = CourseTeacher
        fields = ['id', 'course', 'teacher', 'role', 'semester']


class CourseCreateSerializer(serializers.ModelSerializer):
    """课程创建序列化器"""
    class Meta:
        model = Course
        fields = ['course_code', 'course_name', 'credit', 'hours', 'type', 'department', 'description', 'status']


class CourseOutlineCreateSerializer(serializers.ModelSerializer):
    """课程大纲创建序列化器"""
    class Meta:
        model = CourseOutline
        fields = ['course', 'teaching_objectives', 'teaching_content', 'teaching_method', 'assessment_method', 'textbook', 'reference_books']
