from .models import Branch, Membership
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from uuid import UUID

def accessible_branches(user):
    # Even superusers require an explicit branch membership in the clinical API.
    return Branch.objects.filter(memberships__user=user).distinct()

def resolve_branch(request, *, write=False):
    raw = request.query_params.get("branch")
    try:
        branch_id = UUID(raw or "")
    except (ValueError, TypeError):
        raise ValidationError({"branch": "Provide a valid branch UUID."})
    membership = Membership.objects.filter(user=request.user, branch_id=branch_id).first()
    if membership is None:
        raise NotFound("Branch not found.")
    if write and membership.role not in {Membership.Role.ADMIN, Membership.Role.RECEPTIONIST}:
        raise PermissionDenied("This branch membership is read-only.")
    return membership.branch
