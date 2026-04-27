from rest_framework import serializers
from .models import Classroom, TimeSlot, Schedule
from apps.courses.serializers import CourseSerializer
from apps.teachers.serializers import TeacherSerializer


class ClassroomSerializer(serializers.ModelSerializer):
    """教室序列化器"""
    class Meta:
        model = Classroom
        fields = ['id', 'room_code', 'room_name', 'capacity', 'type', 'location', 'status']


class TimeSlotSerializer(serializers.ModelSerializer):
    """时间段序列化器"""
    class Meta:
        model = TimeSlot
        fields = ['id', 'day_of_week', 'start_time', 'end_time', 'slot_code']


class ScheduleSerializer(serializers.ModelSerializer):
    """排课序列化器"""
    course = CourseSerializer()
    teacher = TeacherSerializer()
    classroom = ClassroomSerializer()
    time_slot = TimeSlotSerializer()

    class Meta:
        model = Schedule
        fields = ['id', 'course', 'teacher', 'classroom', 'time_slot', 'semester', 'class_name', 'student_count', 'status', 'created_at', 'updated_at']


class ScheduleCreateSerializer(serializers.ModelSerializer):
    """排课创建序列化器"""
    class Meta:
        model = Schedule
        fields = ['course', 'teacher', 'classroom', 'time_slot', 'semester', 'class_name', 'student_count', 'status']
