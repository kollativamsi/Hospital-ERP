from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Organization, Hospital, Branch, Membership, Department, Practitioner

class MasterDataTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="admin-demo")
        self.reception = get_user_model().objects.create_user(username="reception-demo")
        org = Organization.objects.create(name="Demo")
        hospital = Hospital.objects.create(organization=org, name="Demo Hospital")
        self.branch = Branch.objects.create(hospital=hospital, name="East")
        self.other = Branch.objects.create(hospital=hospital, name="West")
        Membership.objects.create(user=self.user, branch=self.branch, role="admin")
        Membership.objects.create(user=self.reception, branch=self.branch, role="receptionist")
        self.department = Department.objects.create(branch=self.branch, code="GEN", name="General")
        self.hidden = Department.objects.create(branch=self.other, code="GEN", name="Hidden")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
    def endpoint(self, module, record=None, branch=None):
        return f"/api/v1/{module}/" + (f"{record}/" if record else "") + f"?branch={branch or self.branch.id}"
    def payload(self, dep=None):
        return {"full_name":"Demo Practitioner","registration_number":"DEMO-001","department":str(dep or self.department.id),"specialty":"General"}
    def test_department_list_scoped(self):
        data = self.client.get(self.endpoint("departments")).json()
        self.assertEqual(len(data),1)
        self.assertEqual(data[0]["name"],"General")
    def test_department_create_and_duplicate(self):
        url = self.endpoint("departments")
        self.assertEqual(self.client.post(url,{"name":"Lab","code":"lab"}).status_code,201)
        self.assertEqual(self.client.post(url,{"name":"Duplicate","code":"LAB"}).status_code,400)
    def test_cross_branch_department_rejected(self):
        self.assertEqual(self.client.get(self.endpoint("departments",self.hidden.id)).status_code,404)
        self.assertEqual(self.client.post(self.endpoint("practitioners"),self.payload(self.hidden.id)).status_code,400)
    def test_practitioner_create_edit(self):
        res = self.client.post(self.endpoint("practitioners"),self.payload())
        self.assertEqual(res.status_code,201)
        self.assertEqual(self.client.patch(self.endpoint("practitioners",res.json()["id"]),{"active":False}).status_code,200)
        self.assertFalse(Practitioner.objects.get(id=res.json()["id"]).active)
        self.assertEqual(self.client.patch(self.endpoint("practitioners",res.json()["id"]),{"department":str(self.hidden.id)}).status_code,400)
    def test_reception_cannot_write(self):
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.client.get(self.endpoint("departments")).status_code,200)
        self.assertEqual(self.client.post(self.endpoint("departments"),{"name":"Lab","code":"LAB"}).status_code,403)
        self.assertEqual(self.client.post(self.endpoint("practitioners"),self.payload()).status_code,403)
    def test_other_branch_inaccessible(self):
        self.assertEqual(self.client.get(self.endpoint("departments",branch=self.other.id)).status_code,404)
    def test_delete_not_available(self):
        self.assertEqual(self.client.delete(self.endpoint("departments",self.department.id)).status_code,405)
