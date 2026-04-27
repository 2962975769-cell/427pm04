from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import BackupViewSet, BackupScheduleViewSet, BackupLogViewSet

router = DefaultRouter()
router.register(r'backups', BackupViewSet, basename='backup')
router.register(r'schedules', BackupScheduleViewSet, basename='backup-schedule')
router.register(r'logs', BackupLogViewSet, basename='backup-log')

urlpatterns = [
    path('', include(router.urls)),
]
