from django.test import TestCase

from . import tests as legacy_tests
from .models import Account, Branch


class AccountSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        legacy_tests.WorkflowTests.setUpTestData.__func__(cls)
        def student(email, name, active=True, **extra):
            return Account.objects.create(email=email, full_name=name, role="HV",
                phone="0901234567", gender="Nữ", address="Hà Nội", is_active=active,
                must_change_password=False, **extra)
        cls.active_ha = student("enabled-ha@example.com", "Thu Hà", created_by=cls.manager)
        cls.inactive_ha = student("inactive-ha@example.com", "Nguyễn Thanh Hà", False,
            created_by=cls.manager)
        cls.address_match = student("address-only@example.com", "Trần Đức Việt", created_by=cls.manager)
        cls.outside_manager = student("outside-manager@example.com", "Hà Ngoài Phạm Vi")
        cls.other_branch = Branch.objects.create(code="SEARCH02", name="Chi nhánh khác")
        cls.outside_branch = student("outside-branch@example.com", "Hà Chi Nhánh Khác",
            created_by=cls.manager, branch=cls.other_branch)

    def results(self, user, **params):
        self.client.force_login(user)
        response = self.client.get("/api/accounts/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_name_search_does_not_match_address_and_keeps_both_account_states(self):
        result = self.results(self.manager, q="hà")
        self.assertEqual(result["total"], 2)
        self.assertEqual({row["id"] for row in result["rows"]},
            {self.active_ha.pk, self.inactive_ha.pk})

    def test_combined_name_role_and_status_require_all_conditions(self):
        for status, expected in [("Active", self.active_ha), ("Inactive", self.inactive_ha)]:
            result = self.results(self.manager, q="  HÀ  ", status=status, filter_role="HV")
            self.assertEqual(result["total"], 1)
            self.assertEqual([row["id"] for row in result["rows"]], [expected.pk])
        self.assertEqual(self.results(self.manager, q="không tồn tại", status="Inactive")["total"], 0)

    def test_branch_manager_sees_only_authorized_branch_roles(self):
        for status, expected in [("Active", {self.active_ha.pk, self.outside_manager.pk}),
                ("Inactive", {self.inactive_ha.pk})]:
            result = self.results(self.admin, q="hà", status=status, filter_role="HV")
            self.assertEqual({row["id"] for row in result["rows"]}, expected)
        self.assertEqual(self.results(self.admin, q="hà", filter_role="GV")["total"], 0)

    def test_empty_name_keeps_status_filter(self):
        result = self.results(self.manager, q="", status="Inactive")
        self.assertEqual([row["id"] for row in result["rows"]], [self.inactive_ha.pk])

    def test_search_supports_account_code_email_and_phone_with_status(self):
        self.active_ha.phone = "0987654312"
        self.active_ha.save(update_fields=["phone"])
        for value in [self.active_ha.username, self.active_ha.email.upper(), self.active_ha.phone]:
            result = self.results(self.manager, q=value, status="Active")
            self.assertEqual([row["id"] for row in result["rows"]], [self.active_ha.pk])
            self.assertEqual(self.results(self.manager, q=value, status="Inactive")["total"], 0)
        self.assertEqual(self.results(self.manager, q="Học viên")["total"], 0)

    def test_pagination_applies_after_search_and_status(self):
        more = [Account.objects.create(email=f"page-{i}@example.com", full_name=f"Hà {i}",
            role="HV", phone="0901234567", gender="Nữ", address="Hà Nội",
            is_active=False, created_by=self.manager) for i in range(12)]
        page1 = self.results(self.manager, q="hà", status="Inactive", page=1)
        page2 = self.results(self.manager, q="hà", status="Inactive", page=2)
        self.assertEqual(page1["total"], 13)
        self.assertEqual(len(page1["rows"]), 10)
        self.assertEqual(len(page2["rows"]), 3)
        self.assertEqual({row["id"] for row in page1["rows"] + page2["rows"]},
            {self.inactive_ha.pk, *(user.pk for user in more)})
