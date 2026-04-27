from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ClassroomViewSet, TimeSlotViewSet, ScheduleViewSet

router = DefaultRouter()
router.register(r'classrooms', ClassroomViewSet, basename='classroom')
router.register(r'time-slots', TimeSlotViewSet, basename='time-slot')
router.register(r'schedules', ScheduleViewSet, basename='schedule')

urlpatterns = [
    path('', include(router.urls)),
]
