from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
import os
import pandas as pd
from .models import ReportTemplate, Report, DashboardWidget
from .serializers import ReportTemplateSerializer, ReportSerializer, ReportCreateSerializer, DashboardWidgetSerializer


class ReportTemplateViewSet(viewsets.ModelViewSet):
    """报表模板管理视图集"""
    queryset = ReportTemplate.objects.all()
    serializer_class = ReportTemplateSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class ReportViewSet(viewsets.ModelViewSet):
    """报表管理视图集"""
    queryset = Report.objects.all()
    serializer_class = ReportSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        elif self.action == 'create':
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return ReportCreateSerializer
        return ReportSerializer

    def perform_create(self, serializer):
        """执行报表创建"""
        report = serializer.save(created_by=self.request.user, status='pending')
        # 异步生成报表（这里简化处理，实际项目中应该使用Celery等异步任务队列）
        self.generate_report(report)

    def generate_report(self, report):
        """生成报表"""
        try:
            # 根据报表类型生成不同的报表
            if report.type == 'grade':
                self.generate_grade_report(report)
            elif report.type == 'attendance':
                self.generate_attendance_report(report)
            elif report.type == 'evaluation':
                self.generate_evaluation_report(report)
            elif report.type == 'student':
                self.generate_student_report(report)
            elif report.type == 'teacher':
                self.generate_teacher_report(report)
            elif report.type == 'course':
                self.generate_course_report(report)

            report.status = 'completed'
            report.completed_at = timezone.now()
        except Exception as e:
            report.status = 'failed'
            print(f"Report generation failed: {e}")
        finally:
            report.save()

    def generate_grade_report(self, report):
        """生成成绩报表"""
        # 简化实现，实际项目中应该从数据库获取数据
        data = {
            '学生姓名': ['张三', '李四', '王五'],
            '课程名称': ['高等数学', '大学物理', '计算机基础'],
            '平时成绩': [85, 90, 75],
            '期中成绩': [80, 85, 70],
            '期末成绩': [90, 88, 80],
            '总评成绩': [87, 88, 78],
            '等级': ['B', 'B', 'C']
        }
        df = pd.DataFrame(data)
        # 保存为Excel文件
        file_path = f'reports/grade_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path

    def generate_attendance_report(self, report):
        """生成考勤报表"""
        # 简化实现
        data = {
            '学生姓名': ['张三', '李四', '王五'],
            '课程名称': ['高等数学', '大学物理', '计算机基础'],
            '总课时': [40, 36, 48],
            '出勤次数': [38, 34, 40],
            '缺勤次数': [2, 2, 8],
            '迟到次数': [1, 3, 2],
            '出勤率': [0.95, 0.94, 0.83]
        }
        df = pd.DataFrame(data)
        file_path = f'reports/attendance_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path

    def generate_evaluation_report(self, report):
        """生成评价报表"""
        # 简化实现
        data = {
            '课程名称': ['高等数学', '大学物理', '计算机基础'],
            '教师姓名': ['王老师', '李老师', '张老师'],
            '评价数量': [45, 38, 52],
            '平均评分': [4.2, 4.5, 4.8],
            '优秀率': [0.6, 0.7, 0.8]
        }
        df = pd.DataFrame(data)
        file_path = f'reports/evaluation_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path

    def generate_student_report(self, report):
        """生成学生报表"""
        # 简化实现
        data = {
            '学号': ['20210001', '20210002', '20210003'],
            '姓名': ['张三', '李四', '王五'],
            '专业': ['计算机科学与技术', '电子信息工程', '软件工程'],
            '年级': ['2021', '2021', '2021'],
            '班级': ['计科1班', '电子1班', '软件1班'],
            '状态': ['在读', '在读', '在读']
        }
        df = pd.DataFrame(data)
        file_path = f'reports/student_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path

    def generate_teacher_report(self, report):
        """生成教师报表"""
        # 简化实现
        data = {
            '工号': ['T2021001', 'T2021002', 'T2021003'],
            '姓名': ['王老师', '李老师', '张老师'],
            '职称': ['教授', '副教授', '讲师'],
            '所属部门': ['计算机学院', '物理学院', '计算机学院'],
            '入职日期': ['2010-09-01', '2015-09-01', '2020-09-01'],
            '状态': ['在职', '在职', '在职']
        }
        df = pd.DataFrame(data)
        file_path = f'reports/teacher_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path

    def generate_course_report(self, report):
        """生成课程报表"""
        # 简化实现
        data = {
            '课程代码': ['MATH101', 'PHYS101', 'CS101'],
            '课程名称': ['高等数学', '大学物理', '计算机基础'],
            '学分': [4.0, 3.0, 3.0],
            '学时': [64, 48, 48],
            '课程类型': ['必修', '必修', '必修'],
            '开课部门': ['数学学院', '物理学院', '计算机学院']
        }
        df = pd.DataFrame(data)
        file_path = f'reports/course_report_{report.id}.xlsx'
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False)
        report.file_path = file_path


class DashboardWidgetViewSet(viewsets.ModelViewSet):
    """仪表盘组件管理视图集"""
    queryset = DashboardWidget.objects.all()
    serializer_class = DashboardWidgetSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve', 'get_data']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    @action(detail=True, methods=['get'])
    def get_data(self, request, pk=None):
        """获取仪表盘组件数据"""
        widget = self.get_object()
        # 根据组件类型和数据源获取数据
        if widget.type == 'chart':
            data = self.get_chart_data(widget)
        elif widget.type == 'table':
            data = self.get_table_data(widget)
        elif widget.type == 'metric':
            data = self.get_metric_data(widget)
        else:
            data = {}
        return Response(data)

    def get_chart_data(self, widget):
        """获取图表数据"""
        # 简化实现
        if widget.data_source == 'grade':
            return {
                'labels': ['优秀', '良好', '中等', '及格', '不及格'],
                'datasets': [{
                    'label': '学生人数',
                    'data': [20, 30, 25, 15, 10]
                }]
            }
        elif widget.data_source == 'attendance':
            return {
                'labels': ['周一', '周二', '周三', '周四', '周五'],
                'datasets': [{
                    'label': '出勤率',
                    'data': [0.95, 0.92, 0.98, 0.94, 0.90]
                }]
            }
        return {}

    def get_table_data(self, widget):
        """获取表格数据"""
        # 简化实现
        if widget.data_source == 'course':
            return {
                'columns': ['课程名称', '教师', '学生人数', '平均成绩'],
                'data': [
                    ['高等数学', '王老师', 50, 85],
                    ['大学物理', '李老师', 45, 82],
                    ['计算机基础', '张老师', 55, 88]
                ]
            }
        return {}

    def get_metric_data(self, widget):
        """获取指标数据"""
        # 简化实现
        if widget.data_source == 'student':
            return {
                'value': 1200,
                'label': '总学生数',
                'change': 5.2
            }
        elif widget.data_source == 'teacher':
            return {
                'value': 85,
                'label': '总教师数',
                'change': 2.4
            }
        return {}
