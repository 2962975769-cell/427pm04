from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AttendanceRecordViewSet, AttendanceStatisticsViewSet, AttendanceWarningViewSet

router = DefaultRouter()
router.register(r'records', AttendanceRecordViewSet, basename='attendance-record')
router.register(r'statistics', AttendanceStatisticsViewSet, basename='attendance-statistics')
router.register(r'warnings', AttendanceWarningViewSet, basename='attendance-warning')

urlpatterns = [
    path('', include(router.urls)),
]
