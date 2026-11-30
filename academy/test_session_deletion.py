import json
from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from . import tests as legacy_tests
from .models import Account, Allocation, Session
from .services import sync_schedule


class SessionDeletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        legacy_tests.WorkflowTests.setUpTestData.__func__(cls)

    def setUp(self):
        self.client.force_login(self.manager)
        self.empty = Session.objects.filter(schedule=self.schedule,
            date__gt=timezone.localdate()).first()

    def delete(self, session):
        return self.client.delete(f"/api/class-management/sessions/{session.pk}/")

    def test_empty_session_is_deleted_without_changing_other_sessions_or_learning_data(self):
        before = list(Session.objects.exclude(pk=self.empty.pk).order_by("pk").values())
        response = self.delete(self.empty)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["hard_deleted"])
        self.assertFalse(Session.objects.filter(pk=self.empty.pk).exists())
        self.assertEqual(list(Session.objects.order_by("pk").values()), before)
        self.assertTrue(Allocation.objects.filter(pk=self.allocation.pk).exists())
        self.assertEqual(self.delete(self.empty).status_code, 404)

    def test_referenced_session_is_not_deletable_even_when_allocation_is_soft_deleted(self):
        for deleted_at in [None, timezone.now()]:
            self.allocation.deleted_at = deleted_at
            self.allocation.save(update_fields=["deleted_at"])
            response = self.delete(self.allocation.session)
            self.assertEqual(response.status_code, 400, response.content)
            self.assertTrue(Session.objects.filter(pk=self.allocation.session_id).exists())
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.excluded_dates, [])

    def test_list_flags_reflect_actual_related_data(self):
        response = self.client.get("/api/class-management/schedules/")
        self.assertEqual(response.status_code, 200)
        rows = {row["id"]: row for row in response.json()["rows"]}
        self.assertTrue(rows[self.empty.pk]["can_delete"])
        self.assertFalse(rows[self.allocation.session_id]["can_delete"])

    def test_data_added_after_listing_is_checked_again_at_delete_time(self):
        self.assertTrue(next(row for row in self.client.get(
            "/api/class-management/schedules/").json()["rows"] if row["id"] == self.empty.pk)["can_delete"])
        self.allocation.session = self.empty
        self.allocation.save(update_fields=["session"])
        self.assertEqual(self.delete(self.empty).status_code, 400)
        self.assertTrue(Session.objects.filter(pk=self.empty.pk).exists())

    def test_other_roles_and_other_managers_cannot_delete(self):
        for user in [self.admin, self.teacher, self.student]:
            self.client.force_login(user)
            self.assertEqual(self.delete(self.empty).status_code, 403)
        other = Account.objects.create(email="other-session-manager@example.com", role="QLLH",
            full_name="Quản Lý Khác", gender="Nam", phone="0901234567", address="Hà Nội",
            must_change_password=False)
        self.client.force_login(other)
        self.assertEqual(self.delete(self.empty).status_code, 404)
        self.assertTrue(Session.objects.filter(pk=self.empty.pk).exists())

    def test_deleted_date_is_not_regenerated_by_schedule_edit_or_restore(self):
        self.assertEqual(self.delete(self.empty).status_code, 200)
        response = self.client.patch(f"/api/class-management/schedules/{self.schedule.pk}/",
            json.dumps({"room": self.room.pk, "days": list(range(2, 9))}),
            content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Session.objects.filter(schedule=self.schedule, date=self.empty.date).exists())
        self.schedule.refresh_from_db()
        sync_schedule(self.schedule, list(range(2, 9)))
        self.assertFalse(Session.objects.filter(schedule=self.schedule, date=self.empty.date).exists())

    def test_unauthenticated_request_is_rejected(self):
        self.client.logout()
        self.assertEqual(self.delete(self.empty).status_code, 401)

    def session_start(self):
        return timezone.make_aware(datetime.combine(self.empty.date, self.empty.shift.start))

    def test_empty_session_can_be_deleted_one_second_before_start(self):
        with patch("django.utils.timezone.now", return_value=self.session_start() - timedelta(seconds=1)):
            self.assertEqual(self.delete(self.empty).status_code, 200)
        self.assertFalse(Session.objects.filter(pk=self.empty.pk).exists())

    def test_empty_session_cannot_be_deleted_at_start_during_or_after_class(self):
        for elapsed in [timedelta(), timedelta(hours=1), timedelta(hours=2), timedelta(days=1)]:
            with self.subTest(elapsed=elapsed), patch("django.utils.timezone.now", return_value=self.session_start() + elapsed):
                rows = self.client.get("/api/class-management/schedules/").json()["rows"]
                self.assertFalse(next(row for row in rows if row["id"] == self.empty.pk)["can_delete"])
                response = self.delete(self.empty)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("chưa đến giờ bắt đầu", response.json()["error"][0])
            self.assertTrue(Session.objects.filter(pk=self.empty.pk).exists())
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.excluded_dates, [])

    def test_start_time_is_checked_again_if_session_begins_after_listing(self):
        with patch("django.utils.timezone.now", return_value=self.session_start() - timedelta(seconds=1)):
            rows = self.client.get("/api/class-management/schedules/").json()["rows"]
            self.assertTrue(next(row for row in rows if row["id"] == self.empty.pk)["can_delete"])
        with patch("django.utils.timezone.now", return_value=self.session_start()):
            self.assertEqual(self.delete(self.empty).status_code, 400)
        self.assertTrue(Session.objects.filter(pk=self.empty.pk).exists())
