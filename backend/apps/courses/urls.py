from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CourseViewSet, CourseOutlineViewSet, CourseTeacherViewSet

router = DefaultRouter()
router.register(r'courses', CourseViewSet, basename='course')
router.register(r'outlines', CourseOutlineViewSet, basename='outline')
router.register(r'course-teachers', CourseTeacherViewSet, basename='course-teacher')

urlpatterns = [
    path('', include(router.urls)),
]
