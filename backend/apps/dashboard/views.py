from rest_framework.decorators import api_view
from rest_framework.response import Response
from apps.organizations.access import resolve_branch
from apps.patients.models import Patient
from apps.appointments.models import Appointment
from django.utils import timezone

@api_view(["GET"])
def summary(request):
    branch = resolve_branch(request)
    return Response({"branch": str(branch.id), "registered_patients": Patient.objects.filter(branch=branch).count(),
                     "appointments": Appointment.objects.filter(patient__branch=branch, slot__practitioner__department__branch=branch, slot__starts_at__date=timezone.localdate()).exclude(status="cancelled").count(), "occupied_beds": None, "revenue": None})
