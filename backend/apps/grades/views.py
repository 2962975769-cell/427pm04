from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Q, Count, Avg, Max, Min, F, StdDev
from django.db import transaction
from collections import defaultdict
from decimal import Decimal
import statistics
from .models import GradeRecord, GradeStatistics
from .serializers import GradeRecordSerializer, GradeRecordCreateSerializer, GradeRecordUpdateSerializer, GradeStatisticsSerializer
from apps.students.models import Student
from apps.courses.models import Course
from apps.schedules.models import Schedule
from apps.selections.models import CourseSelection


class GradeRecordViewSet(viewsets.ModelViewSet):
    """成绩记录管理视图集"""
    queryset = GradeRecord.objects.all()
    serializer_class = GradeRecordSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve', 'my_grades', 'my_courses', 'grade_analysis', 
                          'student_transcript', 'grade_distribution', 'grade_warnings',
                          'compare_grades', 'trend_analysis']:
            return [permissions.IsAuthenticated()]
        elif self.action in ['create', 'update', 'partial_update', 'submit', 'approve',
                            'batch_submit', 'batch_approve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return GradeRecordCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return GradeRecordUpdateSerializer
        return GradeRecordSerializer

    def _calculate_total_score(self, regular_score, midterm_score, final_score, weights=None):
        """计算总评成绩"""
        if weights is None:
            weights = {'regular': 0.3, 'midterm': 0.3, 'final': 0.4}
        
        total = 0
        total_weight = 0
        
        if regular_score is not None:
            total += regular_score * weights['regular']
            total_weight += weights['regular']
        if midterm_score is not None:
            total += midterm_score * weights['midterm']
            total_weight += weights['midterm']
        if final_score is not None:
            total += final_score * weights['final']
            total_weight += weights['final']
        
        if total_weight > 0:
            total = total / total_weight
        
        return round(total, 2) if total else None

    def _get_grade(self, score):
        """根据分数获取等级"""
        if score is None:
            return None
        if score >= 90:
            return 'A'
        elif score >= 80:
            return 'B'
        elif score >= 70:
            return 'C'
        elif score >= 60:
            return 'D'
        else:
            return 'F'

    def perform_create(self, serializer):
        """创建成绩记录时自动计算总评和等级"""
        validated_data = serializer.validated_data
        
        # 计算总评成绩
        regular_score = validated_data.get('regular_score')
        midterm_score = validated_data.get('midterm_score')
        final_score = validated_data.get('final_score')
        
        if validated_data.get('total_score') is None:
            total_score = self._calculate_total_score(regular_score, midterm_score, final_score)
            validated_data['total_score'] = total_score
        
        # 计算等级
        if validated_data.get('grade') is None and validated_data.get('total_score') is not None:
            validated_data['grade'] = self._get_grade(validated_data['total_score'])
        
        serializer.save(**validated_data)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        """提交成绩"""
        grade_record = self.get_object()
        
        if grade_record.status != 'draft':
            raise ValidationError('只能提交草稿状态的成绩')
        
        # 确保成绩完整
        if grade_record.total_score is None:
            # 尝试自动计算
            grade_record.total_score = self._calculate_total_score(
                grade_record.regular_score,
                grade_record.midterm_score,
                grade_record.final_score
            )
            if grade_record.total_score is None:
                raise ValidationError('成绩不完整，无法提交')
        
        if grade_record.grade is None:
            grade_record.grade = self._get_grade(grade_record.total_score)
        
        grade_record.status = 'submitted'
        grade_record.submitted_at = timezone.now()
        grade_record.save()
        
        serializer = self.get_serializer(grade_record)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        """审核成绩"""
        grade_record = self.get_object()
        
        if grade_record.status != 'submitted':
            raise ValidationError('只能审核已提交的成绩')
        
        grade_record.status = 'approved'
        grade_record.approved_at = timezone.now()
        grade_record.approved_by = request.user
        grade_record.save()
        
        serializer = self.get_serializer(grade_record)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def batch_submit(self, request):
        """批量提交成绩"""
        record_ids = request.data.get('record_ids', [])
        
        if not record_ids:
            return Response({'error': '请选择要提交的成绩记录'}, status=400)
        
        submitted = []
        failed = []
        
        for record_id in record_ids:
            try:
                grade_record = GradeRecord.objects.get(id=record_id)
                if grade_record.status == 'draft':
                    # 自动计算总评成绩
                    if grade_record.total_score is None:
                        grade_record.total_score = self._calculate_total_score(
                            grade_record.regular_score,
                            grade_record.midterm_score,
                            grade_record.final_score
                        )
                    if grade_record.grade is None and grade_record.total_score:
                        grade_record.grade = self._get_grade(grade_record.total_score)
                    
                    grade_record.status = 'submitted'
                    grade_record.submitted_at = timezone.now()
                    grade_record.save()
                    submitted.append(record_id)
                else:
                    failed.append({'id': record_id, 'reason': '状态不是草稿'})
            except GradeRecord.DoesNotExist:
                failed.append({'id': record_id, 'reason': '记录不存在'})
            except Exception as e:
                failed.append({'id': record_id, 'reason': str(e)})
        
        return Response({
            'submitted_count': len(submitted),
            'failed_count': len(failed),
            'submitted_ids': submitted,
            'failed': failed
        })

    @action(detail=False, methods=['post'])
    def batch_approve(self, request):
        """批量审核成绩"""
        record_ids = request.data.get('record_ids', [])
        
        if not record_ids:
            return Response({'error': '请选择要审核的成绩记录'}, status=400)
        
        approved = []
        failed = []
        
        for record_id in record_ids:
            try:
                grade_record = GradeRecord.objects.get(id=record_id)
                if grade_record.status == 'submitted':
                    grade_record.status = 'approved'
                    grade_record.approved_at = timezone.now()
                    grade_record.approved_by = request.user
                    grade_record.save()
                    approved.append(record_id)
                else:
                    failed.append({'id': record_id, 'reason': '状态不是已提交'})
            except GradeRecord.DoesNotExist:
                failed.append({'id': record_id, 'reason': '记录不存在'})
            except Exception as e:
                failed.append({'id': record_id, 'reason': str(e)})
        
        return Response({
            'approved_count': len(approved),
            'failed_count': len(failed),
            'approved_ids': approved,
            'failed': failed
        })

    @action(detail=False, methods=['get'])
    def my_grades(self, request):
        """获取当前学生的成绩"""
        user = request.user
        try:
            student = user.student_profile
            
            # 获取已完成的课程和成绩
            selections = CourseSelection.objects.filter(
                student=student,
                status='completed'
            ).select_related('schedule__course', 'schedule__teacher')
            
            grade_records = GradeRecord.objects.filter(
                selection__in=selections
            ).select_related('selection', 'approved_by')
            
            # 计算统计数据
            scores = [g.total_score for g in grade_records if g.total_score is not None]
            gpa = self._calculate_gpa(grade_records)
            
            return Response({
                'grades': self.get_serializer(grade_records, many=True).data,
                'statistics': {
                    'total_courses': len(grade_records),
                    'average_score': round(sum(scores) / len(scores), 2) if scores else None,
                    'highest_score': max(scores) if scores else None,
                    'lowest_score': min(scores) if scores else None,
                    'gpa': gpa,
                    'grade_distribution': self._get_grade_distribution(grade_records)
                }
            })
        except AttributeError:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def my_courses(self, request):
        """获取当前教师的课程成绩"""
        user = request.user
        try:
            teacher = user.teacher_profile
            
            # 获取教师的所有课程
            schedules = Schedule.objects.filter(
                teacher=teacher,
                status='scheduled'
            ).select_related('course')
            
            # 获取所有选课记录
            selections = CourseSelection.objects.filter(
                schedule__in=schedules,
                status='completed'
            )
            
            grade_records = GradeRecord.objects.filter(
                selection__in=selections
            ).select_related('selection__student', 'selection__schedule__course')
            
            # 按课程分组
            courses_data = []
            for schedule in schedules:
                course_grades = grade_records.filter(
                    selection__schedule=schedule
                )
                
                if course_grades.exists():
                    scores = [g.total_score for g in course_grades if g.total_score is not None]
                    
                    courses_data.append({
                        'course_id': schedule.course.id,
                        'course_name': schedule.course.course_name,
                        'course_code': schedule.course.course_code,
                        'semester': schedule.semester,
                        'total_students': course_grades.count(),
                        'statistics': {
                            'average_score': round(sum(scores) / len(scores), 2) if scores else None,
                            'highest_score': max(scores) if scores else None,
                            'lowest_score': min(scores) if scores else None,
                            'pass_rate': self._calculate_pass_rate(scores),
                            'excellent_rate': self._calculate_excellent_rate(scores),
                            'grade_distribution': self._get_grade_distribution(course_grades)
                        }
                    })
            
            return Response({
                'courses': courses_data,
                'total_courses': len(courses_data)
            })
        except AttributeError:
            return Response({'error': 'Teacher profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def grade_analysis(self, request):
        """成绩分析"""
        semester = request.query_params.get('semester')
        course_id = request.query_params.get('course_id')
        department = request.query_params.get('department')
        
        # 基础查询
        grade_records = GradeRecord.objects.filter(status='approved')
        
        if semester:
            grade_records = grade_records.filter(selection__schedule__semester=semester)
        if course_id:
            grade_records = grade_records.filter(selection__schedule__course_id=course_id)
        if department:
            grade_records = grade_records.filter(selection__schedule__course__department=department)
        
        if not grade_records.exists():
            return Response({'message': '没有找到成绩数据', 'analysis': None})
        
        # 提取有效分数
        scores = [g.total_score for g in grade_records if g.total_score is not None]
        
        if not scores:
            return Response({'message': '没有有效成绩数据', 'analysis': None})
        
        # 计算统计数据
        analysis = {
            'basic_statistics': {
                'total_records': len(scores),
                'average_score': round(sum(scores) / len(scores), 2),
                'median': statistics.median(scores),
                'mode': statistics.mode(scores) if len(set(scores)) < len(scores) else None,
                'highest_score': max(scores),
                'lowest_score': min(scores),
                'std_deviation': round(statistics.stdev(scores), 2) if len(scores) > 1 else None,
                'variance': round(statistics.variance(scores), 2) if len(scores) > 1 else None,
            },
            'grade_distribution': self._get_grade_distribution(grade_records),
            'score_distribution': self._get_score_distribution(scores),
            'pass_analysis': {
                'pass_count': sum(1 for s in scores if s >= 60),
                'fail_count': sum(1 for s in scores if s < 60),
                'pass_rate': self._calculate_pass_rate(scores),
                'excellent_count': sum(1 for s in scores if s >= 90),
                'excellent_rate': self._calculate_excellent_rate(scores)
            },
            'quartiles': {
                'q1': self._calculate_quartile(scores, 0.25),
                'q2': self._calculate_quartile(scores, 0.5),
                'q3': self._calculate_quartile(scores, 0.75)
            }
        }
        
        return Response({
            'semester': semester,
            'course_id': course_id,
            'department': department,
            'analysis': analysis
        })

    @action(detail=False, methods=['get'])
    def student_transcript(self, request):
        """学生成绩单"""
        student_id = request.query_params.get('student_id')
        semester = request.query_params.get('semester')
        
        if not student_id:
            # 如果没有指定学生ID，获取当前登录学生
            user = request.user
            try:
                student = user.student_profile
            except AttributeError:
                return Response({'error': '请指定学生ID或登录学生账户'}, status=400)
        else:
            try:
                student = Student.objects.get(id=student_id)
            except Student.DoesNotExist:
                return Response({'error': '学生不存在'}, status=404)
        
        # 获取成绩记录
        selections = CourseSelection.objects.filter(
            student=student,
            status='completed'
        ).select_related('schedule__course', 'schedule__teacher')
        
        if semester:
            selections = selections.filter(schedule__semester=semester)
        
        grade_records = GradeRecord.objects.filter(
            selection__in=selections,
            status='approved'
        ).select_related('selection')
        
        # 按学期分组
        semester_data = defaultdict(list)
        for record in grade_records:
            sem = record.selection.schedule.semester
            semester_data[sem].append(record)
        
        # 生成成绩单数据
        transcript = {
            'student_info': {
                'student_id': student.student_id,
                'name': student.name,
                'gender': student.get_gender_display(),
                'major': student.major,
                'grade': student.grade,
                'class_name': student.class_name,
                'admission_date': student.admission_date.isoformat() if student.admission_date else None
            },
            'semesters': [],
            'overall_statistics': {
                'total_courses': 0,
                'total_credits': 0,
                'earned_credits': 0,
                'gpa': None,
                'weighted_average': None
            }
        }
        
        all_grades = []
        total_credits = 0
        earned_credits = 0
        weighted_sum = 0
        
        for sem, records in semester_data.items():
            sem_grades = []
            sem_credits = 0
            sem_earned = 0
            sem_weighted = 0
            
            for record in records:
                course = record.selection.schedule.course
                credit = course.credit
                score = record.total_score
                
                sem_grades.append({
                    'course_code': course.course_code,
                    'course_name': course.course_name,
                    'credit': credit,
                    'course_type': course.get_type_display(),
                    'regular_score': record.regular_score,
                    'midterm_score': record.midterm_score,
                    'final_score': record.final_score,
                    'total_score': score,
                    'grade': record.grade,
                    'teacher': record.selection.schedule.teacher.name
                })
                
                sem_credits += credit
                if score and score >= 60:
                    sem_earned += credit
                    weighted_sum += score * credit
                    total_credits += credit
                    earned_credits += credit
                
                all_grades.append(record)
            
            transcript['semesters'].append({
                'semester': sem,
                'courses': sem_grades,
                'statistics': {
                    'total_courses': len(sem_grades),
                    'total_credits': sem_credits,
                    'earned_credits': sem_earned,
                    'average_score': self._calculate_average_score(records),
                    'gpa': self._calculate_gpa(records)
                }
            })
        
        # 计算总体统计
        transcript['overall_statistics']['total_courses'] = len(all_grades)
        transcript['overall_statistics']['total_credits'] = total_credits
        transcript['overall_statistics']['earned_credits'] = earned_credits
        transcript['overall_statistics']['gpa'] = self._calculate_gpa(all_grades)
        transcript['overall_statistics']['weighted_average'] = round(
            weighted_sum / total_credits, 2
        ) if total_credits > 0 else None
        
        return Response(transcript)

    @action(detail=False, methods=['get'])
    def grade_distribution(self, request):
        """成绩分布分析"""
        semester = request.query_params.get('semester')
        course_id = request.query_params.get('course_id')
        
        # 基础查询
        grade_records = GradeRecord.objects.filter(status='approved')
        
        if semester:
            grade_records = grade_records.filter(selection__schedule__semester=semester)
        if course_id:
            grade_records = grade_records.filter(selection__schedule__course_id=course_id)
        
        if not grade_records.exists():
            return Response({'message': '没有找到成绩数据'})
        
        scores = [g.total_score for g in grade_records if g.total_score is not None]
        
        return Response({
            'total_records': len(scores),
            'grade_distribution': self._get_grade_distribution(grade_records),
            'score_intervals': self._get_score_distribution(scores),
            'visualization_data': {
                'bar_chart': self._prepare_bar_chart_data(scores),
                'pie_chart': self._prepare_pie_chart_data(grade_records)
            }
        })

    @action(detail=False, methods=['get'])
    def grade_warnings(self, request):
        """成绩预警"""
        semester = request.query_params.get('semester')
        warning_type = request.query_params.get('type', 'all')  # all, fail, low_score, trend
        
        warnings = []
        
        # 获取成绩记录
        grade_records = GradeRecord.objects.filter(status='approved')
        
        if semester:
            grade_records = grade_records.filter(selection__schedule__semester=semester)
        
        # 1. 不及格预警
        if warning_type in ['all', 'fail']:
            fail_records = grade_records.filter(
                Q(total_score__lt=60) | Q(grade='F')
            ).select_related('selection__student', 'selection__schedule__course')
            
            for record in fail_records:
                warnings.append({
                    'type': 'fail',
                    'severity': 'high',
                    'student_id': record.selection.student.student_id,
                    'student_name': record.selection.student.name,
                    'course_name': record.selection.schedule.course.course_name,
                    'score': record.total_score,
                    'grade': record.grade,
                    'message': f'学生 {record.selection.student.name} 在课程 {record.selection.schedule.course.course_name} 中成绩不及格（{record.total_score}分）'
                })
        
        # 2. 低分预警（60-70分）
        if warning_type in ['all', 'low_score']:
            low_records = grade_records.filter(
                total_score__gte=60,
                total_score__lt=70
            ).select_related('selection__student', 'selection__schedule__course')
            
            for record in low_records:
                warnings.append({
                    'type': 'low_score',
                    'severity': 'medium',
                    'student_id': record.selection.student.student_id,
                    'student_name': record.selection.student.name,
                    'course_name': record.selection.schedule.course.course_name,
                    'score': record.total_score,
                    'grade': record.grade,
                    'message': f'学生 {record.selection.student.name} 在课程 {record.selection.schedule.course.course_name} 中成绩偏低（{record.total_score}分），建议关注'
                })
        
        # 3. 趋势预警（成绩下滑）
        if warning_type in ['all', 'trend']:
            # 获取有多个学期成绩的学生
            students_with_multiple = grade_records.values(
                'selection__student'
            ).annotate(
                sem_count=Count('selection__schedule__semester', distinct=True)
            ).filter(sem_count__gte=2)
            
            for item in students_with_multiple:
                student_records = grade_records.filter(
                    selection__student_id=item['selection__student']
                ).order_by('selection__schedule__semester')
                
                # 检查成绩趋势
                scores = [r.total_score for r in student_records if r.total_score]
                if len(scores) >= 2:
                    if scores[-1] < scores[-2] - 10:  # 成绩下滑超过10分
                        student = student_records.first().selection.student
                        warnings.append({
                            'type': 'trend',
                            'severity': 'medium',
                            'student_id': student.student_id,
                            'student_name': student.name,
                            'previous_score': scores[-2],
                            'current_score': scores[-1],
                            'message': f'学生 {student.name} 成绩下滑明显（从{scores[-2]}分降至{scores[-1]}分），建议关注'
                        })
        
        # 按严重程度排序
        warnings.sort(key=lambda x: {'high': 0, 'medium': 1, 'low': 2}[x['severity']])
        
        return Response({
            'total_warnings': len(warnings),
            'by_type': {
                'fail': sum(1 for w in warnings if w['type'] == 'fail'),
                'low_score': sum(1 for w in warnings if w['type'] == 'low_score'),
                'trend': sum(1 for w in warnings if w['type'] == 'trend')
            },
            'warnings': warnings
        })

    @action(detail=False, methods=['get'])
    def compare_grades(self, request):
        """成绩对比分析"""
        semester1 = request.query_params.get('semester1')
        semester2 = request.query_params.get('semester2')
        course_id = request.query_params.get('course_id')
        
        if not semester1 or not semester2:
            return Response({'error': '请指定两个学期进行对比'}, status=400)
        
        # 获取两个学期的成绩
        query1 = GradeRecord.objects.filter(
            status='approved',
            selection__schedule__semester=semester1
        )
        query2 = GradeRecord.objects.filter(
            status='approved',
            selection__schedule__semester=semester2
        )
        
        if course_id:
            query1 = query1.filter(selection__schedule__course_id=course_id)
            query2 = query2.filter(selection__schedule__course_id=course_id)
        
        scores1 = [g.total_score for g in query1 if g.total_score is not None]
        scores2 = [g.total_score for g in query2 if g.total_score is not None]
        
        comparison = {
            'semester1': {
                'semester': semester1,
                'total_records': len(scores1),
                'average': round(sum(scores1) / len(scores1), 2) if scores1 else None,
                'pass_rate': self._calculate_pass_rate(scores1),
                'excellent_rate': self._calculate_excellent_rate(scores1),
                'grade_distribution': self._get_grade_distribution(query1)
            },
            'semester2': {
                'semester': semester2,
                'total_records': len(scores2),
                'average': round(sum(scores2) / len(scores2), 2) if scores2 else None,
                'pass_rate': self._calculate_pass_rate(scores2),
                'excellent_rate': self._calculate_excellent_rate(scores2),
                'grade_distribution': self._get_grade_distribution(query2)
            },
            'differences': {}
        }
        
        # 计算差异
        if scores1 and scores2:
            avg1 = sum(scores1) / len(scores1)
            avg2 = sum(scores2) / len(scores2)
            comparison['differences']['average_difference'] = round(avg2 - avg1, 2)
            comparison['differences']['average_change_percent'] = round((avg2 - avg1) / avg1 * 100, 2) if avg1 > 0 else None
        
        pass_rate1 = self._calculate_pass_rate(scores1)
        pass_rate2 = self._calculate_pass_rate(scores2)
        if pass_rate1 is not None and pass_rate2 is not None:
            comparison['differences']['pass_rate_difference'] = round(pass_rate2 - pass_rate1, 4)
        
        return Response(comparison)

    @action(detail=False, methods=['get'])
    def trend_analysis(self, request):
        """成绩趋势分析"""
        student_id = request.query_params.get('student_id')
        course_id = request.query_params.get('course_id')
        
        # 基础查询
        grade_records = GradeRecord.objects.filter(status='approved')
        
        if student_id:
            grade_records = grade_records.filter(selection__student_id=student_id)
        if course_id:
            grade_records = grade_records.filter(selection__schedule__course_id=course_id)
        
        # 按学期分组
        semester_data = defaultdict(list)
        for record in grade_records:
            sem = record.selection.schedule.semester
            semester_data[sem].append(record)
        
        # 计算每个学期的统计数据
        trend_data = []
        for sem in sorted(semester_data.keys()):
            records = semester_data[sem]
            scores = [g.total_score for g in records if g.total_score is not None]
            
            if scores:
                trend_data.append({
                    'semester': sem,
                    'total_students': len(records),
                    'average_score': round(sum(scores) / len(scores), 2),
                    'pass_rate': self._calculate_pass_rate(scores),
                    'excellent_rate': self._calculate_excellent_rate(scores),
                    'median': statistics.median(scores)
                })
        
        # 计算趋势指标
        trend_indicators = {}
        if len(trend_data) >= 2:
            # 平均成绩趋势
            avg_scores = [d['average_score'] for d in trend_data if d['average_score']]
            if len(avg_scores) >= 2:
                trend_indicators['average_score_trend'] = {
                    'is_improving': avg_scores[-1] > avg_scores[0],
                    'total_change': round(avg_scores[-1] - avg_scores[0], 2),
                    'change_percent': round((avg_scores[-1] - avg_scores[0]) / avg_scores[0] * 100, 2) if avg_scores[0] > 0 else None
                }
            
            # 及格率趋势
            pass_rates = [d['pass_rate'] for d in trend_data if d['pass_rate'] is not None]
            if len(pass_rates) >= 2:
                trend_indicators['pass_rate_trend'] = {
                    'is_improving': pass_rates[-1] > pass_rates[0],
                    'total_change': round(pass_rates[-1] - pass_rates[0], 4)
                }
        
        return Response({
            'trend_data': trend_data,
            'trend_indicators': trend_indicators,
            'visualization_data': {
                'line_chart': self._prepare_line_chart_data(trend_data)
            }
        })

    def _get_grade_distribution(self, grade_records):
        """获取等级分布"""
        distribution = {
            'A': 0, 'B': 0, 'C': 0, 'D': 0, 'F': 0, 'unknown': 0
        }
        
        for record in grade_records:
            if record.grade:
                distribution[record.grade] = distribution.get(record.grade, 0) + 1
            else:
                distribution['unknown'] += 1
        
        total = sum(distribution.values())
        if total > 0:
            distribution_percent = {
                k: round(v / total, 4) for k, v in distribution.items()
            }
        else:
            distribution_percent = {k: 0 for k in distribution}
        
        return {
            'counts': distribution,
            'percentages': distribution_percent
        }

    def _get_score_distribution(self, scores):
        """获取分数段分布"""
        intervals = {
            '90-100': 0, '80-89': 0, '70-79': 0, '60-69': 0, '0-59': 0
        }
        
        for score in scores:
            if score >= 90:
                intervals['90-100'] += 1
            elif score >= 80:
                intervals['80-89'] += 1
            elif score >= 70:
                intervals['70-79'] += 1
            elif score >= 60:
                intervals['60-69'] += 1
            else:
                intervals['0-59'] += 1
        
        total = len(scores)
        if total > 0:
            intervals_percent = {
                k: round(v / total, 4) for k, v in intervals.items()
            }
        else:
            intervals_percent = {k: 0 for k in intervals}
        
        return {
            'counts': intervals,
            'percentages': intervals_percent
        }

    def _calculate_pass_rate(self, scores):
        """计算及格率"""
        if not scores:
            return None
        pass_count = sum(1 for s in scores if s >= 60)
        return round(pass_count / len(scores), 4)

    def _calculate_excellent_rate(self, scores):
        """计算优秀率"""
        if not scores:
            return None
        excellent_count = sum(1 for s in scores if s >= 90)
        return round(excellent_count / len(scores), 4)

    def _calculate_gpa(self, grade_records):
        """计算GPA"""
        grade_points = {
            'A': 4.0, 'B': 3.0, 'C': 2.0, 'D': 1.0, 'F': 0.0
        }
        
        total_credits = 0
        weighted_points = 0
        
        for record in grade_records:
            credit = record.selection.schedule.course.credit if record.selection else 0
            if record.grade and record.grade in grade_points:
                total_credits += credit
                weighted_points += grade_points[record.grade] * credit
        
        if total_credits > 0:
            return round(weighted_points / total_credits, 2)
        return None

    def _calculate_average_score(self, grade_records):
        """计算平均成绩"""
        scores = [g.total_score for g in grade_records if g.total_score is not None]
        if not scores:
            return None
        return round(sum(scores) / len(scores), 2)

    def _calculate_quartile(self, scores, quartile):
        """计算四分位数"""
        sorted_scores = sorted(scores)
        n = len(sorted_scores)
        index = int(n * quartile)
        return sorted_scores[index] if n > 0 else None

    def _prepare_bar_chart_data(self, scores):
        """准备柱状图数据"""
        distribution = self._get_score_distribution(scores)
        return {
            'labels': list(distribution['counts'].keys()),
            'datasets': [{
                'label': '学生人数',
                'data': list(distribution['counts'].values())
            }]
        }

    def _prepare_pie_chart_data(self, grade_records):
        """准备饼图数据"""
        distribution = self._get_grade_distribution(grade_records)
        return {
            'labels': [k for k, v in distribution['counts'].items() if v > 0],
            'datasets': [{
                'data': [v for k, v in distribution['counts'].items() if v > 0]
            }]
        }

    def _prepare_line_chart_data(self, trend_data):
        """准备折线图数据"""
        return {
            'labels': [d['semester'] for d in trend_data],
            'datasets': [
                {
                    'label': '平均成绩',
                    'data': [d['average_score'] for d in trend_data]
                },
                {
                    'label': '及格率',
                    'data': [d['pass_rate'] * 100 if d['pass_rate'] else None for d in trend_data]
                }
            ]
        }


class GradeStatisticsViewSet(viewsets.ModelViewSet):
    """成绩统计管理视图集"""
    queryset = GradeStatistics.objects.all()
    serializer_class = GradeStatisticsSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    @action(detail=False, methods=['post'])
    def calculate_statistics(self, request):
        """计算成绩统计"""
        course_id = request.data.get('course_id')
        semester = request.data.get('semester')

        # 获取该课程该学期的所有成绩记录
        grade_records = GradeRecord.objects.filter(
            selection__schedule__course_id=course_id,
            selection__schedule__semester=semester,
            status='approved'
        )

        if not grade_records.exists():
            return Response({'error': 'No grade records found for this course and semester'}, status=404)

        # 计算统计数据
        scores = [record.total_score for record in grade_records if record.total_score]
        if not scores:
            return Response({'error': 'No valid scores found'}, status=404)

        average_score = sum(scores) / len(scores)
        highest_score = max(scores)
        lowest_score = min(scores)
        pass_count = sum(1 for score in scores if score >= 60)
        pass_rate = pass_count / len(scores)
        excellent_count = sum(1 for score in scores if score >= 90)
        excellent_rate = excellent_count / len(scores)

        # 创建或更新统计记录
        statistics, created = GradeStatistics.objects.update_or_create(
            course_id=course_id,
            semester=semester,
            defaults={
                'average_score': average_score,
                'highest_score': highest_score,
                'lowest_score': lowest_score,
                'pass_rate': pass_rate,
                'excellent_rate': excellent_rate,
                'data_count': len(scores)
            }
        )

        serializer = self.get_serializer(statistics)
        return Response(serializer.data)
