from rest_framework import viewsets, permissions
from .models import Course, CourseOutline, CourseTeacher
from .serializers import CourseSerializer, CourseCreateSerializer, CourseOutlineSerializer, CourseOutlineCreateSerializer, CourseTeacherSerializer


class CourseViewSet(viewsets.ModelViewSet):
    """课程管理视图集"""
    queryset = Course.objects.all()
    serializer_class = CourseSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return CourseCreateSerializer
        return CourseSerializer


class CourseOutlineViewSet(viewsets.ModelViewSet):
    """课程大纲管理视图集"""
    queryset = CourseOutline.objects.all()
    serializer_class = CourseOutlineSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return CourseOutlineCreateSerializer
        return CourseOutlineSerializer


class CourseTeacherViewSet(viewsets.ModelViewSet):
    """课程教师关联管理视图集"""
    queryset = CourseTeacher.objects.all()
    serializer_class = CourseTeacherSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]
