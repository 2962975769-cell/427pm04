from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Teacher
from .serializers import TeacherSerializer, TeacherCreateSerializer, TeacherUpdateSerializer


class TeacherViewSet(viewsets.ModelViewSet):
    """教师管理视图集"""
    queryset = Teacher.objects.all()
    serializer_class = TeacherSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action == 'retrieve':
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return TeacherCreateSerializer
        elif self.action == 'update' or self.action == 'partial_update':
            return TeacherUpdateSerializer
        return TeacherSerializer

    @action(detail=False, methods=['get'])
    def my_profile(self, request):
        """获取当前教师的个人信息"""
        user = request.user
        try:
            teacher = user.teacher_profile
            serializer = self.get_serializer(teacher)
            return Response(serializer.data)
        except Teacher.DoesNotExist:
            return Response({'error': 'Teacher profile not found'}, status=404)
