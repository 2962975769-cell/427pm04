from rest_framework import serializers
from .models import ReportTemplate, Report, DashboardWidget
from apps.users.serializers import UserSerializer


class ReportTemplateSerializer(serializers.ModelSerializer):
    """报表模板序列化器"""
    class Meta:
        model = ReportTemplate
        fields = ['id', 'name', 'type', 'description', 'is_active', 'created_at']


class ReportSerializer(serializers.ModelSerializer):
    """报表序列化器"""
    template = ReportTemplateSerializer()
    created_by = UserSerializer()

    class Meta:
        model = Report
        fields = ['id', 'template', 'name', 'type', 'parameters', 'file_path', 'status', 'created_by', 'created_at', 'completed_at']


class ReportCreateSerializer(serializers.ModelSerializer):
    """报表创建序列化器"""
    class Meta:
        model = Report
        fields = ['template', 'name', 'type', 'parameters']


class DashboardWidgetSerializer(serializers.ModelSerializer):
    """仪表盘组件序列化器"""
    class Meta:
        model = DashboardWidget
        fields = ['id', 'name', 'type', 'data_source', 'configuration', 'is_active']
