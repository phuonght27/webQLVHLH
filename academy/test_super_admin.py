import json
import tempfile
import shutil
import io
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from django.test import TestCase, override_settings, Client
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import FileSystemStorage
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from . import tests as fixtures
from .models import *
from .super_admin import RESOURCES

class SuperAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.WorkflowTests.setUpTestData.__func__(cls)
        cls.sa=Account.objects.create_user(username='SA001',email='sa@example.com',password='StrongTest!5291',full_name='Nguyễn Minh Quân',role='SA',is_superuser=True,is_staff=True,must_change_password=False,gender='Nam',phone='0901234567',address='Hà Nội')
        cls.branch=Branch.objects.create(code='CN002',name='Chi nhánh Hai')
        cls.other_teacher=Account.objects.create_user(username='GV999',email='gv2@example.com',role='GV',branch=cls.branch,full_name='Giáo Viên Hai',must_change_password=False,gender='Nam',phone='0901234567',address='Hà Nội')
        cls.other_manager=Account.objects.create_user(username='QLLH999',email='ql2@example.com',role='QLLH',branch=cls.branch,full_name='Quản Lý Hai',must_change_password=False,gender='Nam',phone='0901234567',address='Hà Nội')
        cls.other_class=Classroom.objects.create(branch=cls.branch,course=cls.course,teacher=cls.other_teacher,manager=cls.other_manager,start_date=cls.classroom.start_date,end_date=cls.classroom.end_date)
    def setUp(self):
        self.root=Path(tempfile.mkdtemp());self.addCleanup(lambda:shutil.rmtree(self.root,ignore_errors=True))
        o=override_settings(MEDIA_ROOT=self.root/'uploads');o.enable();self.addCleanup(o.disable)
        p=patch.object(SubmissionUpdate._meta.get_field('evidence'),'storage',FileSystemStorage(location=self.root/'evidence'));p.start();self.addCleanup(p.stop)
        self.client.force_login(self.sa)
    def post(self,path,values,method='post'):
        return getattr(self.client,method)('/api/super-admin/'+path,json.dumps(values),content_type='application/json')

    def test_admin_can_sign_in_with_legacy_password_change_flag(self):
        self.sa.must_change_password = True
        self.sa.save(update_fields=["must_change_password"])
        self.client.logout()
        result = self.client.post("/api/auth/login/", {
            "email": self.sa.email, "password": "StrongTest!5291",
        }, content_type="application/json")
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["user"]["must_change_password"])
        self.assertFalse(self.client.get("/api/auth/session/").json()["user"]["must_change_password"])
        self.assertEqual(self.client.get("/api/overview/").json()["classes"], 2)

    def test_home_summary_keeps_totals_and_schedule_without_row_by_row_queries(self):
        full = self.client.get("/api/overview/").json()
        self.assertIn("grades", full)
        self.assertIn("comments", full)
        self.assertGreater(len(full["upcoming"]), 1)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/overview/?summary=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            key: full[key] for key in ("classes", "students", "assignments", "submitted", "upcoming")
        })
        self.assertLessEqual(len(queries), 7)

    def test_branch_filter_loads_without_counting_other_admin_resources(self):
        full = self.client.get("/api/super-admin/overview/").json()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/super-admin/overview/?branches_only=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"branches": full["branches"]})
        self.assertLessEqual(len(queries), 3)

    def test_shared_class_list_and_change_history_have_system_scope(self):
        path = f"/api/class-management/classes/{self.other_class.pk}/"
        rows = self.client.get("/api/class-management/classes/").json()["rows"]
        self.assertEqual({row["id"] for row in rows}, {self.classroom.pk, self.other_class.pk})
        manager = Account.objects.create(
            email="manager-other@example.com", role="QLLH", branch=self.branch,
            full_name="Quản Lý Mới",
        )
        teacher = Account.objects.create(
            email="teacher-other@example.com", role="GV", branch=self.branch,
            full_name="Giáo Viên Mới",
        )
        change = {"manager": manager.pk, "teacher": teacher.pk}
        self.assertEqual(self.client.patch(path, change, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.patch(path, {
            **change, "teacher": self.teacher.pk, "reason": "Đổi phân công",
        }, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.patch(path, {
            **change, "reason": "Đổi phân công",
        }, content_type="application/json").status_code, 200)
        self.other_class.refresh_from_db()
        self.assertEqual((self.other_class.manager, self.other_class.teacher), (manager, teacher))
        entry = self.client.get("/api/super-admin/logs/?resource=classes").json()["rows"][0]
        self.assertEqual(entry["detail"]["reason"], "Đổi phân công")
        self.assertEqual(entry["detail"]["before"]["QLLH phụ trách"], str(self.other_manager))
        self.assertEqual(entry["detail"]["after"]["Giáo viên phụ trách"], str(teacher))
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/api/super-admin/logs/?resource=classes").status_code, 403)

    def test_replacing_student_keeps_old_learning_records_and_logs_both_students(self):
        sub = Submission.objects.create(allocation=self.allocation, enrollment=self.member,
                                        submitted_at=timezone.now())
        path = f"/api/class-management/enrollments/{self.member.pk}/"
        change = {"_action": "replace", "student": self.stranger.pk, "reason": "Điều chỉnh danh sách"}
        self.assertEqual(self.client.patch(path, change, content_type="application/json").status_code, 200)
        self.member.refresh_from_db()
        self.assertIsNotNone(self.member.left_at)
        self.assertTrue(Submission.objects.filter(pk=sub.pk, enrollment=self.member).exists())
        self.assertTrue(Enrollment.objects.filter(classroom=self.classroom, student=self.stranger, left_at=None).exists())
        entry = self.client.get("/api/super-admin/logs/?resource=classes").json()["rows"][0]
        self.assertEqual(entry["action"], "replace")
        self.assertEqual(entry["detail"]["before"]["Học viên"], str(self.student))
        self.assertEqual(entry["detail"]["after"]["Học viên"], str(self.stranger))

    def test_class_deletion_uses_shared_protections_and_keeps_the_audit(self):
        path = f"/api/class-management/classes/{self.classroom.pk}/"
        self.assertEqual(self.client.delete(path, {"reason": "Lớp có lịch"}, content_type="application/json").status_code, 400)
        classroom_id = self.other_class.pk
        path = f"/api/class-management/classes/{classroom_id}/"
        self.assertEqual(self.client.delete(path, {"reason": "Lớp chưa sử dụng"}, content_type="application/json").status_code, 200)
        self.assertFalse(Classroom.objects.filter(pk=classroom_id).exists())
        entry = self.client.get("/api/super-admin/logs/?resource=classes").json()["rows"][0]
        self.assertEqual((entry["action"], entry["object_id"]), ("hard_delete", classroom_id))
        self.assertEqual(entry["detail"]["reason"], "Lớp chưa sử dụng")

    def test_shared_homework_creation_uses_teacher_and_system_admin_audit(self):
        values = {
            "title": "Bài tập toàn hệ thống", "description": "Hướng dẫn", "teacher": self.teacher.pk,
            "reason": "Giao bài cho lớp",
            "classes": [{"classroom": self.classroom.pk, "session": self.allocation.session_id,
                         "deadline": (timezone.now() + timedelta(days=3)).isoformat()}],
        }
        response = self.client.post("/api/homework/", {"payload": json.dumps(values)})
        self.assertEqual(response.status_code, 201, response.content)
        assignment = Assignment.objects.get(pk=response.json()["id"])
        self.assertEqual(assignment.teacher, self.teacher)
        entry = self.client.get("/api/super-admin/logs/?resource=assignments").json()["rows"][0]
        self.assertEqual(entry["detail"]["reason"], "Giao bài cho lớp")
        self.assertEqual(entry["actor"], str(self.sa))
        self.client.force_login(self.student)
        self.assertIn(assignment.pk, [row["assignment_id"] for row in self.client.get("/api/homework/").json()["rows"]])

    def test_bulk_grade_entry_requires_reason_and_audits_admin(self):
        values = {"enrollment": self.member.pk, "exam_type": self.exam.pk, "listening": "7",
                  "reading": "7", "speaking": "7", "writing": "7", "exam_date": str(timezone.localdate())}
        self.assertEqual(self.post("grades/bulk/", {"rows": [values]}).status_code, 400)
        self.assertFalse(Grade.objects.exists())
        response = self.post("grades/bulk/", {"rows": [values], "reason": "Nhập điểm"})
        self.assertEqual(response.status_code, 200, response.content)
        entry = self.client.get("/api/super-admin/logs/?resource=grades").json()["rows"][0]
        self.assertEqual(entry["detail"]["reason"], "Nhập điểm")
        self.assertEqual(entry["actor"], str(self.sa))
    def test_all_resources_and_schemas_available(self):
        for kind in RESOURCES:
            self.assertEqual(self.client.get('/api/super-admin/'+kind+'/').status_code,200,kind)
            if kind not in ['submissions','sessions']:
                result=self.client.get('/api/super-admin/'+kind+'/?form=1');self.assertEqual(result.status_code,200,(kind,result.content));self.assertIsInstance(result.json()['fields'],list)
    def test_roles_cannot_access_admin_or_raise_privilege(self):
        for user in [self.student,self.teacher,self.manager,self.admin]:
            self.client.force_login(user)
            for path in ['overview/','accounts/','configuration/','logs/']:
                self.assertEqual(self.client.get('/api/super-admin/'+path).status_code,403)
            self.assertEqual(self.post('backup/',{'reason':'test'}).status_code,403)
            self.assertEqual(self.post('accounts/',{'role':'SA','reason':'test'}).status_code,403)
        self.admin.is_superuser=True;self.admin.save();self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/api/super-admin/accounts/').status_code,403)
        fields=self.client.get('/api/accounts/?form=1').json()['fields']
        field=next(f for f in fields if f['name']=='role')
        self.assertNotIn('SA',str(field['choices']))
    def test_branch_isolation_and_admin_global_view(self):
        self.client.force_login(self.admin)
        ids=[r['id'] for r in self.client.get('/api/classes/').json()['rows']]
        self.assertIn(self.classroom.pk,ids);self.assertNotIn(self.other_class.pk,ids)
        self.assertEqual(self.client.get(f'/api/classes/{self.other_class.pk}/').status_code,404)
        self.assertNotIn(self.other_teacher.pk,[r['id'] for r in self.client.get('/api/accounts/').json()['rows']])
        self.client.force_login(self.sa)
        self.assertEqual(self.client.get('/api/super-admin/classes/?active=all').json()['total'],2)
        self.assertEqual(self.client.get(f'/api/super-admin/classes/?branch={self.branch.pk}').json()['total'],1)
    def test_create_account_password_is_hashed_and_role_sync(self):
        values={'email':'new@example.com','full_name':'Nguyễn Văn An','gender':'Nam','phone':'0901112223','address':'Hà Nội','role':'QLCN','branch':self.branch.pk,'password':'NewSecure!78925'}
        response=self.post('accounts/',values);self.assertEqual(response.status_code,201,response.content)
        user=Account.objects.get(pk=response.json()['id']);self.assertTrue(user.check_password(values['password']));self.assertTrue(user.must_change_password);self.assertFalse(user.is_superuser)
        self.assertNotIn(values['password'],str(self.client.get(f'/api/super-admin/accounts/{user.pk}/').json()))
        values.pop('password');values['role']='SA'
        self.assertEqual(self.post(f'accounts/{user.pk}/',values,'patch').status_code,400)
        values['reason']='Đổi vai trò quản trị'
        response=self.post(f'accounts/{user.pk}/',values,'patch');self.assertEqual(response.status_code,200,response.content)
        user.refresh_from_db();self.assertTrue(user.is_superuser);self.assertTrue(user.is_staff)
    def test_last_admin_protected_and_password_reset(self):
        result=self.post(f'accounts/{self.sa.pk}/',{'_action':'archive','reason':'Khóa'},'patch');self.assertEqual(result.status_code,400)
        self.sa.refresh_from_db();self.assertTrue(self.sa.is_active)
        response=self.post(f'accounts/{self.student.pk}/',{'_action':'password','password':'NewStrong!82934','reason':'Hỗ trợ'},'patch')
        self.assertEqual(response.status_code,200,response.content);self.student.refresh_from_db();self.assertTrue(self.student.check_password('NewStrong!82934'));self.assertTrue(self.student.must_change_password)
    def test_branch_model_validation_and_enrollment_links(self):
        response=self.post('classes/',{'branch':self.branch.pk,'course':self.course.pk,'teacher':self.teacher.pk,'manager':self.other_manager.pk,'start_date':str(self.classroom.start_date),'end_date':str(self.classroom.end_date),'reason':'test'})
        self.assertEqual(response.status_code,400,response.content)
        response=self.post('enrollments/',{'classroom':self.other_class.pk,'student':self.student.pk,'reason':'test'})
        self.assertEqual(response.status_code,400,response.content)
        detail=self.client.get(f'/api/super-admin/classes/{self.classroom.pk}/').json()
        self.assertTrue(any(l['kind']=='enrollments' for l in detail['links']))
    def test_assignments_flow_to_student_with_teacher_owner(self):
        response=self.post('assignments/',{'title':'Bài chung','description':'Hướng dẫn','teacher':self.teacher.pk,'reason':'Giao bài'})
        self.assertEqual(response.status_code,201,response.content);aid=response.json()['id']
        response=self.post('allocations/',{'assignment':aid,'classroom':self.classroom.pk,'session':self.allocation.session_id,'deadline':(timezone.now()+timedelta(days=5)).isoformat(),'reason':'Giao cho lớp'})
        self.assertEqual(response.status_code,201,response.content)
        self.assertEqual(Assignment.objects.get(pk=aid).teacher,self.teacher)
        self.client.force_login(self.student);self.assertTrue(any(r['assignment_id']==aid for r in self.client.get('/api/homework/').json()['rows']))
    def test_submission_drafts_private_and_no_impersonation(self):
        draft=Submission.objects.create(allocation=self.allocation,enrollment=self.member,content='Riêng tư')
        self.assertEqual(self.client.get(f'/api/super-admin/submissions/{draft.pk}/').status_code,404)
        self.assertEqual(self.post('submissions/',{'reason':'test'}).status_code,403)
        self.assertEqual(self.client.post(f'/api/homework/{self.allocation.pk}/submit/',{}).status_code,400)
        self.assertEqual(self.client.post(f'/api/progress/{self.allocation.pk}/{self.member.pk}/update/',{'reason':'test'}).status_code,403)
        self.assertIsNone(Submission.objects.get(pk=draft.pk).submitted_at)
    def test_status_preserves_time_and_seen_across_pages(self):
        submitted=timezone.now();sub=Submission.objects.create(allocation=self.allocation,enrollment=self.member,content='Work',submitted_at=submitted)
        result=self.post(f'submissions/{sub.pk}/',{'_action':'status','status':'invalid','reason':'Sai nội dung'},'patch');self.assertEqual(result.status_code,200,result.content)
        sub.refresh_from_db();self.assertTrue(sub.invalid);self.assertEqual(sub.submitted_at,submitted)
        self.client.force_login(self.student);self.assertEqual(self.client.get(f'/api/homework/{self.allocation.pk}/').json()['submission']['status'],'Không hợp lệ')
        self.client.force_login(self.sa);self.allocation.deadline=timezone.now()-timedelta(days=1);self.allocation.save()
        self.assertEqual(self.post(f'submissions/{sub.pk}/',{'_action':'status','status':'late','reason':'Xác nhận trễ'},'patch').status_code,200)
        sub.refresh_from_db();self.assertEqual(sub.status,'Nộp muộn')
    def test_comment_edit_keeps_original_author_and_logs_actor(self):
        sub=Submission.objects.create(allocation=self.allocation,enrollment=self.member,content='Work',submitted_at=timezone.now())
        comment=Comment.objects.create(submission=sub,author=self.teacher,content='Cũ')
        response=self.post(f'comments/{comment.pk}/',{'content':'Nội dung mới','reason':'Sửa sai'},'patch')
        self.assertEqual(response.status_code,200,response.content);comment.refresh_from_db();self.assertEqual(comment.author,self.teacher)
        log=Audit.objects.filter(entity=comment._meta.label,object_id=comment.pk).last();self.assertEqual(log.actor,self.sa);self.assertEqual(log.detail['before']['content'],'Cũ')
    def test_grade_history_and_student_summary_consistent(self):
        values={'enrollment':self.member.pk,'exam_type':self.exam.pk,'listening':'7','reading':'7','speaking':'7','writing':'7','exam_date':str(timezone.localdate()),'note':'','reason':'Nhập điểm'}
        result=self.post('grades/',values);self.assertEqual(result.status_code,201,result.content);gid=result.json()['id']
        values.update(listening='8',reason='Sửa kết quả')
        result=self.post(f'grades/{gid}/',values,'patch');self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(GradeHistory.objects.filter(grade_id=gid).count(),2)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get('/api/learning-data/').json()['grades'][0]['records'][0]['listening'],8)
    def test_requires_reason_and_rejects_out_of_range_grade(self):
        response=self.post('courses/',{'name':'New','symbol':'NEW','description':'Test'})
        self.assertEqual(response.status_code,400);self.assertFalse(Course.objects.filter(name='New').exists())
        response=self.post('grades/',{'enrollment':self.member.pk,'exam_type':self.exam.pk,'listening':'20','reading':'7','speaking':'7','writing':'7','exam_date':str(timezone.localdate()),'reason':'test'})
        self.assertEqual(response.status_code,400);self.assertFalse(Grade.objects.exists())
    def test_archive_restore_without_losing_history(self):
        for action in ['archive','restore']:
            response=self.post(f'classes/{self.classroom.pk}/',{'_action':action,'reason':'test'},'patch');self.assertEqual(response.status_code,200,response.content)
            self.assertTrue(Allocation.objects.filter(pk=self.allocation.pk).exists());self.assertTrue(Enrollment.objects.filter(pk=self.member.pk).exists())
        self.classroom.refresh_from_db();self.assertIsNone(self.classroom.archived_at)
        response=self.client.delete(f'/api/super-admin/classes/{self.classroom.pk}/');self.assertEqual(response.status_code,405)
    def test_configuration_is_shared_and_logged(self):
        response=self.post('configuration/',{'center_name':'Trung tâm ABC','support_email':'support@example.com','support_phone':'0901234567','announcement':'Thông báo chung','reason':'Đổi thông tin'})
        self.assertEqual(response.status_code,200,response.content)
        c=Client().get('/api/site-configuration/').json();self.assertEqual(c['center_name'],'Trung tâm ABC')
        self.assertTrue(Audit.objects.filter(action='sa_configure',actor=self.sa).exists())
    def test_backup_contains_data_files_checksums_and_no_runtime_secrets(self):
        file=Attachment.objects.create(assignment=self.assignment,file=SimpleUploadedFile('de.pdf',b'%PDF-1.4\nFile'),original_name='de.pdf',size=14)
        response=self.post('backup/',{'reason':'Sao lưu trước cập nhật'});self.assertEqual(response.status_code,200)
        content=b''.join(response.streaming_content);response.close()
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            names=z.namelist();self.assertIn('database.json',names);self.assertIn('uploads/'+file.file.name,names)
            self.assertNotIn('secret.key',names);self.assertIn('manifest.json',names)
            fixture=json.loads(z.read('database.json'));self.assertTrue(any(r['model']=='academy.account' for r in fixture));self.assertFalse(any(r['model']=='academy.otp' for r in fixture))
    def test_missing_file_backup_fails_instead_of_returning_partial_archive(self):
        Attachment.objects.create(assignment=self.assignment,file='missing.pdf',original_name='Missing',size=1)
        response=self.post('backup/',{'reason':'Test'});self.assertEqual(response.status_code,400,response.content)
    def test_review_records_admin_as_reviewer(self):
        req=RetakeRequest.objects.create(enrollment=self.member,reason='Xin học lại')
        result=self.post(f'retakes/{req.pk}/',{'_action':'review','status':'approved','reason':'Đồng ý hỗ trợ'},'patch')
        self.assertEqual(result.status_code,200,result.content);req.refresh_from_db();self.assertEqual(req.reviewer,self.sa);self.assertEqual(req.review_note,'Đồng ý hỗ trợ')
    def test_creates_schedule_with_sessions_and_keeps_ids(self):
        response=self.post('schedules/',{'classroom':self.other_class.pk,'shift':self.shift.pk,'room':self.room.pk,'days':['2'],'reason':'Lịch sai chi nhánh'})
        self.assertEqual(response.status_code,400)
        room=Room.objects.create(name='Phòng CN Hai',branch=self.branch)
        response=self.post('schedules/',{'classroom':self.other_class.pk,'shift':self.shift.pk,'room':room.pk,'days':['2','4'],'reason':'Xếp lịch'})
        self.assertEqual(response.status_code,201,response.content)
        self.assertTrue(Session.objects.filter(classroom=self.other_class).exists())

    def test_same_room_name_allowed_across_branches_only(self):
        room=Room(name=self.room.name,branch=self.branch);room.full_clean();room.save()
        duplicate=Room(name=self.room.name,branch=self.branch)
        with self.assertRaises(Exception):duplicate.full_clean()
    def test_multi_class_allocation_atomic(self):
        new=Assignment.objects.create(title='Giao đồng thời',teacher=self.teacher)
        payload={'reason':'Giao nhiều lớp','classes':[{'classroom':self.classroom.pk,'session':self.allocation.session_id,'deadline':(timezone.now()+timedelta(days=2)).isoformat()},{'classroom':self.other_class.pk,'session':self.allocation.session_id,'deadline':(timezone.now()+timedelta(days=3)).isoformat()}]}
        response=self.post(f'assignments/{new.pk}/allocate/',payload);self.assertEqual(response.status_code,400)
        self.assertFalse(Allocation.objects.filter(assignment=new).exists())
        payload['classes']=payload['classes'][:1]
        self.assertEqual(self.post(f'assignments/{new.pk}/allocate/',payload).status_code,201)
    def test_legacy_paths_cannot_bypass_admin_audit_or_student_privacy(self):
        for url in ['/api/assignments/','/api/bulk/allocations/']:
            self.assertEqual(self.client.post(url,'{}',content_type='application/json').status_code,403)
        draft=Submission.objects.create(allocation=self.allocation,enrollment=self.member,content='Draft')
        file=Attachment.objects.create(submission=draft,file=SimpleUploadedFile('draft.pdf',b'%PDF-1.4\nDraft'),original_name='draft.pdf',size=10)
        self.assertEqual(self.client.get(f'/api/files/{file.pk}/').status_code,403)
    def test_archive_comment_disappears_from_student_but_can_restore(self):
        sub=Submission.objects.create(allocation=self.allocation,enrollment=self.member,content='Work',submitted_at=timezone.now())
        comment=Comment.objects.create(submission=sub,author=self.teacher,content='Nhận xét')
        self.assertEqual(self.post(f'comments/{comment.pk}/',{'_action':'archive','reason':'Lưu trữ'},'patch').status_code,200)
        self.client.force_login(self.student)
        self.assertFalse(self.client.get(f'/api/homework/{self.allocation.pk}/').json()['submission']['comments'])
        self.client.force_login(self.sa)
        self.assertEqual(self.post(f'comments/{comment.pk}/',{'_action':'restore','reason':'Khôi phục'},'patch').status_code,200)
        self.client.force_login(self.student)
        self.assertEqual(len(self.client.get(f'/api/homework/{self.allocation.pk}/').json()['submission']['comments']),1)
    def test_csv_export_and_backup_locks(self):
        response=self.client.get('/api/super-admin/classes/?format=csv')
        self.assertEqual(response.status_code,200);self.assertIn(self.classroom.code,response.content.decode())
        import fcntl
        with override_settings(VAR_DIR=self.root):
            with (self.root/'backup-write.lock').open('a+') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                response=self.post('courses/',{'reason':'test'})
                self.assertEqual(response.status_code,409)
                fcntl.flock(lock,fcntl.LOCK_UN)
    def test_backup_database_round_trip(self):
        from django.contrib.auth.models import Group,Permission
        group=Group.objects.create(name='Nhóm thử');group.permissions.add(Permission.objects.first());self.sa.groups.add(group)
        expected=Classroom.objects.count()
        response=self.post('backup/',{'reason':'Kiểm tra khôi phục'})
        self.assertEqual(response.status_code,200)
        content=b''.join(response.streaming_content);response.close()
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            path=self.root/'restore.json';path.write_bytes(z.read('database.json'))
        call_command('flush',interactive=False,verbosity=0)
        call_command('loaddata',str(path),verbosity=0)
        self.assertEqual(Classroom.objects.count(),expected)
        restored=Account.objects.get(email='sa@example.com');self.assertTrue(restored.check_password('StrongTest!5291'));self.assertEqual(restored.groups.get().name,'Nhóm thử')

    def test_bootstrap_command_creates_new_admin_without_default_password(self):
        with patch('academy.management.commands.create_super_admin.getpass',side_effect=['UniqueStrong!58294','UniqueStrong!58294']):
            call_command('create_super_admin',email='admin-new@example.com',stdout=io.StringIO())
        obj=Account.objects.get(email='admin-new@example.com')
        self.assertEqual(obj.role,'SA');self.assertTrue(obj.is_superuser);self.assertTrue(obj.check_password('UniqueStrong!58294'));self.assertEqual(obj.full_name,'Nguyễn Minh Quân')
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):call_command('create_super_admin',email='admin-new@example.com',stdout=io.StringIO())
    def test_branch_manager_cannot_read_foreign_assignments_or_select_foreign_teacher(self):
        assignment=Assignment.objects.create(title='Bài CN Hai',teacher=self.other_teacher)
        self.client.force_login(self.admin)
        self.assertNotIn(assignment.pk,[row['id'] for row in self.client.get('/api/homework/').json()['rows']])
        self.client.force_login(self.manager)
        result=self.client.post('/api/class-management/classes/',json.dumps({'course':self.course.pk,'teacher':self.other_teacher.pk,'start_date':str(self.classroom.start_date),'end_date':str(self.classroom.end_date)}),content_type='application/json')
        self.assertEqual(result.status_code,400,result.content)

    def test_admin_can_read_archived_assignment_files_without_exposing_to_student(self):
        attachment=Attachment.objects.create(assignment=self.assignment,file=SimpleUploadedFile('archived.pdf',b'%PDF-1.4\nFile'),original_name='archived.pdf',size=14)
        self.assertEqual(self.post(f'assignments/{self.assignment.pk}/',{'_action':'archive','reason':'Giữ lịch sử'},'patch').status_code,200)
        response=self.client.get(f'/api/files/{attachment.pk}/');self.assertEqual(response.status_code,200);response.close()
        self.client.force_login(self.student);self.assertEqual(self.client.get(f'/api/files/{attachment.pk}/').status_code,404)
