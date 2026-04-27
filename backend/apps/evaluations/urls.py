from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import EvaluationIndicatorViewSet, EvaluationViewSet, FeedbackViewSet, EvaluationStatisticsViewSet

router = DefaultRouter()
router.register(r'indicators', EvaluationIndicatorViewSet, basename='evaluation-indicator')
router.register(r'evaluations', EvaluationViewSet, basename='evaluation')
router.register(r'feedbacks', FeedbackViewSet, basename='feedback')
router.register(r'statistics', EvaluationStatisticsViewSet, basename='evaluation-statistics')

urlpatterns = [
    path('', include(router.urls)),
]
