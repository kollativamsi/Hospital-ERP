from django.contrib import admin
from .models import ClinicalAssignment
# Clinical records are deliberately not registered for generic editing.
admin.site.register(ClinicalAssignment)
