from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, include
from rest_framework.routers import SimpleRouter
from apps.accounts import views as accounts
from apps.organizations.views import branches, DepartmentViewSet, PractitionerViewSet
from apps.patients.views import PatientViewSet
from apps.dashboard.views import summary
from apps.appointments.views import SlotViewSet, AppointmentViewSet
from apps.clinical.views import EncounterViewSet
from apps.inpatient.views import WardViewSet, RoomViewSet, BedViewSet, AdmissionViewSet
from apps.pharmacy.views import MedicineViewSet, BatchViewSet, MovementViewSet, OrderViewSet
from apps.laboratory.views import LabTestViewSet, LabRequestViewSet

router = SimpleRouter()
router.register("patients", PatientViewSet, basename="patient")
router.register("departments", DepartmentViewSet, basename="department")
router.register("practitioners", PractitionerViewSet, basename="practitioner")
router.register("availability", SlotViewSet, basename="availability")
router.register("appointments", AppointmentViewSet, basename="appointment")
router.register("encounters", EncounterViewSet, basename="encounter")
router.register("wards", WardViewSet, basename="ward")
router.register("rooms", RoomViewSet, basename="room")
router.register("beds", BedViewSet, basename="bed")
router.register("admissions", AdmissionViewSet, basename="admission")
router.register("medicines", MedicineViewSet, basename="medicine")
router.register("medicine-batches", BatchViewSet, basename="medicine-batch")
router.register("stock-movements", MovementViewSet, basename="stock-movement")
router.register("pharmacy-orders", OrderViewSet, basename="pharmacy-order")
router.register("lab-tests", LabTestViewSet, basename="lab-test")
router.register("lab-requests", LabRequestViewSet, basename="lab-request")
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

# Serve the checked-in browser build only for local development.
# Production deployments must serve built assets through their trusted web server.
from django.conf import settings
from django.http import FileResponse, Http404
from django.views.static import serve

if settings.DEBUG:
    preview_root = settings.BASE_DIR.parent / "preview"
    def development_preview(request):
        index = preview_root / "index.html"
        if not index.is_file():
            raise Http404("Build the frontend preview first.")
        return FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    urlpatterns += [
        path("", development_preview),
        path("assets/<path:path>", serve, {"document_root": preview_root / "assets"}),
    ]
