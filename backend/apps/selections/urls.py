from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CourseSelectionViewSet, SelectionPeriodViewSet, SelectionRuleViewSet

router = DefaultRouter()
router.register(r'selections', CourseSelectionViewSet, basename='selection')
router.register(r'periods', SelectionPeriodViewSet, basename='period')
router.register(r'rules', SelectionRuleViewSet, basename='rule')

urlpatterns = [
    path('', include(router.urls)),
]
