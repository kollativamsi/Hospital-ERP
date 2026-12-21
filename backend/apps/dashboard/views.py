from rest_framework.decorators import api_view
from rest_framework.response import Response
from apps.organizations.access import resolve_branch
from apps.patients.models import Patient

@api_view(["GET"])
def summary(request):
    branch = resolve_branch(request)
    return Response({"branch": str(branch.id), "registered_patients": Patient.objects.filter(branch=branch).count(),
                     "appointments": None, "occupied_beds": None, "revenue": None})
