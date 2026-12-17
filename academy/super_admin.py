"""Explicit, audited administration. Never impersonates a student or publishes drafts."""
import io
import csv
import json
import tempfile
import zipfile
import hashlib
from django.contrib.auth.models import Group
from pathlib import Path
from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core import serializers
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction, models
from django.http import JsonResponse, Http404, FileResponse, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .models import (Account, Branch, Course, Shift, Room, Classroom, Enrollment, Schedule, Session,
    Assignment, Allocation, Submission, Attachment, Comment, Grade, GradeHistory, RetakeRequest,
    RetakeCriterion, RetakeEvaluation, ExamType, Audit, SubmissionUpdate, SystemConfiguration)
from .views import api, guard, denied, data, audit, review, initial_password_reference
from .services import validate_active_parents, sync_schedule
from .admin_access import admin_change_reason, is_system_admin

RESOURCES = {
 'branches': (Branch,'Chi nhánh',['code','name','address']),
 'accounts': (Account,'Tài khoản',['email','full_name','gender','phone','address','role','branch']),
 'courses': (Course,'Khóa học',['name','symbol','description']),
 'shifts': (Shift,'Ca học',['name','start','end']),
 'rooms': (Room,'Phòng học',['name','branch']),
 'classes': (Classroom,'Lớp học',['branch','course','teacher','manager','start_date','end_date']),
 'enrollments': (Enrollment,'Thành viên lớp',['classroom','student']),
 'schedules': (Schedule,'Lịch học',['classroom','shift','room']),
 'sessions': (Session,'Buổi học',['date','room','cancelled']),
 'assignments': (Assignment,'Bài tập',['title','description']),
 'allocations': (Allocation,'Giao bài tập',['assignment','classroom','session','deadline']),
 'submissions': (Submission,'Bài nộp',[]),
 'comments': (Comment,'Nhận xét',['submission','content']),
 'grades': (Grade,'Điểm',['enrollment','exam_type','listening','reading','speaking','writing','exam_date','note']),
 'exam-types': (ExamType,'Loại kiểm tra',['name']),
 'criteria': (RetakeCriterion,'Tiêu chí học lại',['name','min_score','min_submission_rate']),
 'retakes': (RetakeRequest,'Yêu cầu học lại',['enrollment','reason']),
}

def require_admin(r):
    blocked=guard(r)
    return blocked if blocked is not None else (None if is_system_admin(r.user) else denied())

def snapshot(obj):
    result={}
    for field in obj._meta.fields:
        if field.name in ['password','last_login']: continue
        value=getattr(obj,field.attname)
        if isinstance(field,models.FileField): value=value.name
        result[field.name]=value
    return json.loads(json.dumps(result,cls=DjangoJSONEncoder))

def branch_of(obj):
    if hasattr(obj,'branch_id'): return obj.branch_id
    if isinstance(obj,(Schedule,Session,Enrollment,Allocation)): return obj.classroom.branch_id
    if isinstance(obj,(Grade,RetakeRequest,Submission)): return obj.enrollment.classroom.branch_id
    if isinstance(obj,Comment): return obj.submission.enrollment.classroom.branch_id
    if isinstance(obj,Assignment):
        return obj.teacher.branch_id
    return None

def active(obj):
    if hasattr(obj,'is_active'): return obj.is_active
    if isinstance(obj,Enrollment): return not (obj.left_at or obj.archived_at or obj.deleted_at)
    return not bool(getattr(obj,'archived_at',None) or getattr(obj,'deleted_at',None))

def queryset(model):
    qs=model.objects.all()
    if model==Submission: qs=qs.filter(submitted_at__isnull=False,deleted_at=None)
    if model==Comment: qs=qs.filter(submission__submitted_at__isnull=False)
    return qs

def get_object(kind,pk,lock=False):
    if kind not in RESOURCES: raise Http404
    qs=queryset(RESOURCES[kind][0])
    if lock: qs=qs.select_for_update()
    obj=qs.filter(pk=pk).first()
    if not obj: raise Http404
    return obj

def row(obj,kind):
    values=snapshot(obj)
    labels={}
    for name in RESOURCES[kind][2]:
        f=obj._meta.get_field(name)
        labels[name]=str(getattr(obj,name)) if isinstance(f,models.ForeignKey) else str(values.get(name) or '—')
    if isinstance(obj,Account): label=f'{obj.username} · {obj.full_name}'
    elif isinstance(obj,Session): label=str(obj)
    elif isinstance(obj,Room): label=obj.name
    else: label=str(obj)
    result={'id':obj.pk,'label':label,'values':values,'labels':labels,'active':active(obj),'branch_id':branch_of(obj)}
    if isinstance(obj,(Classroom,Submission,RetakeRequest)): result['status']=obj.get_status_display() if isinstance(obj,RetakeRequest) else obj.status
    if isinstance(obj,Grade): result['overall']=str(obj.overall)
    return result

def editor(kind,obj=None,payload=None):
    model,_,fields=RESOURCES[kind]
    fields=list(fields)
    if obj and kind in ['allocations','comments','grades','enrollments','schedules','retakes','classes']:
        fixed={'allocations':['assignment','classroom','session'],'comments':['submission'],'grades':['enrollment','exam_type'],'enrollments':['classroom','student'],'schedules':['classroom'],'retakes':['enrollment'],'classes':['course']}
        fields=[f for f in fields if f not in fixed[kind]]
    form=forms.modelform_factory(model,fields=fields)(payload,instance=obj)
    if kind=='assignments':
        form.fields['teacher']=forms.ModelChoiceField(label='Giáo viên phụ trách',queryset=Account.objects.filter(role='GV',is_active=True),initial=obj.teacher_id if obj else None)
    if kind=='accounts' and obj is None: form.fields['password']=forms.CharField(label='Mật khẩu ban đầu',min_length=10,widget=forms.PasswordInput)
    if kind=='schedules': form.fields['days']=forms.MultipleChoiceField(label='Thứ học',choices=[(str(i),'Chủ nhật' if i==8 else f'Thứ {i}') for i in range(2,9)],initial=list(obj.weekdays.values_list('weekday',flat=True)) if obj else [])
    for name,field in form.fields.items():
        if isinstance(field,forms.ModelChoiceField):
            qs=field.queryset
            if hasattr(qs.model,'deleted_at'): qs=qs.filter(deleted_at=None,archived_at=None)
            if qs.model==Submission: qs=qs.filter(submitted_at__isnull=False)
            if name=='session':qs=qs.filter(cancelled=False,date__lte=timezone.localdate())
            if qs.model in [Room,Branch,ExamType,RetakeCriterion]: qs=qs.filter(is_active=True)
            field.queryset=qs
    if kind in ['accounts','classes','rooms']: form.fields['branch'].required=kind!='accounts'
    return form

def schema(form):
    fields=[]
    for name,f in form.fields.items():
        choices=[{'value':str(v),'label':str(l)} for v,l in f.choices if str(v)] if hasattr(f,'choices') else []
        if isinstance(f,forms.ModelChoiceField) and f.queryset.model == Room:
            choices=[{'value':str(room.pk),'label':f'{room.branch} · {room.name}'} for room in f.queryset.select_related('branch')]
        initial=form.initial.get(name,f.initial)
        if isinstance(initial,(timezone.datetime,)): initial=timezone.localtime(initial).strftime('%Y-%m-%dT%H:%M')
        field_type='select' if choices or isinstance(f,forms.ModelChoiceField) else 'checkbox' if isinstance(f,forms.BooleanField) else 'datetime-local' if isinstance(f,forms.DateTimeField) else 'date' if isinstance(f,forms.DateField) else 'time' if isinstance(f,forms.TimeField) else 'number' if isinstance(f,(forms.DecimalField,forms.IntegerField)) else 'password' if name=='password' else 'textarea' if isinstance(f.widget,forms.Textarea) else 'email' if isinstance(f,forms.EmailField) else 'text'
        fields.append({'name':name,'label':str(f.label),'type':field_type,'required':f.required,'choices':choices,'multiple':isinstance(f,forms.MultipleChoiceField),'value':initial if initial is not None else '', 'max_length':getattr(f,'max_length',None)})
    return fields

@api
@require_http_methods(['GET'])
def public_configuration(r):
    c=SystemConfiguration.objects.filter(pk=1).first()
    return JsonResponse({'center_name':c.center_name if c else 'The Toeic Lab','support_email':c.support_email if c else '', 'support_phone':c.support_phone if c else '', 'announcement':c.announcement if c else ''})

@api
@require_http_methods(['GET','POST'])
def configuration(r):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    obj,_=SystemConfiguration.objects.get_or_create(pk=1)
    if r.method=='POST':
        payload=data(r);reason=str(payload.get('reason','')).strip()
        if not reason:raise ValidationError('Vui lòng nhập lý do cập nhật.')
        form=forms.modelform_factory(SystemConfiguration,fields=['center_name','support_email','support_phone','announcement'])(payload,instance=obj)
        if not form.is_valid():raise ValidationError(form.errors)
        before=snapshot(SystemConfiguration.objects.get(pk=1))
        with transaction.atomic():
            form.save();audit(r.user,'sa_configure',obj,{'reason':reason,'before':before,'after':snapshot(obj)})
    return JsonResponse({'values':snapshot(obj)})

@api
@require_http_methods(['GET'])
def overview(r):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    branches=[{'id':b.pk,'name':str(b),'active':b.is_active} for b in Branch.objects.order_by('code')]
    if r.GET.get("branches_only") == "1":
        return JsonResponse({"branches": branches})
    return JsonResponse({'branches':branches,'resources':[{'key':k,'title':v[1],'count':queryset(v[0]).count()} for k,v in RESOURCES.items()]})

@api
@require_http_methods(['GET'])
def logs(r):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    qs=Audit.objects.select_related('actor').order_by('-pk')
    resource = r.GET.get("resource")
    if resource:
        if resource not in RESOURCES and resource != "summary":
            raise Http404
        related = {
            "classes": (Enrollment,),
            "schedules": (Session,),
            "assignments": (Allocation, Attachment),
            "submissions": (SubmissionUpdate,),
            "grades": (GradeHistory,),
        }
        history_models = (Grade, GradeHistory, Submission, SubmissionUpdate, Comment) if resource == "summary" else (
            RESOURCES[resource][0], *related.get(resource, ()),
        )
        entities = [model._meta.label_lower for model in history_models]
        qs = qs.annotate(entity_key=models.functions.Lower("entity")).filter(entity_key__in=entities)
        qs = qs.exclude(action__in=["sa_export", "sa_backup"])
    qs = qs.exclude(action="update_draft_files")
    if r.GET.get('q'): qs=qs.filter(action__icontains=r.GET['q']) | qs.filter(actor__full_name__icontains=r.GET['q'])
    page=max(1,int(r.GET.get('page',1)))
    return JsonResponse({'total':qs.count(),'rows':[{'id':a.pk,'actor':str(a.actor) if a.actor else 'Hệ thống','action':a.action,'entity':a.entity,'object_id':a.object_id,'detail':a.detail,'created_at':a.created_at.isoformat()} for a in qs[(page-1)*20:page*20]]})

@api
@require_http_methods(['GET','POST','PATCH'])
def records(r,kind,pk=None):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    if kind not in RESOURCES:raise Http404
    model,title,_=RESOURCES[kind]
    obj=get_object(kind,pk) if pk else None
    if r.method=='GET':
        if r.GET.get('form'):
            if kind in ['submissions','sessions'] and obj is None:return denied()
            return JsonResponse({'fields':schema(editor(kind,obj))})
        if obj:
            result=row(obj,kind);result['links']=related_links(obj);result['field_labels']={f.name:str(f.verbose_name) for f in obj._meta.fields}
            if kind in ['assignments','submissions']:
                files=Attachment.objects.filter(**({'assignment':obj} if kind=='assignments' else {'submission':obj}))
                result['files']=[{'id':f.pk,'name':f.original_name,'size':f.size} for f in files]
            if isinstance(obj,Grade):result['history']=[{'actor':str(h.author),'before':h.before,'after':h.after,'created_at':h.created_at.isoformat()} for h in GradeHistory.objects.filter(grade=obj).select_related('author').order_by('-pk')]
            result['audit']=[{'actor':str(a.actor),'action':a.action,'detail':a.detail,'created_at':a.created_at.isoformat()} for a in Audit.objects.filter(entity=obj._meta.label,object_id=obj.pk).select_related('actor').order_by('-pk')[:30]]
            if kind == 'accounts':
                result.update(initial_password_reference(r.user, obj))
                return JsonResponse(result, headers={'Cache-Control': 'private, no-store'})
            return JsonResponse(result)
        items=[]
        for o in queryset(model).order_by('-pk'):
            item=row(o,kind)
            if r.GET.get('branch') and str(item['branch_id'])!=r.GET['branch']:continue
            if r.GET.get('active','1')=='1' and not item['active']:continue
            if r.GET.get('active')=='0' and item['active']:continue
            if r.GET.get('q') and r.GET['q'].casefold() not in (item['label']+' '+json.dumps(item['labels'],ensure_ascii=False)).casefold():continue
            if r.GET.get('relation') and r.GET.get('value') and str(item['values'].get(r.GET['relation']))!=r.GET['value']:continue
            items.append(item)
        if r.GET.get('format')=='csv':
            output=io.StringIO();writer=csv.writer(output)
            columns=RESOURCES[kind][2]
            writer.writerow(['ID','Nội dung']+[str(model._meta.get_field(f).verbose_name) for f in columns]+['Trạng thái'])
            def safe(value):
                value=str(value)
                return "'"+value if value.startswith(('=','+','-','@','\t','\r')) else value
            for item in items:writer.writerow([item['id'],safe(item['label'])]+[safe(item['labels'].get(f,'')) for f in columns]+[safe(item.get('status','Đang hoạt động' if item['active'] else 'Đã lưu trữ'))])
            response=HttpResponse('\ufeff'+output.getvalue(),content_type='text/csv; charset=utf-8');response['Content-Disposition']=f'attachment; filename="{kind}.csv"';response['Cache-Control']='private, no-store';audit(r.user,'sa_export',r.user,{'resource':kind,'count':len(items)});return response
        page=max(1,int(r.GET.get('page',1)))
        return JsonResponse({'title':title,'columns':[{'name':f,'label':str(model._meta.get_field(f).verbose_name)} for f in RESOURCES[kind][2]],'rows':items[(page-1)*10:page*10],'total':len(items),'can_create':kind not in ['submissions','sessions']})
    payload=data(r)
    action=payload.get('_action','save')
    creating_account = kind == "accounts" and not pk and r.method == "POST" and action == "save"
    reason = "" if creating_account else admin_change_reason(payload)
    if kind=='retakes' and action=='review':
        # Existing review records the actual reviewer and criterion snapshots.
        payload['note']=reason
        r._body=json.dumps(payload).encode()
        original_method=r.method
        r.method='POST'
        try:return review(r,pk)
        finally:r.method=original_method
    with transaction.atomic():
        if obj:obj=get_object(kind,pk,lock=True)
        before=snapshot(obj) if obj else {}
        if kind=='accounts':
            list(Account.objects.select_for_update().filter(role='SA').values_list('pk',flat=True))
        if action in ['archive','restore']:
            if not obj or kind=='submissions':return denied()
            restore=action=='restore'
            if restore:validate_active_parents(obj)
            if isinstance(obj,Account):
                protect_account(obj,{'role':obj.role,'branch':obj.branch,'is_active':restore})
                obj.is_active=restore
            elif hasattr(obj,'is_active'):obj.is_active=restore
            elif isinstance(obj,Enrollment):
                obj.left_at=None if restore else timezone.now()
                if restore:
                    validate_active_parents(obj);obj.deleted_at=None;obj.archived_at=None
            elif hasattr(obj,'archived_at'):
                obj.archived_at=None if restore else timezone.now()
                if hasattr(obj,'deleted_at'):
                    if restore:obj.deleted_at=None
                    elif isinstance(obj,(Assignment,Allocation,Comment,Grade,RetakeRequest)):obj.deleted_at=timezone.now()
            else:raise ValidationError('Danh mục này không có lưu trữ; giữ lại để bảo toàn lịch sử.')
            obj.save()
        elif kind=='submissions' and action=='status':
            value=payload.get('status')
            if value not in ['valid','invalid','late']:raise ValidationError('Trạng thái không hợp lệ.')
            previous=obj.status
            if value=='late' and timezone.now()<=obj.allocation.deadline:raise ValidationError('Chưa qua hạn nộp, không ghi nhận Nộp muộn.')
            obj.invalid=value=='invalid'
            obj.late_override=value=='late'
            obj.save(update_fields=['invalid','late_override','updated_at'])
            SubmissionUpdate.objects.create(allocation=obj.allocation,enrollment=obj.enrollment,author=r.user,reason=reason[:500],previous_status=previous,next_status=obj.status)
        elif kind=='accounts' and action=='password':
            password=payload.get('password','');validate_password(password,obj)
            obj.set_password(password)
            obj.must_change_password = not is_system_admin(obj)
            obj.imported_initial_password = ""
            obj.save()
        elif action=='save':
            if kind=='submissions' or (not obj and kind=='sessions'):return denied()
            form=editor(kind,obj,payload)
            if not form.is_valid():raise ValidationError(form.errors)
            target=form.save(commit=False)
            if kind=='classes' and obj and target.branch_id!=before.get('branch') and (Enrollment.objects.filter(classroom=obj).exists() or Session.objects.filter(classroom=obj).exists()):raise ValidationError('Lớp đã có lịch sử; không chuyển chi nhánh làm sai dữ liệu liên quan.')
            if kind=='accounts':
                protect_account(target,{**form.cleaned_data,'is_active':target.is_active},before)
                target.is_superuser=target.role=='SA';target.is_staff=target.role=='SA'
                if not obj:
                    password=form.cleaned_data['password'];validate_password(password,target)
                    target.set_password(password);target.created_by=r.user
                if is_system_admin(target):
                    target.must_change_password = False
            if kind=='assignments':
                target.teacher=form.cleaned_data['teacher'];target.edited=bool(obj)
            if kind=='comments' and not obj:target.author=r.user
            if kind in ['grades','comments','retakes'] and hasattr(target,'enrollment') and target.enrollment.left_at:raise ValidationError('Học viên đã rời lớp.')
            if kind=='allocations' and target.assignment.teacher_id!=target.classroom.teacher_id:raise ValidationError('Bài tập và lớp phải cùng giáo viên phụ trách.')
            validate_active_parents(target)
            # Forms have already validated editable fields; validate extra owner fields too.
            if kind=='assignments' and target.teacher.role!='GV':raise ValidationError('Chọn giáo viên phụ trách.')
            if kind=='accounts' and target.role!='SA' and (not target.branch or not target.branch.is_active):raise ValidationError('Chọn chi nhánh đang hoạt động.')
            if kind=='classes' and not obj:
                from .class_management import class_code
                target.code=class_code(target.course,reserve=True)
            target.save();obj=target
            if kind=='classes':
                for schedule in Schedule.objects.filter(classroom=obj,deleted_at=None,archived_at=None):sync_schedule(schedule,list(schedule.weekdays.values_list('weekday',flat=True)))
            if kind=='schedules':sync_schedule(obj,[int(x) for x in form.cleaned_data['days']])
            if kind=='sessions':validate_session(obj)
            if kind=='grades':GradeHistory.objects.create(grade=obj,author=r.user,before=before,after=snapshot(obj))
        else:raise ValidationError('Thao tác không hợp lệ.')
        audit(r.user,'sa_create' if creating_account else 'sa_'+action,obj,{'reason':reason,'before':before,'after':snapshot(obj)})
    response = {'ok': True, 'id': obj.pk}
    if creating_account:
        response.update(initial_password_reference(r.user, obj))
    return JsonResponse(response, status=200 if pk else 201)

def protect_account(obj,cleaned,before=None):
    before=before or snapshot(obj)
    role=cleaned.get('role',obj.role);branch=cleaned.get('branch',obj.branch)
    enabled=cleaned.get('is_active',obj.is_active)
    was_admin=before.get('role')=='SA' and before.get('is_active',True)
    if was_admin and (role!='SA' or not enabled) and not Account.objects.filter(role='SA',is_active=True).exclude(pk=obj.pk).exists():
        raise ValidationError('Không được khóa hoặc hạ quyền Super Admin hoạt động cuối cùng.')
    if obj.pk and (role!=before.get('role') or (branch.pk if branch else None)!=before.get('branch')):
        if Classroom.objects.filter(teacher=obj).exists() or Classroom.objects.filter(manager=obj).exists() or Enrollment.objects.filter(student=obj).exists() or Assignment.objects.filter(teacher=obj).exists() or Comment.objects.filter(author=obj).exists():
            raise ValidationError('Tài khoản đã có dữ liệu nghiệp vụ; không đổi vai trò/chi nhánh làm sai lịch sử. Có thể khóa và tạo tài khoản mới.')

def validate_session(obj):
    if not obj.classroom.start_date<=obj.date<=obj.classroom.end_date:raise ValidationError('Ngày học ngoài khoảng thời gian của lớp.')
    if obj.room.branch_id!=obj.classroom.branch_id:raise ValidationError('Phòng học khác chi nhánh.')
    if not obj.cancelled:
        qs=Session.objects.filter(date=obj.date,cancelled=False,shift__start__lt=obj.shift.end,shift__end__gt=obj.shift.start).exclude(pk=obj.pk)
        if qs.filter(models.Q(room=obj.room)|models.Q(classroom=obj.classroom)|models.Q(classroom__teacher=obj.classroom.teacher)).exists():raise ValidationError('Trùng phòng, lớp hoặc giáo viên.')

def related_links(obj):
    links=[]
    def link(kind,pk,label,relation=None,value=None):
        links.append({'kind':kind,'id':pk,'label':label,'relation':relation,'value':value})
    if isinstance(obj,Branch):
        for k in ['accounts','classes','rooms']:link(k,None,RESOURCES[k][1],'branch',obj.pk)
    if isinstance(obj,Course):link('classes',None,'Các lớp của khóa học','course',obj.pk)
    if isinstance(obj,Room):link('schedules',None,'Lịch dùng phòng','room',obj.pk)
    if isinstance(obj,Shift):link('schedules',None,'Lịch theo ca','shift',obj.pk)
    if isinstance(obj,Session):link('allocations',None,'Bài tập của buổi','session',obj.pk)
    if isinstance(obj,ExamType):link('grades',None,'Điểm theo loại kiểm tra','exam_type',obj.pk)
    if isinstance(obj,Classroom):
        for k in ['enrollments','schedules','sessions','allocations']:link(k,None,RESOURCES[k][1],'classroom',obj.pk)
    if isinstance(obj,Account):
        if obj.role=='HV':link('enrollments',None,'Lớp của học viên','student',obj.pk)
        if obj.role=='GV':link('classes',None,'Lớp phụ trách','teacher',obj.pk)
        if obj.role=='QLLH':link('classes',None,'Lớp quản lý','manager',obj.pk)
    for name,kind in [('branch','branches'),('course','courses'),('room','rooms'),('shift','shifts'),('exam_type','exam-types'),('classroom','classes'),('enrollment','enrollments'),('assignment','assignments'),('allocation','allocations'),('student','accounts'),('teacher','accounts'),('manager','accounts'),('submission','submissions')]:
        pk=getattr(obj,name+'_id',None)
        if pk:link(kind,pk,RESOURCES[kind][1])
    if isinstance(obj,Assignment):link('allocations',None,'Các lớp được giao','assignment',obj.pk)
    if isinstance(obj,Enrollment):
        for k in ['submissions','grades','retakes']:link(k,None,RESOURCES[k][1],'enrollment',obj.pk)
    if isinstance(obj,Submission):link('comments',None,'Nhận xét','submission',obj.pk)
    return links

@api
@require_http_methods(['POST'])
def assignment_files(r,pk):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    from .homework import validate_files, save_files, cleanup_files
    obj=get_object('assignments',pk);reason=r.POST.get('reason','').strip()
    if not reason:raise ValidationError('Nhập lý do tải tài liệu.')
    files=r.FILES.getlist('files');validate_files(files,list(Attachment.objects.filter(assignment=obj)),limit=None)
    if not files:raise ValidationError('Chọn tệp đề bài.')
    saved=[]
    try:
        with transaction.atomic():
            save_files(files,saved,assignment=obj);obj.edited=True;obj.save(update_fields=['edited'])
            audit(r.user,'sa_upload',obj,{'reason':reason,'files':[f.pk for f in saved]})
    except Exception:
        cleanup_files(saved);raise
    return JsonResponse({'ok':True})

@api
@require_http_methods(['POST'])
def backup(r):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    reason=data(r).get('reason','').strip()
    if not reason:raise ValidationError('Nhập lý do sao lưu.')
    output=tempfile.TemporaryFile()
    try:
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
            # Portable fixture; excludes sessions, OTPs, secret keys and environment variables.
            with transaction.atomic():
                fixture=serializers.serialize('json',list(Group.objects.all())+list(Branch.objects.all())+list(SystemConfiguration.objects.all())+list(Account.objects.all()),use_natural_foreign_keys=True)
                from django.apps import apps
                objects=[]
                for model in apps.get_app_config('academy').get_models():
                    if model in [Branch,SystemConfiguration,Account] or model.__name__ in ['OTP','AuthThrottle','LoginSession']:continue
                    objects.extend(model.objects.all())
                extra=serializers.serialize('json',objects,use_natural_foreign_keys=True)
                z.writestr('database.json',json.dumps(json.loads(fixture)+json.loads(extra),ensure_ascii=False))
                manifest=[]
                for f in Attachment.objects.all():
                    add_backup_file(z,f.file,'uploads/'+f.file.name,manifest)
                for a in Account.objects.exclude(avatar='').exclude(avatar=None):
                    add_backup_file(z,a.avatar,'uploads/'+a.avatar.name,manifest)
                for u in SubmissionUpdate.objects.exclude(evidence=''):
                    add_backup_file(z,u.evidence,'submission-evidence/'+u.evidence.name,manifest)
                z.writestr('manifest.json',json.dumps({'created_at':timezone.now().isoformat(),'format':1,'files':manifest,'note':'Giữ kín: chứa dữ liệu cá nhân và mật khẩu đã băm. Khôi phục trên môi trường thử trước khi sử dụng.'}))
            z.writestr('RESTORE.txt','Bản xuất gồm database.json (Django fixture) và tệp uploads/submission-evidence. Không gồm secret.key, biến môi trường hoặc phiên đăng nhập. Khôi phục trên database trống sau migrate, kiểm tra quan hệ rồi đặt tệp đúng kho lưu trữ. Cần khóa ghi trong lúc sao lưu để có bản nhất quán giữa DB và tệp. Không nhập vào hệ thống đang có dữ liệu.')
        output.seek(0)
        audit(r.user,'sa_backup',r.user,{'reason':reason})
        response=FileResponse(output,as_attachment=True,filename=f'backup-{timezone.localtime():%Y%m%d-%H%M%S}.zip',content_type='application/zip')
        response['Cache-Control']='private, no-store';return response
    except Exception:
        output.close();raise

def add_backup_file(z,file,name,manifest):
    if name in z.namelist():return
    if '..' in Path(name).parts or name.startswith('/'):raise ValidationError('Đường dẫn tệp không an toàn.')
    if not file.storage.exists(file.name):raise ValidationError('Thiếu tệp trong kho lưu trữ; chưa tạo bản sao lưu đầy đủ.')
    digest=hashlib.sha256()
    with file.open('rb') as source,z.open(name,'w') as destination:
        while True:
            block=source.read(1024*1024)
            if not block:break
            digest.update(block);destination.write(block)
    manifest.append({'path':name,'sha256':digest.hexdigest()})

@api
@require_http_methods(['GET','POST'])
def allocate_assignment(r,pk):
    blocked=require_admin(r)
    if blocked is not None:return blocked
    assignment=get_object('assignments',pk)
    classes=Classroom.objects.filter(teacher=assignment.teacher,archived_at=None,deleted_at=None,course__archived_at=None,course__deleted_at=None,end_date__gte=timezone.localdate()).exclude(allocation__assignment=assignment)
    if r.method=='GET':
        return JsonResponse({'classes':[{'id':c.pk,'label':str(c),'sessions':[{'id':s.pk,'label':str(s)} for s in Session.objects.filter(classroom=c,cancelled=False,date__lte=timezone.localdate())]} for c in classes]})
    payload=data(r);reason=str(payload.get('reason','')).strip();rows=payload.get('classes',[])
    if not reason or not isinstance(rows,list) or not rows:raise ValidationError('Chọn lớp và nhập lý do giao bài.')
    allowed=set(classes.values_list('pk',flat=True));seen=set();created=[]
    with transaction.atomic():
        for row_data in rows:
            if not isinstance(row_data,dict):raise ValidationError('Dữ liệu giao bài không hợp lệ.')
            classroom=int(row_data.get('classroom',0))
            if classroom not in allowed or classroom in seen:raise ValidationError('Lớp không thuộc giáo viên phụ trách, bị trùng hoặc đã được giao bài.')
            seen.add(classroom)
            form=editor('allocations',payload={**row_data,'assignment':assignment.pk})
            if not form.is_valid():raise ValidationError(form.errors)
            allocation=form.save(commit=False)
            if allocation.session.cancelled or allocation.session.date>timezone.localdate():raise ValidationError('Chọn buổi đã hoặc đang diễn ra.')
            validate_active_parents(allocation);allocation.save();created.append(allocation.pk)
            audit(r.user,'sa_allocate',allocation,{'reason':reason,'after':snapshot(allocation)})
    return JsonResponse({'ok':True,'created':created},status=201)
