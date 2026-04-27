from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/users/', include('apps.users.urls')),
    path('api/students/', include('apps.students.urls')),
    path('api/teachers/', include('apps.teachers.urls')),
    path('api/courses/', include('apps.courses.urls')),
    path('api/schedules/', include('apps.schedules.urls')),
    path('api/selections/', include('apps.selections.urls')),
    path('api/grades/', include('apps.grades.urls')),
    path('api/attendances/', include('apps.attendances.urls')),
    path('api/evaluations/', include('apps.evaluations.urls')),
    path('api/reports/', include('apps.reports.urls')),
    path('api/backup/', include('apps.backup.urls')),
]
