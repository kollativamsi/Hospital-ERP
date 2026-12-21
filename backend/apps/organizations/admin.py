from django.contrib import admin
from .models import Organization, Hospital, Branch, Membership
admin.site.register([Organization, Hospital, Branch, Membership])

from .models import Department, Practitioner
admin.site.register([Department, Practitioner])
