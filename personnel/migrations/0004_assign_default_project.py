from django.db import migrations


def create_default_project_and_assign(apps, schema_editor):
    Project = apps.get_model('personnel', 'Project')
    ColumnDefinition = apps.get_model('personnel', 'ColumnDefinition')
    Personnel = apps.get_model('personnel', 'Personnel')

    has_existing_data = (
        ColumnDefinition.objects.filter(project__isnull=True).exists()
        or Personnel.objects.filter(project__isnull=True).exists()
    )

    if not has_existing_data:
        return

    default_project = Project.objects.create(name='فایل اصلی')

    ColumnDefinition.objects.filter(project__isnull=True).update(project=default_project)
    Personnel.objects.filter(project__isnull=True).update(project=default_project)


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('personnel', '0003_add_project_and_appstate'),
    ]

    operations = [
        migrations.RunPython(create_default_project_and_assign, reverse_noop),
    ]