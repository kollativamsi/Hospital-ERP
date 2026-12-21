from rest_framework.decorators import api_view
from rest_framework.response import Response
from .access import accessible_branches

@api_view(["GET"])
def branches(request):
    return Response([{"id": str(b.id), "name": b.name, "city": b.city, "hospital": b.hospital.name}
                     for b in accessible_branches(request.user).select_related("hospital").order_by("name")])
