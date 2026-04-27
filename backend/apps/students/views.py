from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Student
from .serializers import StudentSerializer, StudentCreateSerializer, StudentUpdateSerializer


class StudentViewSet(viewsets.ModelViewSet):
    """学生管理视图集"""
    queryset = Student.objects.all()
    serializer_class = StudentSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action == 'retrieve':
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return StudentCreateSerializer
        elif self.action == 'update' or self.action == 'partial_update':
            return StudentUpdateSerializer
        return StudentSerializer

    @action(detail=False, methods=['get'])
    def my_profile(self, request):
        """获取当前学生的个人信息"""
        user = request.user
        try:
            student = user.student_profile
            serializer = self.get_serializer(student)
            return Response(serializer.data)
        except Student.DoesNotExist:
            return Response({'error': 'Student profile not found'}, status=404)
