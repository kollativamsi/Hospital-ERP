from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, include
from rest_framework.routers import SimpleRouter
from apps.accounts import views as accounts
from apps.organizations.views import branches
from apps.patients.views import PatientViewSet
from apps.dashboard.views import summary

router = SimpleRouter()
router.register("patients", PatientViewSet, basename="patient")
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", lambda request: JsonResponse({"status": "ok"})),
    path("api/v1/auth/session/", accounts.session),
    path("api/v1/auth/login/", accounts.sign_in),
    path("api/v1/auth/logout/", accounts.sign_out),
    path("api/v1/branches/", branches),
    path("api/v1/dashboard/summary/", summary),
    path("api/v1/", include(router.urls)),
]
