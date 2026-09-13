# personnel/services.py
import jdatetime
from django.core.cache import cache
from .models import Personnel, ColumnDefinition, ColumnChoice, Project, ActivityLog
from .current_project import get_current_project
from .current_user import get_current_user
from django.db import models


ARABIC_TO_PERSIAN = {
    'ي': 'ی', 'ك': 'ک', 'ة': 'ه',
    'ء': '', 'أ': 'ا', 'إ': 'ا',
    'آ': 'ا', 'ى': 'ی', 'ئ': 'ی',
}

LOCATION_PRIORITY = {
    'دفتر مرکزی': 0,
    'سایت': 1,
}

BIRTHDAY_CALCULATED = {
    'تاریخ تولد همسر':         'سن همسر',
    'تاریخ تولد فرزند':        'سن فرزند',
    'تاریخ تولد فرزند اول':    'سن فرزند اول',
    'تاریخ تولد فرزند دوم':    'سن فرزند دوم',
    'تاریخ تولد فرزند سوم':    'سن فرزند سوم',
    'تاریخ تولد فرزند چهارم':  'سن فرزند چهارم',
    'تاریخ تولد فرزند پنجم':   'سن فرزند پنجم',
    'تاریخ تولد اولاد اول':    'سن اولاد اول',
    'تاریخ تولد اولاد دوم':    'سن اولاد دوم',
    'تاریخ تولد اولاد سوم':    'سن اولاد سوم',
    'تاریخ تولد اولاد چهارم':  'سن اولاد چهارم',
    'تاریخ تولد اولاد پنجم':   'سن اولاد پنجم',
}

EXPERIENCE_RANGES = [
    ('کمتر از ۵ سال', 0, 5),
    ('بین ۵ تا ۱۰ سال', 5, 10),
    ('بین ۱۰ تا ۱۵ سال', 10, 15),
    ('بین ۱۵ تا ۲۰ سال', 15, 20),
    ('بالای ۲۰ سال', 20, float('inf')),
]


# Access to the currently active project (per-session, via current_project.py) — the core of the app's multi-project support
def _active_project():
    """Return the project currently active for this session/thread."""
    return get_current_project()


def _personnel_qs():
    """Base queryset of personnel scoped to the active project."""
    project = _active_project()
    if project is None:
        return Personnel.objects.none()
    return Personnel.objects.filter(project=project)


def _column_qs():
    """Base queryset of column definitions scoped to the active project."""
    project = _active_project()
    if project is None:
        return ColumnDefinition.objects.none()
    return ColumnDefinition.objects.filter(project=project)


def log_activity(action, description, project=None):
    """Record an activity log entry for the active (or given) project."""
    project = project or _active_project()
    if project is None:
        return
    ActivityLog.objects.create(
        project=project,
        user=get_current_user(),
        action=action,
        description=description
    )


def get_recent_activity(limit=5):
    """Return the most recent activity log entries across all projects."""
    return list(
        ActivityLog.objects.select_related('project', 'user').order_by('-created_at')[:limit]
    )


# Project management (Home page)
def list_recent_projects(limit=10):
    """Return recent projects (with personnel count), ordered by last opened."""
    return list(
        Project.objects.annotate(personnel_count=models.Count('personnel'))
        .order_by('-last_opened_at')[:limit]
    )


def create_project(name):
    """Create a new project after validating and normalizing its name."""
    name = normalize_persian_text(name.strip())
    if not name:
        return None, 'نام پروژه نمی‌تواند خالی باشد'

    project = Project.objects.create(name=name)
    return project, None


def open_project(project_id):
    """Mark a project as opened (updates last_opened_at) and return it."""
    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return None, 'پروژه یافت نشد'

    project.touch()
    return project, None


def rename_project(project_id, new_name):
    """Rename an existing project after validating the new name."""
    new_name = normalize_persian_text(new_name.strip())
    if not new_name:
        return None, 'نام پروژه نمی‌تواند خالی باشد'

    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return None, 'پروژه یافت نشد'

    project.name = new_name
    project.save(update_fields=['name'])
    return project, None


def delete_project(project_id):
    """Delete a project and everything under it (its columns and personnel)."""
    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return False, 'پروژه یافت نشد'

    project.delete()  # CASCADE: this project's columns and personnel are deleted too
    _clear_column_cache(project)

    return True, None


def normalize_persian_text(text):
    """Convert Arabic look-alike characters to their Persian equivalents and collapse whitespace."""
    if not text or not isinstance(text, str):
        return text
    for arabic, persian in ARABIC_TO_PERSIAN.items():
        text = text.replace(arabic, persian)
    return ' '.join(text.split())


def _calculate_date_diff(date_str: str):
    """Return the difference between a Jalali date string and today, as years.months."""

    if not date_str:
        return None
    try:
        today = jdatetime.datetime.now()
        date = jdatetime.datetime.strptime(date_str, "%Y/%m/%d")
        years = today.year - date.year
        months = today.month - date.month
        if months < 0:
            years -= 1
            months += 12
        return float(f"{years}.{months:02d}")
    except Exception:
        return None


def calculate_age(birth_date_str: str):
    """Calculate age in years (with a month fraction) from a Jalali birth-date string."""
    return _calculate_date_diff(birth_date_str)


def calculate_experience(employment_date_str: str):
    """Calculate tenure in years (with a month fraction) from a Jalali employment-date string."""
    return _calculate_date_diff(employment_date_str)


def calculate_family_ages(extra: dict) -> dict:
    """Fill in calculated age fields for family members based on their birth-date fields."""
    for date_field, age_field in BIRTHDAY_CALCULATED.items():
        if extra.get(date_field):
            age = calculate_age(extra[date_field])
            if age is not None:
                extra[age_field] = age
    return extra


def get_all_personnel(include_terminated=True):
    """Return all personnel in the active project, optionally excluding terminated ones."""
    queryset = _personnel_qs()
    if not include_terminated:
        queryset = queryset.filter(is_terminated=False)
    return queryset


def sort_personnel(personnel_list: list) -> list:
    """Sort personnel either by their manual row number (radif) or by personnel code."""
    if not personnel_list:
        return personnel_list

    has_radif = any(p.extra_data.get('ردیف') for p in personnel_list)

    if has_radif:
        def sort_key(person):
            loc = LOCATION_PRIORITY.get(
                person.extra_data.get('محل خدمت', ''), 2
            )
            try:
                radif = int(float(person.extra_data.get('ردیف') or '0'))
            except (ValueError, TypeError):
                radif = 999
            return (loc, radif)
    else:
        def sort_key(person):
            try:
                return (0, int(person.personnel_code))
            except (ValueError, TypeError):
                return (1, person.personnel_code)

    return sorted(personnel_list, key=sort_key)


def get_personnel_by_code(personnel_code):
    """Look up a single personnel record by code within the active project."""
    project = _active_project()
    if project is None:
        return None
    try:
        return Personnel.objects.get(project=project, personnel_code=str(personnel_code))
    except Personnel.DoesNotExist:
        return None


def _get_last_radif(location: str) -> int:
    """Find the last row number (radif) used within a group - optimized version."""
    qs = _personnel_qs().only('extra_data')
    radifs = []
    for p in qs:
        p_loc = p.extra_data.get('محل خدمت', '')
        if location and p_loc != location:
            continue
        try:
            r = int(float(p.extra_data.get('ردیف', 0) or 0))
            radifs.append(r)
        except (ValueError, TypeError):
            pass
    return max(radifs, default=0)


def add_personnel(data: dict):
    """Create a new personnel record, auto-filling the row number and any calculated date fields."""
    project = _active_project()
    if project is None:
        return None, 'هیچ پروژه‌ای باز نیست'

    personnel_code = str(data.get('personnel_code', '')).strip()
    first_name = normalize_persian_text(data.get('first_name', '').strip())
    last_name = normalize_persian_text(data.get('last_name', '').strip())

    if not personnel_code or not first_name or not last_name:
        return None, 'فیلدهای اجباری پر نشده‌اند'

    if Personnel.objects.filter(project=project, personnel_code=personnel_code).exists():
        return None, 'کد پرسنلی تکراری است'

    extra = data.get('extra', {})

    # Normalize all values at once
    extra = {
        key: normalize_persian_text(val) if isinstance(val, str) else val
        for key, val in extra.items()
    }

    # Auto-assign the row number (radif)
    if not extra.get('ردیف'):
        location = extra.get('محل خدمت', '')
        extra['ردیف'] = str(_get_last_radif(location) + 1)

    # Date-based calculations
    if extra.get('تاریخ تولد'):
        age = calculate_age(extra['تاریخ تولد'])
        if age is not None:
            extra['سن'] = age

    if extra.get('تاریخ استخدام'):
        exp = calculate_experience(extra['تاریخ استخدام'])
        if exp is not None:
            extra['سابقه درون سازمانی'] = exp

    extra = calculate_family_ages(extra)

    person = Personnel.objects.create(
        project=project,
        personnel_code=personnel_code,
        first_name=first_name,
        last_name=last_name,
        is_terminated=data.get('is_terminated', False),
        extra_data=extra
    )

    log_activity('add', f"{person.personnel_code} - {person.first_name} {person.last_name} اضافه شد")
    auto_save_excel()
    return person, None


def update_personnel(personnel_code, data: dict):
    """Update an existing personnel record and refresh any calculated date fields."""
    person = get_personnel_by_code(personnel_code)
    if person is None:
        return None, 'پرسنل یافت نشد'

    if 'first_name' in data:
        person.first_name = normalize_persian_text(data['first_name'].strip())

    if 'last_name' in data:
        person.last_name = normalize_persian_text(data['last_name'].strip())

    if 'is_terminated' in data:
        new_status = data['is_terminated']
        if new_status and not person.is_terminated:
            pass
        elif not new_status and person.is_terminated:
            person.extra_data.pop('تاریخ اتمام همکاری', None)
        person.is_terminated = new_status

    extra = person.extra_data.copy()
    new_extra = data.get('extra', {})

    for key, val in new_extra.items():
        extra[key] = normalize_persian_text(val) if isinstance(val, str) else val

    if 'تاریخ تولد' in new_extra:
        age = calculate_age(extra.get('تاریخ تولد'))
        if age is not None:
            extra['سن'] = age

    if 'تاریخ استخدام' in new_extra:
        exp = calculate_experience(extra.get('تاریخ استخدام'))
        if exp is not None:
            extra['سابقه درون سازمانی'] = exp

    if any(d in new_extra for d in BIRTHDAY_CALCULATED):
        extra = calculate_family_ages(extra)

    person.extra_data = extra
    person.save()

    log_activity('edit', f"{person.personnel_code} - {person.first_name} {person.last_name} ویرایش شد")
    auto_save_excel()
    return person, None


def delete_personnel(personnel_code):
    """Delete a personnel record and log the action."""
    person = get_personnel_by_code(personnel_code)
    if person is None:
        return False, 'پرسنل یافت نشد'

    description = f"{person.personnel_code} - {person.first_name} {person.last_name} حذف شد"
    person.delete()

    log_activity('delete', description)
    auto_save_excel()
    return True, None


def search_personnel(query: str, search_by: str = 'code'):
    """Search personnel by code or by first/last name."""
    if not query:
        return Personnel.objects.none()

    query = query.strip()
    qs = _personnel_qs()

    if search_by == 'code':
        return qs.filter(personnel_code__icontains=query)

    elif search_by == 'name':
        return (
            qs.filter(first_name__icontains=query) |
            qs.filter(last_name__icontains=query)
        )

    return Personnel.objects.none()


def get_all_columns():
    """Return the active project's column definitions (cached for 5 minutes)."""
    project = _active_project()
    if project is None:
        return []

    cache_key = f'all_columns_{project.id}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    columns = list(ColumnDefinition.objects.filter(project=project).order_by('order'))
    cache.set(cache_key, columns, timeout=300)
    return columns


def _clear_column_cache(project=None):
    """Invalidate the cached column list for a project."""
    project = project or _active_project()
    if project is not None:
        cache.delete(f'all_columns_{project.id}')


def _insert_calculated_column(name: str, after_col_name: str):
    """Insert a new calculated column right after a given reference column."""
    project = _active_project()
    if project is None:
        return

    if ColumnDefinition.objects.filter(project=project, name=name).exists():
        return
    try:
        ref_col = ColumnDefinition.objects.get(project=project, name=after_col_name)
        ColumnDefinition.objects.filter(
            project=project, order__gt=ref_col.order
        ).update(order=models.F('order') + 1)
        ColumnDefinition.objects.create(
            project=project,
            name=name,
            col_type='calculated',
            order=ref_col.order + 1,
            is_required=False,
            is_deletable=False
        )
    except ColumnDefinition.DoesNotExist:
        pass


def add_column(name: str, col_type: str, choices: list = None):
    """Add a new column definition, auto-creating any related calculated columns (e.g. age from birth date)."""
    project = _active_project()
    if project is None:
        return None, 'هیچ پروژه‌ای باز نیست'

    name = normalize_persian_text(name.strip())

    if not name:
        return None, 'نام ستون نمی‌تواند خالی باشد'

    forbidden_chars = ['\\', '/', ':', '*', '?', '"', '<', '>', '|']
    if any(ch in name for ch in forbidden_chars):
        return None, 'نام ستون شامل کاراکتر غیرمجاز است'

    if ColumnDefinition.objects.filter(project=project, name=name).exists():
        return None, f"ستون '{name}' قبلاً وجود دارد"

    if col_type == 'select' and not choices:
        return None, 'برای ستون گزینه‌ای حداقل یک گزینه تعریف کنید'

    last_order = ColumnDefinition.objects.filter(project=project).count()

    column = ColumnDefinition.objects.create(
        project=project,
        name=name,
        col_type=col_type,
        order=last_order,
        is_required=False,
        is_deletable=True
    )

    if col_type == 'select' and choices:
        ColumnChoice.objects.bulk_create([
            ColumnChoice(column=column, value=val, order=i)
            for i, val in enumerate(choices)
        ])

    # Auto-create related calculated columns
    if col_type == 'date':
        if name == 'تاریخ تولد':
            _insert_calculated_column('سن', 'تاریخ تولد')
        elif name == 'تاریخ استخدام':
            _insert_calculated_column('سابقه درون سازمانی', 'تاریخ استخدام')
        elif name in BIRTHDAY_CALCULATED:
            calc_name = BIRTHDAY_CALCULATED[name]
            if not ColumnDefinition.objects.filter(project=project, name=calc_name).exists():
                ColumnDefinition.objects.create(
                    project=project,
                    name=calc_name,
                    col_type='calculated',
                    order=ColumnDefinition.objects.filter(project=project).count(),
                    is_required=False,
                    is_deletable=False
                )

    _clear_column_cache(project)
    return column, None


def delete_column(name: str):
    """Delete a column definition and remove its data from every personnel record."""
    project = _active_project()
    if project is None:
        return False, 'هیچ پروژه‌ای باز نیست'

    protected = ['کد پرسنلی', 'نام', 'نام خانوادگی', 'اتمام همکاری']

    if name in protected:
        return False, f"ستون '{name}' قابل حذف نیست"

    try:
        column = ColumnDefinition.objects.get(project=project, name=name)
    except ColumnDefinition.DoesNotExist:
        return False, 'ستون یافت نشد'

    # bulk_update instead of looping with individual save() calls
    persons_to_update = []
    for person in _personnel_qs():
        if name in person.extra_data:
            del person.extra_data[name]
            persons_to_update.append(person)

    if persons_to_update:
        Personnel.objects.bulk_update(persons_to_update, ['extra_data'])

    column.delete()
    _clear_column_cache(project)
    return True, None


def reorder_columns(column_names: list):
    """Persist a new display order for the given column names."""
    project = _active_project()
    if project is None:
        return False, 'هیچ پروژه‌ای باز نیست'

    for idx, name in enumerate(column_names):
        ColumnDefinition.objects.filter(project=project, name=name).update(order=idx)

    _clear_column_cache(project)
    return True, None


def get_preset_columns():
    """Return the built-in preset column definitions available to every project."""
    return {
        'جنسیت': ['مرد', 'زن'],
        'وضعیت نظام وظیفه': [
            '', 'معافیت پزشکی', 'معافیت کفالت',
            'معافیت خاص', 'انجام شده', 'انجام نشده'
        ],
        'وضعیت تاهل': ['', 'متاهل', 'مجرد', 'معیل'],
        'آخرین مدرک تحصیلی': [
            '', 'ابتدایی', 'سیکل', 'دیپلم',
            'فوق دیپلم', 'لیسانس', 'فوق لیسانس',
            'دکتری', 'فوق دکتری'
        ],
        'محل خدمت': ['', 'دفتر مرکزی', 'سایت'],
        'نوع قرارداد': ['تمام وقت', 'پاره وقت'],
    }


def add_preset_columns(selected_presets: list):
    """Add the selected preset columns to the active project, skipping ones that already exist."""
    project = _active_project()
    if project is None:
        return [], selected_presets

    presets = get_preset_columns()
    added = []
    skipped = []

    for name in selected_presets:
        if name not in presets:
            skipped.append(name)
            continue

        if ColumnDefinition.objects.filter(project=project, name=name).exists():
            skipped.append(name)
            continue

        choices = [v for v in presets[name] if v]
        preset_order = list(presets.keys()).index(name)
        column, error = add_column(name, 'select', choices)

        if column:
            column.order = preset_order
            column.save()
            added.append(name)
        else:
            skipped.append(name)

    _clear_column_cache(project)
    return added, skipped


def analyze_personnel():
    """Build aggregate statistics (headcounts, averages, distributions) for the active project."""
    project = _active_project()
    if project is None:
        return None

    all_personnel = list(_personnel_qs())
    total = len(all_personnel)

    if total == 0:
        return None

    result = {'total': total, 'sections': []}

    # All calculations done in a single loop
    terminated = 0
    field_counts = {}
    ages = []
    exp_list = []

    select_col_names = set(
        ColumnDefinition.objects.filter(project=project, col_type='select')
        .values_list('name', flat=True)
    )

    for person in all_personnel:
        if person.is_terminated:
            terminated += 1

        for col_name in select_col_names:
            val = person.extra_data.get(col_name, '')
            if val:
                if col_name not in field_counts:
                    field_counts[col_name] = {}
                field_counts[col_name][val] = \
                    field_counts[col_name].get(val, 0) + 1

        try:
            age = person.extra_data.get('سن')
            if age:
                ages.append(float(age))
        except (ValueError, TypeError):
            pass

        try:
            exp = person.extra_data.get('سابقه درون سازمانی')
            if exp:
                exp_list.append(float(exp))
        except (ValueError, TypeError):
            pass

    # Employment status stats
    result['sections'].append({
        'title': '👥 وضعیت همکاری',
        'data': {'فعال': total - terminated, 'اتمام همکاری': terminated},
        'total': total
    })

    # Stats for select-type columns
    for col_name, counts in field_counts.items():
        if counts:
            result['sections'].append({
                'title': f'📊 {col_name}',
                'data': counts,
                'total': total
            })

    if ages:
        result['avg_age'] = round(sum(ages) / len(ages), 1)

    if exp_list:
        result['avg_experience'] = round(sum(exp_list) / len(exp_list), 1)
        result['experience_distribution'] = {
            label: count
            for label, low, high in EXPERIENCE_RANGES
            if (count := sum(1 for e in exp_list if low <= e < high)) > 0
        }

    return result


def _build_excel_rows(personnel_list: list, columns: list) -> tuple:
    """Build Excel rows - shared by export_to_excel and export_filtered_to_excel."""
    col_names = [col.name for col in columns]
    has_radif = 'ردیف' in col_names

    if has_radif:
        col_names_without_radif = [c for c in col_names if c != 'ردیف']
        ordered_cols = (
            ['ردیف', 'کد پرسنلی', 'نام', 'نام خانوادگی'] +
            col_names_without_radif +
            ['اتمام همکاری', 'تاریخ اتمام همکاری']
        )
    else:
        ordered_cols = (
            ['کد پرسنلی', 'نام', 'نام خانوادگی'] +
            col_names +
            ['اتمام همکاری', 'تاریخ اتمام همکاری']
        )

    rows = []
    for person in personnel_list:
        row = {col.name: person.extra_data.get(col.name, '') for col in columns}
        row['کد پرسنلی'] = person.personnel_code
        row['نام'] = person.first_name
        row['نام خانوادگی'] = person.last_name
        row['اتمام همکاری'] = 'اتمام همکاری' if person.is_terminated else ''
        row['تاریخ اتمام همکاری'] = (
            person.extra_data.get('تاریخ اتمام همکاری', '')
            if person.is_terminated else ''
        )
        rows.append(row)

    final_cols = [
        c for c in ordered_cols
        if c == 'اتمام همکاری' or any(row.get(c, '') for row in rows)
    ]

    return rows, final_cols


def _style_and_return_excel(df):
    """Apply Excel styling - shared by all export functions."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl import load_workbook
    from io import BytesIO

    buffer = BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)

    wb = load_workbook(buffer)
    ws = wb.active
    ws.sheet_view.rightToLeft = True

    for cell in ws[1]:
        cell.font = Font(name='B Nazanin', size=12, bold=True, color='000000')
        cell.fill = PatternFill(
            start_color='E5E7EB', end_color='E5E7EB', fill_type='solid'
        )
        cell.alignment = Alignment(horizontal='center', vertical='center')

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name='B Nazanin', size=12, bold=False)
            cell.alignment = Alignment(horizontal='center', vertical='center')

    for col in ws.columns:
        max_len = max(
            (len(str(cell.value)) for cell in col if cell.value), default=0
        )
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

    final_buffer = BytesIO()
    wb.save(final_buffer)
    final_buffer.seek(0)
    return final_buffer


def export_to_excel():
    """Export all personnel in the active project to a styled Excel file."""
    import pandas as pd

    columns = list(get_all_columns())
    personnel_list = sort_personnel(list(_personnel_qs()))
    rows, final_cols = _build_excel_rows(personnel_list, columns)

    df = pd.DataFrame(rows, columns=final_cols) if rows \
        else pd.DataFrame(columns=final_cols)

    return _style_and_return_excel(df)


def export_filtered_to_excel(personnel_list: list):
    """Export a given (already filtered) personnel list to a styled Excel file."""
    import pandas as pd

    columns = list(get_all_columns())
    personnel_list = sort_personnel(personnel_list)
    rows, final_cols = _build_excel_rows(personnel_list, columns)

    df = pd.DataFrame(rows, columns=final_cols) if rows \
        else pd.DataFrame(columns=final_cols)

    return _style_and_return_excel(df)


def export_columns_data(selected_columns: list, mode: str = 'copy'):
    """Export only the selected columns; in 'move' mode, also remove them from personnel afterward."""
    project = _active_project()
    if project is None:
        return None, 'هیچ پروژه‌ای باز نیست'

    if not selected_columns:
        return None, 'هیچ ستونی انتخاب نشده'

    base_fields = ['کد پرسنلی', 'نام', 'نام خانوادگی', 'اتمام همکاری']
    columns = list(get_all_columns())
    has_radif = 'ردیف' in selected_columns

    # Correct column ordering
    ordered_selected = []
    if has_radif:
        ordered_selected.append('ردیف')

    for col in ['کد پرسنلی', 'نام', 'نام خانوادگی']:
        if col in selected_columns:
            ordered_selected.append(col)

    for col in columns:
        if col.name in selected_columns and col.name != 'ردیف':
            ordered_selected.append(col.name)

    if 'اتمام همکاری' in selected_columns:
        ordered_selected.append('اتمام همکاری')

    all_personnel = sort_personnel(list(_personnel_qs()))

    selected_set = set(ordered_selected)
    rows = []
    for person in all_personnel:
        row = {}

        if 'ردیف' in selected_set:
            row['ردیف'] = person.extra_data.get('ردیف', '')
        if 'کد پرسنلی' in selected_set:
            row['کد پرسنلی'] = person.personnel_code
        if 'نام' in selected_set:
            row['نام'] = person.first_name
        if 'نام خانوادگی' in selected_set:
            row['نام خانوادگی'] = person.last_name
        if 'اتمام همکاری' in selected_set:
            row['اتمام همکاری'] = 'اتمام همکاری' if person.is_terminated else ''

        for col in columns:
            if col.name in selected_set and col.name != 'ردیف':
                row[col.name] = person.extra_data.get(col.name, '')

        if any(str(v).strip() for v in row.values()):
            rows.append(row)

    if not rows:
        return None, 'داده‌ای برای خروجی وجود ندارد'

    if mode == 'move':
        cols_to_remove = [c for c in ordered_selected if c not in base_fields]
        if cols_to_remove:
            persons_to_update = []
            for person in _personnel_qs():
                changed = False
                for col in cols_to_remove:
                    if col in person.extra_data:
                        del person.extra_data[col]
                        changed = True
                if changed:
                    persons_to_update.append(person)
            if persons_to_update:
                Personnel.objects.bulk_update(persons_to_update, ['extra_data'])

    return rows, None


import threading
_save_timer = None
_save_lock = threading.Lock()

def auto_save_excel():
    """
    Debounced save - if several changes happen in quick succession,
    only save once, after the last change.
    """
    global _save_timer

    with _save_lock:
        if _save_timer is not None:
            _save_timer.cancel()

        _save_timer = threading.Timer(3.0, _do_save_excel)
        _save_timer.daemon = True
        _save_timer.start()


def _do_save_excel():
    """Actually write the Excel file - runs in a separate thread."""
    global _save_timer

    try:
        import os
        project = _active_project()
        if project is not None:
            save_dir = 'exports'
            os.makedirs(save_dir, exist_ok=True)

            # Each project has its own separate auto-save file
            file_path = os.path.join(save_dir, f'personnel_data_{project.id}.xlsx')
            buffer = export_to_excel()

            with open(file_path, 'wb') as f:
                f.write(buffer.read())

    except Exception as e:
        print(f"Auto save error: {e}")

    finally:
        with _save_lock:
            _save_timer = None


def import_from_excel(file):
    """Import personnel from an uploaded Excel file, creating any missing columns as needed."""
    import pandas as pd

    project = _active_project()
    if project is None:
        return None, 'هیچ پروژه‌ای باز نیست'

    try:
        df = pd.read_excel(file, dtype=str)
        df = df.fillna('')
    except Exception as e:
        return None, f"خطا در خواندن فایل: {e}"

    if df.empty:
        return None, "فایل خالی است"

    # Normalize column names
    df.columns = [normalize_persian_text(str(col).strip()) for col in df.columns]

    required = ['کد پرسنلی', 'نام', 'نام خانوادگی']
    missing = [col for col in required if col not in df.columns]
    if missing:
        return None, f"ستون‌های اجباری یافت نشد: {', '.join(missing)}"

    base_cols = ['کد پرسنلی', 'نام', 'نام خانوادگی', 'اتمام همکاری']

    # Sort by row number (radif)
    if 'ردیف' in df.columns:
        try:
            df['ردیف'] = pd.to_numeric(df['ردیف'], errors='coerce')
            df_with_radif = df[df['ردیف'].notna()].copy()
            df_without_radif = df[df['ردیف'].isna()].copy()
            df_with_radif['ردیف'] = df_with_radif['ردیف'].astype(int).astype(str)
            df_with_radif = df_with_radif.sort_values('ردیف')
            df = pd.concat([df_with_radif, df_without_radif]).reset_index(drop=True)
        except Exception:
            pass

    dynamic_cols = [col for col in df.columns if col not in base_cols]

    # Row number (radif) always comes first
    if 'ردیف' in dynamic_cols:
        dynamic_cols.remove('ردیف')
        dynamic_cols.insert(0, 'ردیف')

    presets = get_preset_columns()

    for idx, col_name in enumerate(dynamic_cols):
        col_name_normalized = normalize_persian_text(col_name.strip())

        existing = ColumnDefinition.objects.filter(project=project, name=col_name_normalized).first()

        if existing:
            existing.order = idx
            existing.save()
            continue

        if col_name_normalized in presets:
            col_obj = ColumnDefinition.objects.create(
                project=project,
                name=col_name_normalized,
                col_type='select',
                order=idx,
                is_required=False,
                is_deletable=True
            )
            ColumnChoice.objects.bulk_create([
                ColumnChoice(column=col_obj, value=val, order=i)
                for i, val in enumerate(v for v in presets[col_name_normalized] if v)
            ])

        elif col_name_normalized in ['سن', 'سابقه درون سازمانی',
                                      'سابقه قبل از استخدام']:
            ColumnDefinition.objects.create(
                project=project,
                name=col_name_normalized,
                col_type='calculated',
                order=idx,
                is_required=False,
                is_deletable=False
            )

        elif (col_name_normalized in ['تاریخ تولد', 'تاریخ استخدام'] or col_name_normalized in BIRTHDAY_CALCULATED):
            ColumnDefinition.objects.create(
                project=project,
                name=col_name_normalized,
                col_type='date',
                order=idx,
                is_required=False,
                is_deletable=True
            )

        else:
            ColumnDefinition.objects.create(
                project=project,
                name=col_name_normalized,
                col_type='text',
                order=idx,
                is_required=False,
                is_deletable=True
            )

        # Auto-create the related calculated column right after its source column
        if col_name_normalized == 'تاریخ تولد':
            _insert_calculated_column('سن', 'تاریخ تولد')

        elif col_name_normalized == 'تاریخ استخدام':
            _insert_calculated_column('سابقه درون سازمانی', 'تاریخ استخدام')

        elif col_name_normalized in BIRTHDAY_CALCULATED:
            calc_name = BIRTHDAY_CALCULATED[col_name_normalized]
            if not ColumnDefinition.objects.filter(project=project, name=calc_name).exists():
                ColumnDefinition.objects.create(
                    project=project,
                    name=calc_name,
                    col_type='calculated',
                    order=idx + 0.5,
                    is_required=False,
                    is_deletable=False
                )

    # Import personnel rows
    added = 0
    updated = 0
    skipped = 0
    errors = []

    for _, row in df.iterrows():
        code = str(row.get('کد پرسنلی', '')).strip()
        first_name = normalize_persian_text(str(row.get('نام', '')).strip())
        last_name = normalize_persian_text(str(row.get('نام خانوادگی', '')).strip())

        if not code or not first_name or not last_name:
            skipped += 1
            continue

        # Note: extra must be defined before use (a previous bug was here)
        extra = {
            normalize_persian_text(col.strip()): normalize_persian_text(val)
            for col in dynamic_cols
            if (val := str(row.get(col, '')).strip()) and val != 'nan'
        }

        terminated_val = str(row.get('اتمام همکاری', '')).strip()
        is_terminated = terminated_val == 'اتمام همکاری'

        if is_terminated and 'تاریخ اتمام همکاری' not in extra:
            termination_date = str(row.get('تاریخ اتمام همکاری', '')).strip()
            if termination_date and termination_date != 'nan':
                extra['تاریخ اتمام همکاری'] = termination_date
            else:
                extra['تاریخ اتمام همکاری'] = jdatetime.datetime.now().strftime('%Y/%m/%d')

        try:
            person, created = Personnel.objects.update_or_create(
                project=project,
                personnel_code=code,
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'is_terminated': is_terminated,
                    'extra_data': extra
                }
            )
            if created:
                added += 1
            else:
                updated += 1

        except Exception as e:
            errors.append(f"کد {code}: {e}")
            skipped += 1

    recalculate_computed_columns()
    _clear_column_cache(project)
    return {
        'added': added,
        'updated': updated,
        'skipped': skipped,
        'errors': errors,
        'total': len(df)
    }, None


def recalculate_computed_columns():
    """Recompute all calculated columns (age, tenure, family ages) for every person."""
    project = _active_project()
    if project is None:
        return 0

    has_birth = ColumnDefinition.objects.filter(project=project, name='تاریخ تولد').exists()
    has_employ = ColumnDefinition.objects.filter(project=project, name='تاریخ استخدام').exists()
    has_age = ColumnDefinition.objects.filter(project=project, name='سن').exists()
    has_exp = ColumnDefinition.objects.filter(project=project, name='سابقه درون سازمانی').exists()

    if has_birth and not has_age:
        _insert_calculated_column('سن', 'تاریخ تولد')
        has_age = True

    if has_employ and not has_exp:
        _insert_calculated_column('سابقه درون سازمانی', 'تاریخ استخدام')
        has_exp = True

    # Family-member calculated columns
    for date_field, age_field in BIRTHDAY_CALCULATED.items():
        if ColumnDefinition.objects.filter(project=project, name=date_field).exists():
            if not ColumnDefinition.objects.filter(project=project, name=age_field).exists():
                ColumnDefinition.objects.create(
                    project=project,
                    name=age_field,
                    col_type='calculated',
                    order=ColumnDefinition.objects.filter(project=project).count(),
                    is_required=False,
                    is_deletable=False
                )

    # Update values via bulk_update
    persons_to_update = []
    for person in _personnel_qs():
        changed = False
        extra = person.extra_data

        if has_birth and has_age and extra.get('تاریخ تولد'):
            age = calculate_age(extra['تاریخ تولد'])
            if age is not None:
                extra['سن'] = age
                changed = True

        if has_employ and has_exp and extra.get('تاریخ استخدام'):
            exp = calculate_experience(extra['تاریخ استخدام'])
            if exp is not None:
                extra['سابقه درون سازمانی'] = exp
                changed = True

        new_extra = calculate_family_ages(extra.copy())
        if new_extra != extra:
            person.extra_data = new_extra
            changed = True

        if changed:
            persons_to_update.append(person)

    if persons_to_update:
        Personnel.objects.bulk_update(persons_to_update, ['extra_data'])

    _clear_column_cache(project)
    return len(persons_to_update)


def create_project_backup(project=None):
    """Create an Excel backup for one project - can be called independently of the thread-local active project (e.g. from cron)."""
    import os
    import pandas as pd

    project = project or _active_project()
    if project is None:
        return None, 'هیچ پروژه‌ای باز نیست'

    backup_dir = os.path.join('backups', f'project_{project.id}')
    os.makedirs(backup_dir, exist_ok=True)

    now = jdatetime.datetime.now()
    timestamp = now.strftime('%Y%m%d_%H%M%S')
    file_path = os.path.join(backup_dir, f'backup_{timestamp}.xlsx')

    try:
        columns = list(ColumnDefinition.objects.filter(project=project).order_by('order'))
        personnel_list = sort_personnel(list(Personnel.objects.filter(project=project)))
        rows, final_cols = _build_excel_rows(personnel_list, columns)

        df = pd.DataFrame(rows, columns=final_cols) if rows \
            else pd.DataFrame(columns=final_cols)

        buffer = _style_and_return_excel(df)
        with open(file_path, 'wb') as f:
            f.write(buffer.read())

    except Exception as e:
        return None, str(e)

    # Only the last 30 backups are kept for this project
    max_count = 30
    all_backups = sorted(f for f in os.listdir(backup_dir) if f.startswith('backup_'))
    if len(all_backups) > max_count:
        for old in all_backups[:len(all_backups) - max_count]:
            os.remove(os.path.join(backup_dir, old))

    return file_path, None


def get_project_backups_list(project=None):
    """List available Excel backups for a project, most recent first."""
    import os

    project = project or _active_project()
    if project is None:
        return []

    backup_dir = os.path.join('backups', f'project_{project.id}')
    if not os.path.exists(backup_dir):
        return []

    backups = []
    for f in sorted(os.listdir(backup_dir), reverse=True):
        if f.startswith('backup_') and f.endswith('.xlsx'):
            timestamp = f.replace('backup_', '').replace('.xlsx', '')
            try:
                dt = jdatetime.datetime.strptime(timestamp, '%Y%m%d_%H%M%S')
                label = dt.strftime('%Y/%m/%d - %H:%M:%S')
            except Exception:
                label = timestamp

            size = os.path.getsize(os.path.join(backup_dir, f))
            backups.append({
                'timestamp': timestamp,
                'label': label,
                'size': f"{round(size / 1024, 1)} KB"
            })

    return backups


def filter_personnel(filter_type: str, filter_value: str):
    """Filter personnel by a single simple criterion (birth month, experience range, location, or a date range)."""
    all_personnel = _personnel_qs()
    result = []

    if filter_type == 'birth_month':
        try:
            month = int(filter_value)
        except (ValueError, TypeError):
            return [], 'ماه نامعتبر است'

        for person in all_personnel:
            birth = person.extra_data.get('تاریخ تولد', '')
            if not birth:
                continue
            try:
                parts = birth.split('/')
                if len(parts) >= 2 and int(parts[1]) == month:
                    result.append(person)
            except Exception:
                continue

    elif filter_type == 'experience':
        ranges = {
            '0-5':   (0, 5),
            '5-10':  (5, 10),
            '10-15': (10, 15),
            '15-20': (15, 20),
            '20+':   (20, float('inf')),
        }

        if filter_value not in ranges:
            return [], 'بازه نامعتبر است'

        low, high = ranges[filter_value]

        for person in all_personnel:
            exp = person.extra_data.get('سابقه درون سازمانی', '')
            if not exp:
                continue
            try:
                if low <= float(exp) < high:
                    result.append(person)
            except (ValueError, TypeError):
                continue

    elif filter_type == 'location':
        for person in all_personnel:
            if person.extra_data.get('محل خدمت', '') == filter_value:
                result.append(person)

    elif filter_type in ['employment_date', 'termination_date', 'active_in_period']:
        try:
            parts = filter_value.split('|')
            if len(parts) != 2:
                return [], 'فرمت تاریخ نامعتبر است'

            from_date = jdatetime.datetime.strptime(parts[0].strip(), '%Y/%m/%d')
            to_date = jdatetime.datetime.strptime(parts[1].strip(), '%Y/%m/%d')

            if from_date > to_date:
                return [], 'تاریخ شروع باید قبل از تاریخ پایان باشد'

        except ValueError:
            return [], 'فرمت تاریخ اشتباه است (مثال: ۱۴۰۰/۰۱/۰۱)'

        if filter_type == 'employment_date':
            date_field = 'تاریخ استخدام'
            for person in all_personnel:
                date_str = person.extra_data.get(date_field, '')
                if not date_str:
                    continue
                try:
                    person_date = jdatetime.datetime.strptime(
                        date_str.strip(), '%Y/%m/%d'
                    )
                    if from_date <= person_date <= to_date:
                        result.append(person)
                except Exception:
                    continue

        elif filter_type == 'termination_date':
            for person in all_personnel:
                if not person.is_terminated:
                    continue
                date_str = person.extra_data.get('تاریخ اتمام همکاری', '')
                if not date_str:
                    continue
                try:
                    person_date = jdatetime.datetime.strptime(
                        date_str.strip(), '%Y/%m/%d'
                    )
                    if from_date <= person_date <= to_date:
                        result.append(person)
                except Exception:
                    continue

        elif filter_type == 'active_in_period':
            for person in all_personnel:
                employ_str = person.extra_data.get('تاریخ استخدام', '')
                if not employ_str:
                    continue
                try:
                    employ_date = jdatetime.datetime.strptime(
                        employ_str.strip(), '%Y/%m/%d'
                    )
                except Exception:
                    continue

                if not (from_date <= employ_date <= to_date):
                    continue

                if person.is_terminated:
                    term_str = person.extra_data.get('تاریخ اتمام همکاری', '')
                    if term_str:
                        try:
                            term_date = jdatetime.datetime.strptime(term_str.strip(), '%Y/%m/%d'
                            )
                            if from_date <= term_date <= to_date:
                                continue
                        except Exception:
                            pass

                result.append(person)

    return sort_personnel(result), None


def dynamic_filter(filters: dict) -> list:
    """Filter personnel by an arbitrary combination of column filters."""

    all_personnel = list(_personnel_qs())
    result = []

    exp_ranges = {
        '0-5':   (0, 5),
        '5-10':  (5, 10),
        '10-15': (10, 15),
        '15-20': (15, 20),
        '20+':   (20, float('inf')),
    }

    for person in all_personnel:
        match = True

        for col_name, selected_values in filters.items():

            if col_name == 'سابقه درون سازمانی':
                if selected_values not in exp_ranges:
                    match = False
                    break
                low, high = exp_ranges[selected_values]
                try:
                    exp = float(person.extra_data.get('سابقه درون سازمانی', 0) or 0)
                    if not (low <= exp < high):
                        match = False
                        break
                except (ValueError, TypeError):
                    match = False
                    break

            elif col_name == 'اتمام همکاری':
                val = 'اتمام همکاری' if person.is_terminated else 'فعال'
                if val not in selected_values:
                    match = False
                    break

            else:
                person_val = person.extra_data.get(col_name, '')
                if not person_val or person_val not in selected_values:
                    match = False
                    break

        if match:
            result.append(person)

    return sort_personnel(result)


def get_date_reminders():
    """
    Reminders for every Jalali date column.
    Every date is announced one day early ('فردا').
    Birthday fields also get the birthday marker and age.
    """

    project = _active_project()
    if project is None:
        return []

    today = jdatetime.datetime.now()
    tomorrow = today + jdatetime.timedelta(days=1)

    # All columns explicitly defined as date
    date_columns = set(
        ColumnDefinition.objects.filter(
            project=project,
            col_type='date'
        ).values_list('name', flat=True)
    )

    # Keep birthday fields working even in older projects where
    # they may have been incorrectly stored as text.
    birthday_field_names = {
        'تاریخ تولد',
        *BIRTHDAY_CALCULATED.keys()
    }

    date_columns.update(birthday_field_names)

    reminders = []

    for person in _personnel_qs().filter(is_terminated=False):
        full_name = f"{person.first_name} {person.last_name}"

        for field in date_columns:
            date_str = person.extra_data.get(field, '')

            if not date_str:
                continue

            try:
                parts = str(date_str).strip().split('/')

                if len(parts) != 3:
                    continue

                month = int(parts[1])
                day = int(parts[2])

                # Only tomorrow
                if month != tomorrow.month or day != tomorrow.day:
                    continue

                is_birthday = field in birthday_field_names

                if is_birthday:
                    birth_year = int(parts[0])
                    age = tomorrow.year - birth_year

                    if field == 'تاریخ تولد':
                        msg = (
                            f"فردا تولد {full_name} است | "
                            f"تاریخ تولد: {date_str} | "
                            f"سن: {age} سال"
                        )
                    else:
                        relation = BIRTHDAY_CALCULATED[field].replace('سن ', '')

                        msg = (
                            f"فردا تولد {relation} {full_name} است | "
                            f"تاریخ تولد: {date_str} | "
                            f"سن: {age} سال"
                        )

                    reminders.append({
                        'message': msg,
                        'name': full_name,
                        'field': field,
                        'date': date_str,
                        'age': age,
                        'is_birthday': True,
                        'is_early': True,
                    })

                else:
                    msg = (
                        f"یادآوری: فردا سالگرد «{field}» "
                        f"برای {full_name} است | تاریخ: {date_str}"
                    )

                    reminders.append({
                        'message': msg,
                        'name': full_name,
                        'field': field,
                        'date': date_str,
                        'is_birthday': False,
                        'is_early': True,
                    })

            except (ValueError, TypeError):
                continue

    return reminders

def get_location_stats():
    """Count active personnel by work location (head office vs. site)."""
    project = _active_project()
    if project is None:
        return {'office': 0, 'site': 0}

    office = 0
    site = 0

    for person in _personnel_qs().filter(is_terminated=False).only('extra_data'):
        location = person.extra_data.get('محل خدمت', '')
        if location == 'دفتر مرکزی':
            office += 1
        elif location == 'سایت':
            site += 1

    return {'office': office, 'site': site}
