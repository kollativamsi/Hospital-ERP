from rest_framework.decorators import api_view
from rest_framework.response import Response
from .access import accessible_branches

@api_view(["GET"])
def branches(request):
    return Response([{"id": str(b.id), "name": b.name, "city": b.city, "hospital": b.hospital.name}
                     for b in accessible_branches(request.user).select_related("hospital").order_by("name")])

from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from .models import Department, Practitioner, Membership
from .access import resolve_branch

class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code", "active"]
        read_only_fields = ["id"]

    def validate_code(self, value):
        return value.strip().upper()

class PractitionerSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.none())
    class Meta:
        model = Practitioner
        fields = ["id", "full_name", "registration_number", "specialty", "department", "department_name", "active"]
        read_only_fields = ["id", "department_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            branch = resolve_branch(request)
            self.fields["department"].queryset = Department.objects.filter(branch=branch)

class MasterViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                    mixins.UpdateModelMixin, viewsets.GenericViewSet):
    def branch(self):
        branch = resolve_branch(self.request)
        if self.action in {"create", "update", "partial_update"}:
            # Only branch administrators manage operational master data.
            if not Membership.objects.filter(user=self.request.user, branch=branch, role=Membership.Role.ADMIN).exists():
                raise PermissionDenied("Only branch administrators can edit master data.")
        return branch

    def perform_update(self, serializer):
        self.branch()
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise serializers.ValidationError({"detail": "A record with this identifier already exists."})

class DepartmentViewSet(MasterViewSet):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(branch=self.branch())

    def perform_create(self, serializer):
        branch = self.branch()
        try:
            with transaction.atomic():
                serializer.save(branch=branch)
        except IntegrityError:
            raise serializers.ValidationError({"code": "Department code already exists in this branch."})

class PractitionerViewSet(MasterViewSet):
    serializer_class = PractitionerSerializer

    def get_queryset(self):
        return Practitioner.objects.filter(department__branch=self.branch()).select_related("department")

    def perform_create(self, serializer):
        self.branch()
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise serializers.ValidationError({"registration_number": "This registration already exists in the department."})
