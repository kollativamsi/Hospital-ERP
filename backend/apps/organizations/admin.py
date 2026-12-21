from django.contrib import admin
from .models import Organization, Hospital, Branch, Membership
admin.site.register([Organization, Hospital, Branch, Membership])
