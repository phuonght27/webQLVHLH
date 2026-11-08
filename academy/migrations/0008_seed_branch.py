from django.db import migrations

def seed(apps, schema_editor):
    Branch = apps.get_model('academy', 'Branch')
    branch, _ = Branch.objects.using(schema_editor.connection.alias).get_or_create(code='CN001', defaults={'name':'Chi nhánh ban đầu'})
    for name in ['Account','Classroom','Room']:
        apps.get_model('academy',name).objects.using(schema_editor.connection.alias).filter(branch__isnull=True).update(branch=branch)
    apps.get_model('academy','SystemConfiguration').objects.using(schema_editor.connection.alias).get_or_create(pk=1)

class Migration(migrations.Migration):
    dependencies=[('academy','0007_branch_systemconfiguration_room_is_active_and_more')]
    operations=[migrations.RunPython(seed,migrations.RunPython.noop)]
