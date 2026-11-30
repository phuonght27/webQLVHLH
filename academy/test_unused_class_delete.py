from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from . import tests as legacy_tests
from .models import Account, Audit, Classroom, Counter, Enrollment, Grade, RetakeRequest, Schedule


class UnusedClassHardDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        legacy_tests.WorkflowTests.setUpTestData.__func__(cls)
        cls.unused = Classroom.objects.create(
            course=cls.course, manager=cls.manager, teacher=cls.teacher,
            start_date=timezone.localdate() + timedelta(days=40),
            end_date=timezone.localdate() + timedelta(days=60),
        )

    def setUp(self):
        self.client.force_login(self.manager)

    def url(self, classroom=None, legacy=False):
        return f"/api/{'' if legacy else 'class-management/'}classes/{(classroom or self.unused).pk}/"

    def listed(self, classroom):
        rows = self.client.get('/api/class-management/classes/').json()['rows']
        return next(row for row in rows if row['id'] == classroom.pk)

    def test_empty_class_is_removed_physically_and_audited(self):
        pk, code = self.unused.pk, self.unused.code
        self.assertTrue(self.listed(self.unused)['can_hard_delete'])
        response = self.client.delete(self.url())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['hard_deleted'])
        self.assertFalse(Classroom.objects.filter(pk=pk).exists())
        event = Audit.objects.get(action='hard_delete', object_id=pk)
        self.assertEqual(event.actor_id, self.manager.pk)
        self.assertEqual(event.detail['class_code'], code)

    def test_roster_links_are_removed_but_student_and_other_accounts_are_unchanged(self):
        member = Enrollment.objects.create(classroom=self.unused, student=self.student)
        accounts = list(Account.objects.order_by('pk').values())
        self.assertTrue(self.listed(self.unused)['can_hard_delete'])
        response = self.client.delete(self.url(legacy=True))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Enrollment.objects.filter(pk=member.pk).exists())
        self.assertFalse(Classroom.objects.filter(pk=self.unused.pk).exists())
        self.assertEqual(list(Account.objects.order_by('pk').values()), accounts)
        self.assertTrue(Classroom.objects.filter(pk=self.classroom.pk).exists())
        self.assertTrue(Enrollment.objects.filter(pk=self.member.pk).exists())

    def test_any_existing_schedule_blocks_both_delete_routes(self):
        for legacy in [False, True]:
            with self.subTest(legacy=legacy):
                self.assertFalse(self.listed(self.classroom)['can_hard_delete'])
                response = self.client.delete(self.url(self.classroom, legacy))
                self.assertEqual(response.status_code, 400)
                self.classroom.refresh_from_db()
                self.assertIsNone(self.classroom.deleted_at)
                self.assertTrue(Schedule.objects.filter(pk=self.schedule.pk).exists())

    def test_stale_delete_button_cannot_delete_a_newly_scheduled_class(self):
        self.assertTrue(self.listed(self.unused)['can_hard_delete'])
        schedule = Schedule.objects.create(classroom=self.unused, shift=self.shift, room=self.room)
        self.assertFalse(self.listed(self.unused)['can_hard_delete'])
        self.assertEqual(self.client.delete(self.url()).status_code, 400)
        self.assertTrue(Classroom.objects.filter(pk=self.unused.pk).exists())
        self.assertTrue(Schedule.objects.filter(pk=schedule.pk).exists())

    def test_archived_or_soft_deleted_schedule_still_blocks_class_deletion(self):
        schedule = Schedule.objects.create(classroom=self.unused, shift=self.shift, room=self.room,
                                           archived_at=timezone.now(), deleted_at=timezone.now())
        self.assertFalse(self.listed(self.unused)['can_hard_delete'])
        self.assertEqual(self.client.delete(self.url()).status_code, 400)
        self.assertTrue(Schedule.objects.filter(pk=schedule.pk).exists())

    def test_grade_without_schedule_blocks_class_deletion_including_deleted_grade(self):
        member = Enrollment.objects.create(classroom=self.unused, student=self.student)
        grade = Grade.objects.create(enrollment=member, exam_type=self.exam, listening=6, reading=6,
                                     speaking=6, writing=6, exam_date=timezone.localdate(), deleted_at=timezone.now())
        self.assertFalse(self.listed(self.unused)['can_hard_delete'])
        self.assertEqual(self.client.delete(self.url()).status_code, 400)
        self.assertTrue(Grade.objects.filter(pk=grade.pk).exists())
        self.assertTrue(Enrollment.objects.filter(pk=member.pk).exists())

    def test_retake_request_without_schedule_blocks_class_deletion(self):
        member = Enrollment.objects.create(classroom=self.unused, student=self.student)
        request = RetakeRequest.objects.create(enrollment=member, reason='Dữ liệu học tập cần giữ lại')
        self.assertFalse(self.listed(self.unused)['can_hard_delete'])
        self.assertEqual(self.client.delete(self.url()).status_code, 400)
        self.assertTrue(RetakeRequest.objects.filter(pk=request.pk).exists())

    def test_other_class_manager_and_other_roles_cannot_hard_delete(self):
        outsider = Account.objects.create(email='other-manager@example.com', full_name='Nguyễn Minh An',
                                         role='QLLH', branch=self.manager.branch, must_change_password=False)
        self.client.force_login(outsider)
        self.assertEqual(self.client.delete(self.url()).status_code, 404)
        for user in [self.admin, self.teacher, self.student]:
            self.client.force_login(user)
            self.assertEqual(self.client.delete(self.url()).status_code, 403)
        self.assertTrue(Classroom.objects.filter(pk=self.unused.pk).exists())

    def test_hard_delete_does_not_reuse_class_code_or_reset_counter(self):
        code = self.unused.code
        counter_before = Counter.objects.get(prefix=self.course.symbol).value
        self.assertEqual(self.client.delete(self.url()).status_code, 200)
        self.assertEqual(Counter.objects.get(prefix=self.course.symbol).value, counter_before)
        another = Classroom.objects.create(course=self.course, manager=self.manager, teacher=self.teacher,
                                           start_date=self.unused.start_date, end_date=self.unused.end_date)
        self.assertNotEqual(another.code, code)
