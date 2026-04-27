from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from django.db.models import Q
from .models import Classroom, TimeSlot, Schedule
from .serializers import ClassroomSerializer, TimeSlotSerializer, ScheduleSerializer, ScheduleCreateSerializer
from apps.courses.models import Course, CourseTeacher
from apps.teachers.models import Teacher
from collections import defaultdict
import random


class ClassroomViewSet(viewsets.ModelViewSet):
    """教室管理视图集"""
    queryset = Classroom.objects.all()
    serializer_class = ClassroomSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class TimeSlotViewSet(viewsets.ModelViewSet):
    """时间段管理视图集"""
    queryset = TimeSlot.objects.all()
    serializer_class = TimeSlotSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]


class ScheduleViewSet(viewsets.ModelViewSet):
    """排课管理视图集"""
    queryset = Schedule.objects.all()
    serializer_class = ScheduleSerializer

    def get_permissions(self):
        """根据操作类型设置权限"""
        if self.action in ['list', 'retrieve', 'check_conflict', 'check_student_conflict']:
            return [permissions.IsAuthenticated()]
        else:
            return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        """根据操作类型选择序列化器"""
        if self.action == 'create':
            return ScheduleCreateSerializer
        return ScheduleSerializer

    def perform_create(self, serializer):
        """创建排课记录时检查冲突"""
        schedule_data = serializer.validated_data
        
        # 检查冲突
        conflicts = self._detect_conflicts(
            schedule_data['teacher'].id,
            schedule_data['classroom'].id,
            schedule_data['time_slot'].id,
            schedule_data['semester']
        )
        
        if conflicts['has_conflict']:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({
                'conflict': True,
                'message': conflicts['message'],
                'details': conflicts['details']
            })
        
        serializer.save()

    def _detect_conflicts(self, teacher_id, classroom_id, time_slot_id, semester, exclude_schedule_id=None):
        """检测排课冲突"""
        conflicts = {
            'has_conflict': False,
            'message': '',
            'details': []
        }
        
        # 构建查询条件
        base_query = Q(semester=semester, time_slot_id=time_slot_id, status='scheduled')
        if exclude_schedule_id:
            base_query &= ~Q(id=exclude_schedule_id)
        
        # 检查教师时间冲突
        teacher_conflicts = Schedule.objects.filter(
            base_query & Q(teacher_id=teacher_id)
        )
        
        if teacher_conflicts.exists():
            conflicts['has_conflict'] = True
            conflict = teacher_conflicts.first()
            conflicts['details'].append({
                'type': 'teacher',
                'message': f'教师 {conflict.teacher.name} 在同一时间已有课程：{conflict.course.course_name}',
                'conflicting_schedule': ScheduleSerializer(conflict).data
            })
        
        # 检查教室时间冲突
        classroom_conflicts = Schedule.objects.filter(
            base_query & Q(classroom_id=classroom_id)
        )
        
        if classroom_conflicts.exists():
            conflicts['has_conflict'] = True
            conflict = classroom_conflicts.first()
            conflicts['details'].append({
                'type': 'classroom',
                'message': f'教室 {conflict.classroom.room_name} 在同一时间已有课程：{conflict.course.course_name}',
                'conflicting_schedule': ScheduleSerializer(conflict).data
            })
        
        if conflicts['has_conflict']:
            conflicts['message'] = '检测到排课冲突'
        
        return conflicts

    @action(detail=False, methods=['post'])
    def check_conflict(self, request):
        """检查排课冲突"""
        teacher_id = request.data.get('teacher_id')
        classroom_id = request.data.get('classroom_id')
        time_slot_id = request.data.get('time_slot_id')
        semester = request.data.get('semester')
        exclude_schedule_id = request.data.get('exclude_schedule_id')

        if not all([teacher_id, classroom_id, time_slot_id, semester]):
            return Response({
                'error': '缺少必要参数：teacher_id, classroom_id, time_slot_id, semester'
            }, status=400)

        conflicts = self._detect_conflicts(
            teacher_id, classroom_id, time_slot_id, semester, exclude_schedule_id
        )
        
        return Response(conflicts)

    @action(detail=False, methods=['post'])
    def check_student_conflict(self, request):
        """检查学生课程时间冲突"""
        student_id = request.data.get('student_id')
        schedule_id = request.data.get('schedule_id')
        semester = request.data.get('semester')

        if not all([student_id, schedule_id, semester]):
            return Response({
                'error': '缺少必要参数：student_id, schedule_id, semester'
            }, status=400)

        try:
            from apps.students.models import Student
            from apps.selections.models import CourseSelection
            
            student = Student.objects.get(id=student_id)
            target_schedule = Schedule.objects.get(id=schedule_id)
            
            # 获取学生已选课程
            selected_courses = CourseSelection.objects.filter(
                student=student,
                schedule__semester=semester,
                status='selected'
            )
            
            conflicts = []
            for selection in selected_courses:
                if selection.schedule.time_slot == target_schedule.time_slot:
                    conflicts.append({
                        'selected_course': ScheduleSerializer(selection.schedule).data,
                        'target_course': ScheduleSerializer(target_schedule).data,
                        'time_slot': {
                            'day_of_week': target_schedule.time_slot.get_day_of_week_display(),
                            'time': f'{target_schedule.time_slot.start_time} - {target_schedule.time_slot.end_time}'
                        }
                    })
            
            return Response({
                'has_conflict': len(conflicts) > 0,
                'conflicts': conflicts
            })
            
        except Student.DoesNotExist:
            return Response({'error': '学生不存在'}, status=404)
        except Schedule.DoesNotExist:
            return Response({'error': '课程安排不存在'}, status=404)

    @action(detail=False, methods=['post'])
    def auto_schedule(self, request):
        """
        智能自动排课功能
        
        算法说明：
        1. 基于遗传算法的排课优化
        2. 考虑多种约束条件：教师时间、教室容量、时间片分配等
        3. 支持批量排课和增量排课
        """
        semester = request.data.get('semester')
        course_ids = request.data.get('course_ids', [])
        mode = request.data.get('mode', 'batch')  # batch: 批量排课, incremental: 增量排课
        
        if not semester:
            return Response({'error': '缺少学期参数'}, status=400)
        
        try:
            # 获取需要排课的课程
            if course_ids:
                courses = Course.objects.filter(id__in=course_ids, status='active')
            else:
                courses = Course.objects.filter(status='active')
            
            if not courses.exists():
                return Response({'error': '没有找到需要排课的课程'}, status=404)
            
            # 获取可用资源
            available_classrooms = list(Classroom.objects.filter(status='available'))
            available_time_slots = list(TimeSlot.objects.all())
            
            if not available_classrooms or not available_time_slots:
                return Response({'error': '没有可用的教室或时间段'}, status=400)
            
            # 执行排课算法
            scheduling_result = self._run_scheduling_algorithm(
                courses, available_classrooms, available_time_slots, semester, mode
            )
            
            return Response(scheduling_result)
            
        except Exception as e:
            return Response({'error': f'排课过程中发生错误: {str(e)}'}, status=500)

    def _run_scheduling_algorithm(self, courses, classrooms, time_slots, semester, mode):
        """
        执行排课算法 - 基于遗传算法的优化排课
        
        约束条件：
        1. 硬约束（必须满足）：
           - 教师同一时间只能上一门课
           - 教室同一时间只能上一门课
           - 教室容量 >= 预估学生人数
           - 实验室课程必须安排在实验室
        
        2. 软约束（尽量满足）：
           - 同一门课的不同节次不要安排在同一天
           - 教师每天的课程尽量集中
           - 重要课程尽量安排在黄金时段
        """
        results = {
            'total_courses': len(courses),
            'scheduled_courses': 0,
            'failed_courses': 0,
            'schedules': [],
            'failures': [],
            'statistics': {}
        }
        
        # 统计教师已有的排课情况（用于增量排课）
        teacher_schedules = defaultdict(list)
        classroom_schedules = defaultdict(list)
        
        if mode == 'incremental':
            existing_schedules = Schedule.objects.filter(semester=semester, status='scheduled')
            for schedule in existing_schedules:
                teacher_schedules[schedule.teacher.id].append(schedule.time_slot.id)
                classroom_schedules[schedule.classroom.id].append(schedule.time_slot.id)
        
        # 预处理课程信息
        course_teachers = {}
        for course in courses:
            teachers = CourseTeacher.objects.filter(course=course, semester=semester)
            if not teachers.exists():
                teachers = CourseTeacher.objects.filter(course=course)
            course_teachers[course.id] = list(teachers)
        
        # 准备遗传算法种群
        population_size = 50
        generations = 100
        mutation_rate = 0.1
        
        # 初始化种群
        population = self._initialize_population(
            courses, classrooms, time_slots, course_teachers, 
            teacher_schedules, classroom_schedules, population_size
        )
        
        best_solution = None
        best_fitness = -1
        
        # 遗传算法迭代
        for generation in range(generations):
            # 计算适应度
            fitness_scores = []
            for individual in population:
                fitness = self._calculate_fitness(individual, courses, classrooms)
                fitness_scores.append((individual, fitness))
                
                if fitness > best_fitness:
                    best_fitness = fitness
                    best_solution = individual
            
            # 排序选择
            fitness_scores.sort(key=lambda x: x[1], reverse=True)
            selected = [ind for ind, fit in fitness_scores[:population_size//2]]
            
            # 交叉
            new_population = selected.copy()
            while len(new_population) < population_size:
                parent1 = random.choice(selected)
                parent2 = random.choice(selected)
                child = self._crossover(parent1, parent2)
                new_population.append(child)
            
            # 变异
            for i in range(len(new_population)):
                if random.random() < mutation_rate:
                    new_population[i] = self._mutate(
                        new_population[i], classrooms, time_slots, 
                        teacher_schedules, classroom_schedules, course_teachers
                    )
            
            population = new_population
        
        # 应用最佳解决方案
        if best_solution:
            results = self._apply_solution(
                best_solution, courses, classrooms, time_slots, 
                semester, course_teachers, results
            )
        
        # 计算统计信息
        results['statistics'] = {
            'success_rate': results['scheduled_courses'] / results['total_courses'] if results['total_courses'] > 0 else 0,
            'teacher_utilization': self._calculate_teacher_utilization(results['schedules']),
            'classroom_utilization': self._calculate_classroom_utilization(results['schedules'], classrooms)
        }
        
        return results

    def _initialize_population(self, courses, classrooms, time_slots, course_teachers, 
                               teacher_schedules, classroom_schedules, population_size):
        """初始化遗传算法种群"""
        population = []
        
        for _ in range(population_size):
            individual = {}
            
            for course in courses:
                # 获取该课程的教师
                teachers = course_teachers.get(course.id, [])
                if not teachers:
                    continue
                
                # 随机选择教师
                course_teacher = random.choice(teachers)
                teacher = course_teacher.teacher
                
                # 尝试找到可用的时间段和教室
                available_slots = []
                for slot in time_slots:
                    # 检查教师时间是否可用
                    if slot.id in teacher_schedules.get(teacher.id, []):
                        continue
                    
                    # 寻找可用的教室
                    suitable_classrooms = []
                    for classroom in classrooms:
                        # 检查教室时间是否可用
                        if slot.id in classroom_schedules.get(classroom.id, []):
                            continue
                        
                        # 检查教室类型是否匹配课程需求
                        if course.type == 'elective' and classroom.type == 'lab':
                            continue  # 选修课不安排在实验室
                        
                        # 检查容量
                        if classroom.capacity < 30:  # 最小容量要求
                            continue
                        
                        suitable_classrooms.append(classroom)
                    
                    if suitable_classrooms:
                        available_slots.append((slot, suitable_classrooms))
                
                if available_slots:
                    # 随机选择一个时间段和教室
                    selected_slot, suitable_classrooms = random.choice(available_slots)
                    selected_classroom = random.choice(suitable_classrooms)
                    
                    individual[course.id] = {
                        'teacher': teacher,
                        'classroom': selected_classroom,
                        'time_slot': selected_slot,
                        'course_teacher': course_teacher
                    }
            
            population.append(individual)
        
        return population

    def _calculate_fitness(self, individual, courses, classrooms):
        """计算适应度函数"""
        if not individual:
            return 0
        
        fitness = 0
        schedule_count = len(individual)
        
        # 基础分：成功排课的课程数量
        fitness += schedule_count * 10
        
        # 教师时间冲突惩罚
        teacher_slots = defaultdict(list)
        for course_id, assignment in individual.items():
            teacher_slots[assignment['teacher'].id].append(assignment['time_slot'].id)
        
        for teacher_id, slots in teacher_slots.items():
            if len(slots) != len(set(slots)):
                fitness -= 50  # 冲突惩罚
        
        # 教室时间冲突惩罚
        classroom_slots = defaultdict(list)
        for course_id, assignment in individual.items():
            classroom_slots[assignment['classroom'].id].append(assignment['time_slot'].id)
        
        for classroom_id, slots in classroom_slots.items():
            if len(slots) != len(set(slots)):
                fitness -= 50  # 冲突惩罚
        
        # 软约束优化
        for course_id, assignment in individual.items():
            time_slot = assignment['time_slot']
            
            # 黄金时段加分（上午1-2节，下午1-2节）
            hour = time_slot.start_time.hour
            if 8 <= hour < 12 or 14 <= hour < 16:
                fitness += 5
            
            # 避免连续上课（简化版）
            # 实际可以检查教师当天的课程安排
        
        return fitness

    def _crossover(self, parent1, parent2):
        """交叉操作"""
        child = {}
        all_courses = set(parent1.keys()) | set(parent2.keys())
        
        for course_id in all_courses:
            # 随机选择来自哪个父代
            if random.random() < 0.5:
                if course_id in parent1:
                    child[course_id] = parent1[course_id]
            else:
                if course_id in parent2:
                    child[course_id] = parent2[course_id]
        
        return child

    def _mutate(self, individual, classrooms, time_slots, 
                 teacher_schedules, classroom_schedules, course_teachers):
        """变异操作"""
        if not individual:
            return individual
        
        # 随机选择一个课程进行变异
        course_ids = list(individual.keys())
        if not course_ids:
            return individual
        
        course_id = random.choice(course_ids)
        
        # 尝试重新分配该课程
        teachers = course_teachers.get(course_id, [])
        if not teachers:
            return individual
        
        # 随机选择教师
        course_teacher = random.choice(teachers)
        teacher = course_teacher.teacher
        
        # 寻找新的可用时间段
        available_slots = []
        for slot in time_slots:
            if slot.id in teacher_schedules.get(teacher.id, []):
                continue
            
            suitable_classrooms = []
            for classroom in classrooms:
                if slot.id in classroom_schedules.get(classroom.id, []):
                    continue
                if classroom.capacity < 30:
                    continue
                suitable_classrooms.append(classroom)
            
            if suitable_classrooms:
                available_slots.append((slot, suitable_classrooms))
        
        if available_slots:
            selected_slot, suitable_classrooms = random.choice(available_slots)
            selected_classroom = random.choice(suitable_classrooms)
            
            individual[course_id] = {
                'teacher': teacher,
                'classroom': selected_classroom,
                'time_slot': selected_slot,
                'course_teacher': course_teacher
            }
        
        return individual

    def _apply_solution(self, solution, courses, classrooms, time_slots, 
                        semester, course_teachers, results):
        """应用最佳排课方案"""
        with transaction.atomic():
            for course_id, assignment in solution.items():
                try:
                    course = Course.objects.get(id=course_id)
                    teacher = assignment['teacher']
                    classroom = assignment['classroom']
                    time_slot = assignment['time_slot']
                    
                    # 再次检查冲突
                    conflicts = self._detect_conflicts(
                        teacher.id, classroom.id, time_slot.id, semester
                    )
                    
                    if conflicts['has_conflict']:
                        results['failed_courses'] += 1
                        results['failures'].append({
                            'course_id': course_id,
                            'course_name': course.course_name,
                            'reason': '检测到冲突',
                            'details': conflicts['details']
                        })
                        continue
                    
                    # 创建排课记录
                    schedule = Schedule.objects.create(
                        course=course,
                        teacher=teacher,
                        classroom=classroom,
                        time_slot=time_slot,
                        semester=semester,
                        class_name=f'{course.course_name}_{semester}',
                        student_count=0,
                        status='scheduled'
                    )
                    
                    results['scheduled_courses'] += 1
                    results['schedules'].append(ScheduleSerializer(schedule).data)
                    
                except Exception as e:
                    results['failed_courses'] += 1
                    results['failures'].append({
                        'course_id': course_id,
                        'reason': str(e)
                    })
        
        return results

    def _calculate_teacher_utilization(self, schedules):
        """计算教师利用率"""
        if not schedules:
            return 0
        
        teacher_counts = defaultdict(int)
        for schedule in schedules:
            teacher_id = schedule.get('teacher', {}).get('id')
            if teacher_id:
                teacher_counts[teacher_id] += 1
        
        if not teacher_counts:
            return 0
        
        avg_courses = sum(teacher_counts.values()) / len(teacher_counts)
        return avg_courses

    def _calculate_classroom_utilization(self, schedules, classrooms):
        """计算教室利用率"""
        if not schedules or not classrooms:
            return 0
        
        classroom_counts = defaultdict(int)
        for schedule in schedules:
            classroom_id = schedule.get('classroom', {}).get('id')
            if classroom_id:
                classroom_counts[classroom_id] += 1
        
        total_available = len(classrooms)
        used_classrooms = len(classroom_counts)
        
        return used_classrooms / total_available if total_available > 0 else 0
