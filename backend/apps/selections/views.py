from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Q, Count, Avg, F
from django.db import transaction
from collections import defaultdict
from .models import CourseSelection, SelectionPeriod, SelectionRule
from apps.students.models import Student
from apps.schedules.models import Schedule
from apps.courses.models import Course, CourseTeacher
from apps.grades.models import GradeRecord
from apps.evaluations.models import EvaluationStatistics
from .serializers import CourseSelectionSerializer, CourseSelectionCreateSerializer, SelectionPeriodSerializer, SelectionRuleSerializer
from apps.schedules.serializers import ScheduleSerializer


class CourseSelectionViewSet(viewsets.ModelViewSet):
    """选课管理视图集"""
    queryset = CourseSelection.objects.all()
    serializer_class = CourseSelectionSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        elif self.action in ['create', 'destroy', 'my_courses', 'available_courses', 
                             'check_eligibility', 'recommendations', 'selection_statistics',
                             'course_status', 'monitor_dashboard']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return CourseSelectionCreateSerializer
        return CourseSelectionSerializer

    def _check_selection_period(self):
        """检查是否在选课周期内"""
        current_time = timezone.now()
        active_period = SelectionPeriod.objects.filter(
            start_time__lte=current_time,
            end_time__gte=current_time,
            status='active'
        ).first()
        return active_period

    def _check_selection_rules(self, student, schedule):
        """检查选课规则"""
        semester = schedule.semester
        rule = SelectionRule.objects.filter(semester=semester, is_active=True).first()
        
        if not rule:
            return True, None
        
        # 检查已选课程
        selected_courses = CourseSelection.objects.filter(
            student=student,
            schedule__semester=semester,
            status='selected'
        )
        
        # 检查已选学分
        total_credit = sum(course.schedule.course.credit for course in selected_courses)
        new_credit = schedule.course.credit
        
        if total_credit + new_credit > rule.max_credit:
            return False, f'已超过最大学分限制 {rule.max_credit}，当前已选 {total_credit} 学分'
        
        # 检查最小学分
        if total_credit + new_credit < rule.min_credit and selected_courses.count() + 1 > 0:
            # 这是一个软约束，只做警告
            pass
        
        # 检查已选课程数
        if selected_courses.count() >= rule.max_courses:
            return False, f'已超过最多课程数限制 {rule.max_courses}'
        
        return True, None

    def _check_time_conflict(self, student, new_schedule):
        """检查时间冲突"""
        semester = new_schedule.semester
        time_slot = new_schedule.time_slot
        
        conflicting_courses = CourseSelection.objects.filter(
            student=student,
            schedule__semester=semester,
            schedule__time_slot=time_slot,
            status='selected'
        )
        
        if conflicting_courses.exists():
            conflict = conflicting_courses.first()
            return False, {
                'message': f'与已选课程时间冲突',
                'conflicting_course': {
                    'course_name': conflict.schedule.course.course_name,
                    'course_code': conflict.schedule.course.course_code,
                    'teacher': conflict.schedule.teacher.name,
                    'time': f'{conflict.schedule.time_slot.get_day_of_week_display()} {conflict.schedule.time_slot.start_time}-{conflict.schedule.time_slot.end_time}',
                    'classroom': conflict.schedule.classroom.room_name
                }
            }
        
        return True, None

    def _check_course_capacity(self, schedule):
        """检查课程容量"""
        if schedule.student_count >= schedule.classroom.capacity:
            return False, f'课程人数已满（当前 {schedule.student_count}/{schedule.classroom.capacity}）'
        return True, None

    def _check_prerequisites(self, student, course):
        """检查先修课程要求"""
        # 这里可以实现先修课程检查逻辑
        # 简化实现，返回True
        return True, None

    def perform_create(self, serializer):
        """执行选课操作"""
        # 检查是否在选课周期内
        active_period = self._check_selection_period()
        if not active_period:
            raise ValidationError('当前不在选课周期内')

        # 获取学生和课程信息
        student = self.request.user.student_profile
        schedule = serializer.validated_data['schedule']
        
        # 检查是否已选过该课程
        existing_selection = CourseSelection.objects.filter(
            student=student,
            schedule=schedule,
            status__in=['selected', 'completed']
        ).first()
        
        if existing_selection:
            raise ValidationError('您已选择或已完成该课程')
        
        # 检查选课规则
        rules_valid, rules_message = self._check_selection_rules(student, schedule)
        if not rules_valid:
            raise ValidationError(rules_message)
        
        # 检查时间冲突
        time_valid, time_message = self._check_time_conflict(student, schedule)
        if not time_valid:
            raise ValidationError(time_message)
        
        # 检查课程容量
        capacity_valid, capacity_message = self._check_course_capacity(schedule)
        if not capacity_valid:
            raise ValidationError(capacity_message)
        
        # 检查先修课程
        prereq_valid, prereq_message = self._check_prerequisites(student, schedule.course)
        if not prereq_valid:
            raise ValidationError(prereq_message)
        
        with transaction.atomic():
            # 创建选课记录
            selection = serializer.save(student=student, status='selected')
            
            # 更新课程人数
            schedule.student_count = F('student_count') + 1
            schedule.save()

    def perform_destroy(self, instance):
        """执行退课操作"""
        # 检查是否在选课周期内
        active_period = self._check_selection_period()
        if not active_period:
            raise ValidationError('当前不在选课周期内')

        with transaction.atomic():
            # 更新课程人数
            instance.schedule.student_count = F('student_count') - 1
            instance.schedule.save()
            
            # 更新选课状态
            instance.status = 'dropped'
            instance.save()

    @action(detail=False, methods=['get'])
    def my_courses(self, request):
        """获取当前学生的已选课程"""
        user = request.user
        try:
            student = user.student_profile
            courses = CourseSelection.objects.filter(student=student, status='selected')
            serializer = self.get_serializer(courses, many=True)
            
            # 计算总学分
            total_credit = sum(course.schedule.course.credit for course in courses)
            
            return Response({
                'courses': serializer.data,
                'total_count': courses.count(),
                'total_credit': total_credit
            })
        except Student.DoesNotExist:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def available_courses(self, request):
        """获取可选课程列表"""
        user = request.user
        semester = request.query_params.get('semester')
        course_type = request.query_params.get('type')  # compulsory, elective
        department = request.query_params.get('department')
        search = request.query_params.get('search')
        
        if not semester:
            return Response({'error': '请指定学期'}, status=400)
        
        try:
            student = user.student_profile
            
            # 获取该学期的所有排课
            schedules = Schedule.objects.filter(
                semester=semester,
                status='scheduled'
            ).select_related('course', 'teacher', 'classroom', 'time_slot')
            
            # 过滤课程类型
            if course_type:
                schedules = schedules.filter(course__type=course_type)
            
            # 过滤开课部门
            if department:
                schedules = schedules.filter(course__department=department)
            
            # 搜索课程
            if search:
                schedules = schedules.filter(
                    Q(course__course_name__icontains=search) |
                    Q(course__course_code__icontains=search) |
                    Q(teacher__name__icontains=search)
                )
            
            # 获取学生已选课程
            selected_schedules = CourseSelection.objects.filter(
                student=student,
                schedule__semester=semester,
                status='selected'
            ).values_list('schedule_id', flat=True)
            
            # 准备课程列表数据
            available_courses = []
            for schedule in schedules:
                # 检查是否已选
                is_selected = schedule.id in selected_schedules
                
                # 检查是否已满
                is_full = schedule.student_count >= schedule.classroom.capacity
                
                # 检查时间冲突
                has_time_conflict = False
                if not is_selected:
                    conflict_check, _ = self._check_time_conflict(student, schedule)
                    has_time_conflict = not conflict_check
                
                # 获取课程评价信息
                try:
                    eval_stats = EvaluationStatistics.objects.get(schedule=schedule)
                    avg_score = eval_stats.average_score
                    evaluation_count = eval_stats.total_evaluations
                except EvaluationStatistics.DoesNotExist:
                    avg_score = None
                    evaluation_count = 0
                
                available_courses.append({
                    'schedule': ScheduleSerializer(schedule).data,
                    'is_selected': is_selected,
                    'is_full': is_full,
                    'has_time_conflict': has_time_conflict,
                    'available_seats': schedule.classroom.capacity - schedule.student_count,
                    'average_score': avg_score,
                    'evaluation_count': evaluation_count
                })
            
            return Response({
                'total': len(available_courses),
                'courses': available_courses
            })
            
        except Student.DoesNotExist:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['post'])
    def check_eligibility(self, request):
        """检查选课资格"""
        schedule_id = request.data.get('schedule_id')
        
        if not schedule_id:
            return Response({'error': '请指定课程'}, status=400)
        
        try:
            student = request.user.student_profile
            schedule = Schedule.objects.get(id=schedule_id)
            
            # 检查选课周期
            active_period = self._check_selection_period()
            period_valid = active_period is not None
            
            # 检查选课规则
            rules_valid, rules_message = self._check_selection_rules(student, schedule)
            
            # 检查时间冲突
            time_valid, time_message = self._check_time_conflict(student, schedule)
            
            # 检查课程容量
            capacity_valid, capacity_message = self._check_course_capacity(schedule)
            
            # 检查是否已选
            is_selected = CourseSelection.objects.filter(
                student=student,
                schedule=schedule,
                status='selected'
            ).exists()
            
            # 总体评估
            can_select = (
                period_valid and 
                rules_valid and 
                time_valid and 
                capacity_valid and 
                not is_selected
            )
            
            return Response({
                'can_select': can_select,
                'details': {
                    'period_valid': period_valid,
                    'period_message': '在选课周期内' if period_valid else '不在选课周期内',
                    'rules_valid': rules_valid,
                    'rules_message': rules_message or '符合选课规则',
                    'time_valid': time_valid,
                    'time_message': time_message if not time_valid else '无时间冲突',
                    'capacity_valid': capacity_valid,
                    'capacity_message': capacity_message or '课程容量充足',
                    'is_selected': is_selected,
                    'available_seats': schedule.classroom.capacity - schedule.student_count
                }
            })
            
        except Student.DoesNotExist:
            return Response({'error': 'Student profile not found'}, status=404)
        except Schedule.DoesNotExist:
            return Response({'error': '课程不存在'}, status=404)

    @action(detail=False, methods=['get'])
    def recommendations(self, request):
        """
        智能课程推荐
        
        推荐策略：
        1. 基于历史成绩：推荐成绩好的相关课程
        2. 基于专业方向：推荐本专业的课程
        3. 基于热门程度：推荐选课人数多的课程
        4. 基于教师评价：推荐评价高的教师课程
        5. 基于时间偏好：推荐符合学生时间习惯的课程
        """
        user = request.user
        semester = request.query_params.get('semester')
        recommendation_type = request.query_params.get('type', 'all')  # all, score, major, popular, teacher
        
        if not semester:
            return Response({'error': '请指定学期'}, status=400)
        
        try:
            student = user.student_profile
            
            # 获取该学期的所有排课
            all_schedules = Schedule.objects.filter(
                semester=semester,
                status='scheduled'
            ).select_related('course', 'teacher', 'classroom', 'time_slot')
            
            # 获取学生已选课程
            selected_ids = CourseSelection.objects.filter(
                student=student,
                schedule__semester=semester,
                status='selected'
            ).values_list('schedule_id', flat=True)
            
            # 过滤掉已选课程
            available_schedules = [s for s in all_schedules if s.id not in selected_ids]
            
            if not available_schedules:
                return Response({
                    'message': '没有可选课程',
                    'recommendations': []
                })
            
            # 计算推荐分数
            recommendations = []
            
            for schedule in available_schedules:
                score = 0
                reasons = []
                
                # 1. 基于历史成绩的推荐
                if recommendation_type in ['all', 'score']:
                    past_grades = GradeRecord.objects.filter(
                        selection__student=student,
                        selection__schedule__course__department=schedule.course.department,
                        status='approved'
                    )
                    
                    if past_grades.exists():
                        avg_score = past_grades.aggregate(Avg('total_score'))['total_score__avg']
                        if avg_score and avg_score >= 80:
                            score += 30
                            reasons.append(f'您在{schedule.course.department}相关课程平均成绩{avg_score:.1f}分，表现优秀')
                
                # 2. 基于专业方向的推荐
                if recommendation_type in ['all', 'major']:
                    if schedule.course.department == student.major or schedule.course.type == 'compulsory':
                        score += 25
                        if schedule.course.type == 'compulsory':
                            reasons.append('这是您专业的必修课程')
                        else:
                            reasons.append(f'这是{student.major}专业相关课程')
                
                # 3. 基于热门程度的推荐
                if recommendation_type in ['all', 'popular']:
                    popularity = schedule.student_count / schedule.classroom.capacity if schedule.classroom.capacity > 0 else 0
                    if popularity > 0.5:
                        score += int(popularity * 20)
                        reasons.append(f'该课程选课率{popularity*100:.0f}%，较为热门')
                
                # 4. 基于教师评价的推荐
                if recommendation_type in ['all', 'teacher']:
                    try:
                        eval_stats = EvaluationStatistics.objects.get(schedule=schedule)
                        if eval_stats.average_score >= 4.0:
                            score += 25
                            reasons.append(f'{schedule.teacher.name}老师的课程平均评分{eval_stats.average_score:.1f}分，评价优秀')
                    except EvaluationStatistics.DoesNotExist:
                        pass
                
                # 5. 时间偏好（避免已选时间段）
                conflict_check, _ = self._check_time_conflict(student, schedule)
                if not conflict_check:
                    score -= 50  # 时间冲突的课程扣分
                
                # 6. 课程容量考虑（剩余名额多的加分）
                available_seats = schedule.classroom.capacity - schedule.student_count
                if available_seats > 10:
                    score += 10
                
                recommendations.append({
                    'schedule': ScheduleSerializer(schedule).data,
                    'recommendation_score': score,
                    'reasons': reasons,
                    'available_seats': available_seats
                })
            
            # 按推荐分数排序
            recommendations.sort(key=lambda x: x['recommendation_score'], reverse=True)
            
            # 取前10个推荐
            top_recommendations = recommendations[:10]
            
            return Response({
                'total_recommendations': len(recommendations),
                'top_recommendations': top_recommendations,
                'message': f'为您推荐了{len(top_recommendations)}门课程'
            })
            
        except Student.DoesNotExist:
            return Response({'error': 'Student profile not found'}, status=404)

    @action(detail=False, methods=['get'])
    def selection_statistics(self, request):
        """选课统计信息"""
        semester = request.query_params.get('semester')
        department = request.query_params.get('department')
        
        if not semester:
            return Response({'error': '请指定学期'}, status=400)
        
        # 基础查询
        selections = CourseSelection.objects.filter(
            schedule__semester=semester,
            status='selected'
        )
        
        if department:
            selections = selections.filter(schedule__course__department=department)
        
        # 统计数据
        total_selections = selections.count()
        unique_students = selections.values('student').distinct().count()
        
        # 按课程统计
        course_stats = selections.values(
            'schedule__course__course_name',
            'schedule__course__course_code',
            'schedule__teacher__name'
        ).annotate(
            student_count=Count('id')
        ).order_by('-student_count')
        
        # 按院系统计
        dept_stats = selections.values(
            'schedule__course__department'
        ).annotate(
            selection_count=Count('id'),
            student_count=Count('student', distinct=True)
        ).order_by('-selection_count')
        
        # 按课程类型统计
        type_stats = selections.values(
            'schedule__course__type'
        ).annotate(
            count=Count('id')
        )
        
        return Response({
            'semester': semester,
            'total_selections': total_selections,
            'unique_students': unique_students,
            'course_statistics': list(course_stats[:10]),  # 前10热门课程
            'department_statistics': list(dept_stats),
            'type_statistics': list(type_stats)
        })

    @action(detail=False, methods=['get'])
    def course_status(self, request):
        """查看课程状态（实时监控）"""
        schedule_id = request.query_params.get('schedule_id')
        
        if not schedule_id:
            return Response({'error': '请指定课程'}, status=400)
        
        try:
            schedule = Schedule.objects.select_related(
                'course', 'teacher', 'classroom', 'time_slot'
            ).get(id=schedule_id)
            
            # 获取选课学生列表
            selections = CourseSelection.objects.filter(
                schedule=schedule,
                status='selected'
            ).select_related('student')
            
            # 计算统计信息
            total_capacity = schedule.classroom.capacity
            current_count = schedule.student_count
            available_seats = total_capacity - current_count
            
            # 按性别统计
            male_count = selections.filter(student__gender='male').count()
            female_count = selections.filter(student__gender='female').count()
            
            # 按年级统计
            grade_stats = selections.values(
                'student__grade'
            ).annotate(
                count=Count('id')
            ).order_by('student__grade')
            
            # 选课时间分布（最近24小时）
            last_24h = timezone.now() - timezone.timedelta(hours=24)
            recent_selections = selections.filter(selection_time__gte=last_24h).count()
            
            return Response({
                'course_info': {
                    'course_name': schedule.course.course_name,
                    'course_code': schedule.course.course_code,
                    'teacher': schedule.teacher.name,
                    'department': schedule.course.department,
                    'credit': schedule.course.credit,
                    'time': f'{schedule.time_slot.get_day_of_week_display()} {schedule.time_slot.start_time}-{schedule.time_slot.end_time}',
                    'classroom': schedule.classroom.room_name
                },
                'capacity_info': {
                    'total_capacity': total_capacity,
                    'current_count': current_count,
                    'available_seats': available_seats,
                    'fill_rate': f'{(current_count/total_capacity*100) if total_capacity > 0 else 0:.1f}%'
                },
                'student_statistics': {
                    'total_students': current_count,
                    'male_count': male_count,
                    'female_count': female_count,
                    'grade_distribution': list(grade_stats)
                },
                'selection_trend': {
                    'last_24h_selections': recent_selections,
                    'selection_time_updated': timezone.now().isoformat()
                },
                'students': [
                    {
                        'student_id': sel.student.student_id,
                        'name': sel.student.name,
                        'grade': sel.student.grade,
                        'major': sel.student.major,
                        'selection_time': sel.selection_time.isoformat()
                    }
                    for sel in selections
                ]
            })
            
        except Schedule.DoesNotExist:
            return Response({'error': '课程不存在'}, status=404)

    @action(detail=False, methods=['get'])
    def monitor_dashboard(self, request):
        """选课监控仪表盘"""
        semester = request.query_params.get('semester')
        
        if not semester:
            # 获取当前活跃的选课周期
            current_time = timezone.now()
            active_period = SelectionPeriod.objects.filter(
                start_time__lte=current_time,
                end_time__gte=current_time,
                status='active'
            ).first()
            
            if active_period:
                semester = active_period.semester
            else:
                return Response({'error': '请指定学期或选择当前选课周期'}, status=400)
        
        # 总体统计
        all_selections = CourseSelection.objects.filter(
            schedule__semester=semester,
            status='selected'
        )
        
        total_selections = all_selections.count()
        unique_students = all_selections.values('student').distinct().count()
        
        # 课程统计
        all_schedules = Schedule.objects.filter(
            semester=semester,
            status='scheduled'
        )
        total_courses = all_schedules.count()
        full_courses = all_schedules.filter(student_count__gte=F('classroom__capacity')).count()
        
        # 实时数据
        last_hour = timezone.now() - timezone.timedelta(hours=1)
        last_hour_selections = all_selections.filter(selection_time__gte=last_hour).count()
        
        # 选课周期信息
        selection_periods = SelectionPeriod.objects.filter(semester=semester)
        
        return Response({
            'semester': semester,
            'overview': {
                'total_courses': total_courses,
                'full_courses': full_courses,
                'available_courses': total_courses - full_courses,
                'total_selections': total_selections,
                'unique_students': unique_students
            },
            'real_time': {
                'last_hour_selections': last_hour_selections,
                'current_time': timezone.now().isoformat()
            },
            'selection_periods': [
                {
                    'name': period.name,
                    'start_time': period.start_time.isoformat(),
                    'end_time': period.end_time.isoformat(),
                    'status': period.status,
                    'is_active': period.status == 'active'
                }
                for period in selection_periods
            ],
            'hot_courses': self._get_hot_courses(semester),
            'department_distribution': self._get_department_distribution(semester)
        })

    def _get_hot_courses(self, semester):
        """获取热门课程"""
        selections = CourseSelection.objects.filter(
            schedule__semester=semester,
            status='selected'
        )
        
        hot_courses = selections.values(
            'schedule__course__course_name',
            'schedule__course__course_code',
            'schedule__teacher__name',
            'schedule__course__department'
        ).annotate(
            student_count=Count('id')
        ).order_by('-student_count')[:10]
        
        return list(hot_courses)

    def _get_department_distribution(self, semester):
        """获取各院系选课分布"""
        selections = CourseSelection.objects.filter(
            schedule__semester=semester,
            status='selected'
        )
        
        dept_dist = selections.values(
            'schedule__course__department'
        ).annotate(
            selection_count=Count('id'),
            student_count=Count('student', distinct=True),
            course_count=Count('schedule', distinct=True)
        ).order_by('-selection_count')
        
        return list(dept_dist)


class SelectionPeriodViewSet(viewsets.ModelViewSet):
    """选课周期管理视图集"""
    queryset = SelectionPeriod.objects.all()
    serializer_class = SelectionPeriodSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class SelectionRuleViewSet(viewsets.ModelViewSet):
    """选课规则管理视图集"""
    queryset = SelectionRule.objects.all()
    serializer_class = SelectionRuleSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]
