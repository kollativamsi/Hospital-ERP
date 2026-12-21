from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from rest_framework.test import APIClient
from apps.organizations.models import Organization, Hospital, Branch, Membership
from .models import Patient

class BranchIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="reception", password="test-password-123")
        self.viewer = get_user_model().objects.create_user(username="viewer", password="test-password-123")
        org = Organization.objects.create(name="Synthetic organization")
        hospital = Hospital.objects.create(organization=org, name="Demo hospital")
        self.branch = Branch.objects.create(hospital=hospital, name="Main")
        other_org = Organization.objects.create(name="Unrelated organization")
        other_hospital = Hospital.objects.create(organization=other_org, name="Other")
        self.other = Branch.objects.create(hospital=other_hospital, name="Other")
        Membership.objects.create(user=self.user, branch=self.branch, role="receptionist")
        Membership.objects.create(user=self.viewer, branch=self.branch, role="viewer")
        self.patient = Patient.objects.create(branch=self.branch, uhid="DEMO-1", full_name="Demo One")
        self.hidden = Patient.objects.create(branch=self.other, uhid="DEMO-1", full_name="Hidden Demo")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
    def url(self, branch=None):
        return "/api/v1/patients/?branch=" + str(branch or self.branch.id)
    def test_list_scoped(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["full_name"], "Demo One")
    def test_other_branch_denied(self):
        self.assertEqual(self.client.get(self.url(self.other.id)).status_code, 404)
        self.assertEqual(self.client.post(self.url(self.other.id), {"uhid":"A","full_name":"A"}).status_code, 404)
    def test_hidden_record_denied(self):
        self.assertEqual(self.client.get(f"/api/v1/patients/{self.hidden.id}/?branch={self.branch.id}").status_code, 404)
    def test_creation_duplicate_and_scope(self):
        payload = {"uhid":"DEMO-2", "full_name":"Demo Two", "branch":str(self.other.id)}
        self.assertEqual(self.client.post(self.url(), payload).status_code, 201)
        self.assertTrue(Patient.objects.filter(branch=self.branch,uhid="DEMO-2").exists())
        self.assertEqual(self.client.post(self.url(), payload).status_code, 400)
    def test_viewer_read_only(self):
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get(self.url()).status_code, 200)
        self.assertEqual(self.client.post(self.url(), {"uhid":"X","full_name":"X"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/v1/patients/{self.patient.id}/?branch={self.branch.id}", {"full_name":"Modified"}).status_code, 403)
    def test_delete_not_exposed(self):
        self.assertEqual(self.client.delete(f"/api/v1/patients/{self.patient.id}/?branch={self.branch.id}").status_code, 405)
    def test_unauthenticated_denied(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
    def test_summary_scoped(self):
        response = self.client.get(f"/api/v1/dashboard/summary/?branch={self.branch.id}")
        self.assertEqual(response.json()["registered_patients"], 1)
        self.assertIsNone(response.json()["revenue"])
    def test_branch_memberships(self):
        self.assertEqual([x["id"] for x in self.client.get("/api/v1/branches/").json()], [str(self.branch.id)])
    def test_login_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/v1/auth/login/", {"username":"reception","password":"test-password-123"}, content_type="application/json").status_code, 403)
        client.get("/api/v1/auth/session/")
        token = client.cookies["csrftoken"].value
        result = client.post("/api/v1/auth/login/", {"username":"reception","password":"test-password-123"}, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(client.get("/api/v1/auth/session/").json()["authenticated"])
