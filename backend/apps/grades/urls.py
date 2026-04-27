from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import GradeRecordViewSet, GradeStatisticsViewSet

router = DefaultRouter()
router.register(r'records', GradeRecordViewSet, basename='grade-record')
router.register(r'statistics', GradeStatisticsViewSet, basename='grade-statistics')

urlpatterns = [
    path('', include(router.urls)),
]
