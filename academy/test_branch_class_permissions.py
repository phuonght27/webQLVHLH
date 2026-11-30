import json

from django.test import TestCase

from . import tests as legacy_tests
from .models import Account, Branch, Classroom, Schedule


class BranchClassPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        legacy_tests.WorkflowTests.setUpTestData.__func__(cls)
        cls.replacement = Account.objects.create(
            email="replacement-manager@example.com",
            full_name="Nguyễn Minh An",
            role="QLLH",
            branch=cls.admin.branch,
            is_active=True,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def patch(self, payload):
        return self.client.patch(
            f"/api/classes/{self.classroom.pk}/",
            json.dumps(payload),
            content_type="application/json",
        )

    def test_branch_manager_cannot_create_classes_or_schedules(self):
        for kind, model in [("classes", Classroom), ("schedules", Schedule)]:
            with self.subTest(kind=kind):
                count = model.objects.count()
                listing = self.client.get(f"/api/{kind}/").json()
                self.assertFalse(listing["can_create"])
                self.assertTrue(listing["can_write"])
                self.assertEqual(self.client.get(f"/api/{kind}/?form=1").status_code, 403)
                for method in [self.client.post, self.client.patch]:
                    self.assertEqual(
                        method(f"/api/{kind}/", "{}", content_type="application/json").status_code,
                        403,
                    )
                self.assertEqual(model.objects.count(), count)

    def test_class_edit_form_contains_only_manager(self):
        response = self.client.get(f"/api/classes/{self.classroom.pk}/?form=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([f["name"] for f in response.json()["fields"]], ["manager"])

    def test_can_change_manager_without_changing_other_class_data(self):
        before = Classroom.objects.values().get(pk=self.classroom.pk)
        response = self.patch({"manager": self.replacement.pk})
        self.assertEqual(response.status_code, 200, response.content)
        after = Classroom.objects.values().get(pk=self.classroom.pk)
        self.assertEqual(after["manager_id"], self.replacement.pk)
        for field in before.keys() - {"manager_id", "updated_at"}:
            self.assertEqual(before[field], after[field], field)

    def test_cannot_change_teacher_or_other_fields_even_with_valid_manager(self):
        for payload in [
            {"teacher": self.other.pk},
            {"manager": self.replacement.pk, "teacher": self.other.pk},
            {"manager": self.replacement.pk, "start_date": "2030-01-01"},
            {"manager": self.replacement.pk, "end_date": "2030-03-01"},
            {"manager": self.replacement.pk, "course": self.course.pk},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(self.patch(payload).status_code, 403)
                self.classroom.refresh_from_db()
                self.assertEqual(self.classroom.teacher_id, self.teacher.pk)
                self.assertEqual(self.classroom.manager_id, self.manager.pk)

    def test_manager_must_be_active_same_branch_class_manager(self):
        branch = Branch.objects.create(code="OTHER", name="Chi nhánh khác")
        outsider = Account.objects.create(
            email="outside-manager@example.com", full_name="Trần Minh An", role="QLLH", branch=branch
        )
        for candidate in [outsider, self.teacher]:
            self.assertEqual(self.patch({"manager": candidate.pk}).status_code, 400)
        self.replacement.is_active = False
        self.replacement.save(update_fields=["is_active"])
        self.assertEqual(self.patch({"manager": self.replacement.pk}).status_code, 400)

    def test_other_existing_form_permissions_are_preserved(self):
        self.assertTrue(self.client.get("/api/courses/").json()["can_create"])
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get("/api/classes/?form=1").status_code, 200)
        self.assertEqual(self.client.get("/api/schedules/?form=1").status_code, 200)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get("/api/classes/").status_code, 200)
        self.assertEqual(self.client.get("/api/classes/?form=1").status_code, 403)
