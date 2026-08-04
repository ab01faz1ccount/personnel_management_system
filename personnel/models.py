# personnel/models.py
from django.db import models
from django.contrib.auth.models import User


class Project(models.Model):
    """
    An independent personnel "file/project," similar to recent files like Excel.
    Each project has its own separate set of columns and personnel.
    """
    name = models.CharField(
        max_length=150, verbose_name='نام پروژه', db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # This updates the Home list every time the project is opened or edited.
    # Stay sorted by "last used" (exactly like Excel).
    last_opened_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-last_opened_at']
        verbose_name = 'پروژه'
        verbose_name_plural = 'پروژه‌ها'

    def __str__(self):
        return self.name

    def touch(self):
        # Update the project's last-opened timestamp to sort the Home list.
        Project.objects.filter(pk=self.pk).update(
            last_opened_at=models.functions.Now()
        )


class ActivityLog(models.Model):

    ACTION_CHOICES = [
        ('add', 'افزودن'),
        ('delete', 'حذف'),
        ('edit', 'ویرایش فردی'),
        ('edit_bulk', 'ویرایش کل'),
    ]

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,
        related_name='activity_logs', verbose_name='پروژه'
    )
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='+'
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    description = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'لاگ فعالیت'
        verbose_name_plural = 'لاگ فعالیت‌ها'
        indexes = [
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return f"{self.user} - {self.get_action_display()} - {self.description}"


class ColumnDefinition(models.Model):

    COLUMN_TYPES = [
        ('text', 'متن'),
        ('number', 'عدد'),
        ('date', 'تاریخ شمسی'),
        ('checkbox', 'انتخابی'),
        ('select', 'گزینه‌ای'),
        ('calculated', 'محاسباتی'),
    ]

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,
        related_name='columns', verbose_name='پروژه'
    )
    name = models.CharField(
        max_length=100, verbose_name='نام ستون',
        db_index=True
    )
    col_type = models.CharField(
        max_length=20, choices=COLUMN_TYPES, default='text'
    )
    order = models.PositiveIntegerField(
        default=0, verbose_name='ترتیب نمایش',
        db_index=True
    )
    is_required = models.BooleanField(default=False, verbose_name='اجباری')
    is_deletable = models.BooleanField(default=True, verbose_name='قابل حذف')

    class Meta:
        ordering = ['order']
        verbose_name = 'تعریف ستون'
        # Column name uniqueness applies only within the specific project, not across all projects.
        unique_together = ['project', 'name']
        indexes = [
            models.Index(fields=['project', 'col_type']),
        ]

    def __str__(self):
        return self.name


class ColumnChoice(models.Model):

    column = models.ForeignKey(
        ColumnDefinition,
        on_delete=models.CASCADE,
        related_name='choices'
    )
    value = models.CharField(max_length=200, verbose_name='مقدار')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']
        unique_together = ['column', 'value']
        indexes = [
            models.Index(fields=['column', 'order']),
        ]

    def __str__(self):
        return f"{self.column.name}: {self.value}"


def _employee_photo_path(instance, filename):
    ext = filename.rsplit('.',1)[-1].lower()
    return f'employee-photo/project_{instance.project_id}/{instance.personnel_code}.{ext}'


class Personnel(models.Model):

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE,related_name='personnel', verbose_name='پروژه'
    )
    personnel_code = models.CharField(
        max_length=50, verbose_name='کد پرسنلی',db_index=True
    )
    first_name = models.CharField(
        max_length=100, verbose_name='نام',db_index=True
    )
    last_name = models.CharField(
        max_length=100, verbose_name='نام خانوادگی',db_index=True
    )
    is_terminated = models.BooleanField(
        default=False, verbose_name='اتمام همکاری',db_index=True
    )
    photo = models.ImageField(
        upload_to=_employee_photo_path, null=True, blank=True, verbose_name='عکس پرسنلی'
    )

    extra_data = models.JSONField(default=dict, verbose_name='اطلاعات تکمیلی')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'پرسنل'
        ordering = []
        # The uniqueness of the personnel code applies only within the project itself.
        unique_together = ['project', 'personnel_code']
        indexes = [
            models.Index(fields=['project', 'first_name', 'last_name']),
            models.Index(fields=['project', 'is_terminated', 'personnel_code']),
        ]

    def __str__(self):
        return f"{self.personnel_code} - {self.first_name} {self.last_name}"
