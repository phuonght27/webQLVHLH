from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from academy.models import Account, Audit

class Command(BaseCommand):
    help='Tạo Super Admin mới, nhập mật khẩu riêng trong terminal.'
    def add_arguments(self,parser):
        parser.add_argument('--email',default='admin@gmail.com')
        parser.add_argument('--name',default='Nguyễn Minh Quân')
    def handle(self,*args,**options):
        email=options['email'].strip().lower()
        if Account.objects.filter(email__iexact=email).exists():raise CommandError('Email đã tồn tại; không tự động nâng quyền tài khoản cũ.')
        password=getpass('Mật khẩu Super Admin: ')
        if password!=getpass('Nhập lại mật khẩu: '):raise CommandError('Mật khẩu không khớp.')
        user=Account(email=email,full_name=options['name'],role='SA',is_superuser=True,is_staff=True,is_active=True,gender='Nam',phone='0900000000',address='Quản trị hệ thống',must_change_password=False)
        try:
            validate_password(password,user)
            user.full_clean(exclude=['username','password'])
            user.set_password(password)
            with transaction.atomic():
                user.save()
                Audit.objects.create(actor=user,action='sa_bootstrap',entity=user._meta.label,object_id=user.pk,detail={'reason':'Tạo tài khoản Super Admin qua lệnh quản trị'})
        except ValidationError as e:raise CommandError('; '.join(e.messages))
        self.stdout.write(self.style.SUCCESS(f'Đã tạo Super Admin {email}. Mật khẩu không được ghi vào nhật ký.'))
