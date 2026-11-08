"""Coordinate backups and HTTP writes across workers on the same filesystem."""
import fcntl
from django.conf import settings
from django.http import JsonResponse

class BackupWriteLockMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        if request.method in ('GET','HEAD','OPTIONS') and request.GET.get('format')!='csv':return self.get_response(request)
        lock_path=settings.VAR_DIR/'backup-write.lock'
        with lock_path.open('a+') as handle:
            mode=fcntl.LOCK_EX if request.path=='/api/super-admin/backup/' else fcntl.LOCK_SH
            try:fcntl.flock(handle,mode|fcntl.LOCK_NB)
            except BlockingIOError:
                return JsonResponse({'error':'Đang sao lưu hoặc có thao tác ghi dữ liệu. Vui lòng thử lại sau.'},status=409)
            try:return self.get_response(request)
            finally:fcntl.flock(handle,fcntl.LOCK_UN)
