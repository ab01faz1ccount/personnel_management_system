# personnel/views.py
import json
import os
import re
import zipfile
import jdatetime

from io import BytesIO
from django.shortcuts import render, redirect
from django.urls import reverse
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST, require_GET
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
import openpyxl
from openpyxl.styles import Alignment

from .models import Personnel, ColumnDefinition, ColumnChoice, Project
from .current_project import set_current_project
from . import services



EXCEL_CONTENT_TYPE = (
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
)
BASE_KEYS = {'personnel_code', 'first_name', 'last_name', 'is_terminated'}
LOGIN_URL = '/login/'


def _parse_json_body(request):
    """Parse the JSON request body - shared by all POST views."""
    try:
        return json.loads(request.body), None
    except json.JSONDecodeError:
        return None, JsonResponse(
            {'success': False, 'error': 'داده نامعتبر است'}, status=400
        )


def _switch_project(request, project):
    """
    Switch this user's active project: both in the session (for later requests)
    and in the thread-local (so other services see it immediately within this same request).
    """
    request.session['active_project_id'] = project.id
    set_current_project(project)


def _excel_response(buffer, filename: str) -> HttpResponse:
    """Wrap an Excel buffer in an HttpResponse with a sanitized filename."""
    
    filename = re.sub(r'[\\/*?:"<>|]', '', filename) or 'export'
    response = HttpResponse(buffer.getvalue(), content_type=EXCEL_CONTENT_TYPE)
    response['Content-Disposition'] = f'attachment; filename="{filename}.xlsx"'
    return response


def _build_personnel_row(person, columns) -> dict:
    """Build one personnel row for JSON output - shared by several views."""
    return {
        'code': person.personnel_code,
        'first_name': person.first_name,
        'last_name': person.last_name,
        'is_terminated': person.is_terminated,
        'extra': {col.name: person.extra_data.get(col.name, '') for col in columns}
    }


def _build_form_fields(columns, person=None) -> list:
    """
    Build the fields for the add/edit personnel form - shared by personnel_add and personnel_edit.
    If person is given → edit mode (fields are pre-filled with current values).
    If person is None → add mode.
    """
    is_edit = person is not None

    fields = [
        {
            'name': 'personnel_code',
            'label': 'کد پرسنلی',
            'type': 'text',
            'value': person.personnel_code if is_edit else '',
            'required': True,
            'readonly': is_edit,
            'choices': []
        },
        {
            'name': 'first_name',
            'label': 'نام',
            'type': 'text',
            'value': person.first_name if is_edit else '',
            'required': True,
            'readonly': False,
            'choices': []
        },
        {
            'name': 'last_name',
            'label': 'نام خانوادگی',
            'type': 'text',
            'value': person.last_name if is_edit else '',
            'required': True,
            'readonly': False,
            'choices': []
        },
    ]

    for col in columns:
        if col.name in ['اتمام همکاری', 'is_terminated']:
            continue
        if col.col_type == 'calculated' and col.name != 'سابقه قبل از استخدام':
            if is_edit:
                val = person.extra_data.get(col.name, '') if is_edit else ''
                if val:
                    fields.append({
                        'name': col.name,
                        'label': col.name,
                        'type': 'calculated',
                        'value': val,
                        'readonly': True,
                        'required': False,
                        'choices': []
                    })
            continue

        field = {
            'name': col.name,
            'label': col.name,
            'type': 'number' if col.name == 'سابقه قبل از استخدام' else col.col_type,
            'value': person.extra_data.get(col.name, '') if is_edit else '',
            'required': col.is_required,
            'readonly': False,
            'choices': []
        }

        if col.col_type == 'select':
            field['choices'] = list(col.choices.values_list('value', flat=True))

        fields.append(field)

    fields.append({
        'name': 'is_terminated',
        'label': 'اتمام همکاری',
        'type': 'checkbox',
        'value': person.is_terminated if is_edit else False,
        'required': False,
        'readonly': False,
        'choices': []
    })

    return fields



@login_required(login_url=LOGIN_URL)
def dashboard(request):
    """Render the dashboard for the currently active project."""
    project_id = request.session.get('active_project_id')
    project = Project.objects.filter(pk=project_id).first() if project_id else None

    if project is None:
        request.session.pop('active_project_id', None)
        return redirect('home')

    all_personnel = services.get_all_personnel()

    total = all_personnel.count()
    active = all_personnel.filter(is_terminated=False).count()

    context = {
        'project': project,
        'columns': services.get_all_columns(),
        'stats': {
            'total': active,
            'active': active,
            'terminated': total - active,
        },
        'location_stats': services.get_location_stats(),
    }
    return render(request, 'personnel/dashboard.html', context)



@login_required(login_url=LOGIN_URL)
def home(request):
    """Render the home page: recent projects and recent activity, with Jalali-formatted dates."""
    projects = services.list_recent_projects(limit=10)
    for p in projects:
        p.last_opened_jalali = jdatetime.datetime.fromgregorian(
            datetime=p.last_opened_at
        ).strftime('%Y/%m/%d - %H:%M')

    recent_activity = services.get_recent_activity(limit=5)
    for log in recent_activity:
        log.created_jalali = jdatetime.datetime.fromgregorian(
            datetime=log.created_at
        ).strftime('%Y/%m/%d - %H:%M')

    return render(request, 'personnel/home.html', {
        'projects': projects,
        'recent_activity': recent_activity,
    })


@login_required(login_url=LOGIN_URL)
@require_GET
def activity_log_full(request):
    """Return the last 50 activity log entries as JSON."""
    logs = services.get_recent_activity(limit=50)
    data = [
        {
            'user': log.user.username if log.user else 'نامشخص',
            'project': log.project.name,
            'action': log.get_action_display(),
            'description': log.description,
            'date': jdatetime.datetime.fromgregorian(datetime=log.created_at).strftime('%Y/%m/%d - %H:%M'),
        }
        for log in logs
    ]
    return JsonResponse({'success': True, 'logs': data})


@login_required(login_url=LOGIN_URL)
@require_POST
def project_create(request):
    """Create a new project (from the Home page), switch to it, and add any selected preset columns."""
    body, err = _parse_json_body(request)
    if err:
        return err

    name = body.get('name', '').strip()
    project, error = services.create_project(name)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    _switch_project(request, project)

    selected_presets = body.get('presets', [])
    if selected_presets:
        services.add_preset_columns(selected_presets)

    return JsonResponse({'success': True, 'project_id': project.id})


@login_required(login_url=LOGIN_URL)
@require_POST
def project_open(request, project_id):
    """Switch the active project to an existing one."""
    project, error = services.open_project(project_id)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=404)

    _switch_project(request, project)
    return JsonResponse({'success': True})


@login_required(login_url=LOGIN_URL)
@require_POST
def project_rename(request, project_id):
    """Rename an existing project."""
    body, err = _parse_json_body(request)
    if err:
        return err

    project, error = services.rename_project(project_id, body.get('name', ''))
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)
    return JsonResponse({'success': True, 'name': project.name})


@login_required(login_url=LOGIN_URL)
@require_POST
def project_delete(request, project_id):
    """Delete a project, clearing the session if it was the active one."""
    ok, error = services.delete_project(project_id)
    if not ok:
        return JsonResponse({'success': False, 'error': error}, status=404)

    # If this user's active project was the one just deleted, clear it from the session
    if request.session.get('active_project_id') == project_id:
        request.session.pop('active_project_id', None)
        set_current_project(None)

    return JsonResponse({'success': True})


@login_required(login_url=LOGIN_URL)
def personnel_add(request):
    """Show the add-personnel form (GET) or create a new personnel record (POST)."""
    if request.method == 'GET':
        columns = services.get_all_columns()
        return JsonResponse({'fields': _build_form_fields(columns)})

    body, err = _parse_json_body(request)
    if err:
        return err

    data = {
        'personnel_code': body.get('personnel_code', ''),
        'first_name': body.get('first_name', ''),
        'last_name': body.get('last_name', ''),
        'is_terminated': body.get('is_terminated', False),
        'extra': {k: v for k, v in body.items() if k not in BASE_KEYS}
    }

    person, error = services.add_personnel(data)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    return JsonResponse({
        'success': True,
        'message': f"پرسنل {person.first_name} {person.last_name} با موفقیت اضافه شد"
    })


@login_required(login_url=LOGIN_URL)
def personnel_edit(request, code):
    """Show the edit-personnel form (GET) or apply the submitted changes (POST)."""
    person = services.get_personnel_by_code(code)
    if person is None:
        return JsonResponse({'success': False, 'error': 'پرسنل یافت نشد'}, status=404)

    if request.method == 'GET':
        columns = services.get_all_columns()
        return JsonResponse({
            'success': True,
            'code': person.personnel_code,
            'fields': _build_form_fields(columns, person)
        })

    elif request.method == 'POST':
        body, err = _parse_json_body(request)
        if err:
            return err
    
        data = {
            'first_name': body.get('first_name', ''),
            'last_name': body.get('last_name', ''),
            'is_terminated': body.get('is_terminated', False),
            'extra': {k: v for k, v in body.items() if k not in BASE_KEYS}
        }
    
        termination_date = body.get('termination_date', '')
        if termination_date:
            data['extra']['تاریخ اتمام همکاری'] = termination_date
    
        person, error = services.update_personnel(code, data)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
    
        return JsonResponse({
            'success': True,
            'message': f"اطلاعات {person.first_name} {person.last_name} بروزرسانی شد"
        })


@login_required(login_url=LOGIN_URL)
def personnel_detail(request, code):
    """Return a read-only detail view of one personnel record as JSON."""
    person = services.get_personnel_by_code(code)
    if person is None:
        return JsonResponse({'success': False, 'error': 'پرسنل یافت نشد'}, status=404)

    columns = services.get_all_columns()

    fields = [
        {'label': 'کد پرسنلی', 'value': person.personnel_code, 'type': 'text'},
        {'label': 'نام', 'value': person.first_name, 'type': 'text'},
        {'label': 'نام خانوادگی', 'value': person.last_name, 'type': 'text'},
    ]

    for col in columns:
        val = person.extra_data.get(col.name, '')
        if val:
            fields.append({'label': col.name, 'value': val, 'type': col.col_type})

    fields.append({
        'label': 'اتمام همکاری',
        'value': 'بله' if person.is_terminated else 'خیر',
        'type': 'checkbox'
    })

    return JsonResponse({
        'success': True,
        'person': {
            'code': person.personnel_code,
            'full_name': f"{person.first_name} {person.last_name}",
            'fields': fields
        }
    })


@login_required(login_url=LOGIN_URL)
@require_POST
def personnel_delete(request, code):
    """Delete one personnel record."""
    success, error = services.delete_personnel(code)
    if not success:
        return JsonResponse({'success': False, 'error': error}, status=404)
    return JsonResponse({'success': True, 'message': f"پرسنل با کد {code} حذف شد"})


@login_required(login_url=LOGIN_URL)
@require_GET
def personnel_list(request):
    """Return all personnel (sorted) as JSON."""
    columns = list(services.get_all_columns())
    sorted_personnel = services.sort_personnel(
        list(services.get_all_personnel())
    )

    data = [
        {
            'personnel_code': p.personnel_code,
            'first_name': p.first_name,
            'last_name': p.last_name,
            'is_terminated': p.is_terminated,
            'extra': {col.name: p.extra_data.get(col.name, '') for col in columns}
        }
        for p in sorted_personnel
    ]

    return JsonResponse({'personnel': data})


@login_required(login_url=LOGIN_URL)
@require_GET
def search(request):
    """Search personnel by code or name and return matches as JSON."""
    query = request.GET.get('q', '').strip()
    search_by = request.GET.get('search_by', 'code')

    if not query:
        return JsonResponse({'success': True, 'results': [], 'count': 0})

    results = services.search_personnel(query, search_by)
    columns = list(services.get_all_columns())

    data = [_build_personnel_row(p, columns) for p in results]

    return JsonResponse({
        'success': True,
        'results': data,
        'count': len(data),
        'columns': [{'name': col.name, 'type': col.col_type} for col in columns]
    })


@login_required(login_url=LOGIN_URL)
def personnel_profile(request, code):
    """Render a personnel member's public profile page."""
    person = services.get_personnel_by_code(code)
    if person is None:
        return HttpResponse('پرسنل یافت نشد', status=404)

    columns = services.get_all_columns()
    existing_names = {col.name for col in columns}

    department_candidates = ['واحد', 'واحد سازمانی', 'واحد کاری']
    position_candidates = ['سمت', 'عنوان شغلی', 'سمت شغلی', 'عنوان شغل']

    department_field = next((n for n in department_candidates if n in existing_names), None)
    position_field = next((n for n in position_candidates if n in existing_names), None)

    top_card_fields = {f for f in [department_field, position_field] if f}

    fields = [
        {'label': 'کد پرسنلی', 'value': person.personnel_code, 'type': 'text'},
        {'label': 'نام', 'value': person.first_name, 'type': 'text'},
        {'label': 'نام خانوادگی', 'value': person.last_name, 'type': 'text'},
    ]

    for col in columns:
        if col.name in top_card_fields:
            continue
        fields.append({
            'label': col.name,
            'value': person.extra_data.get(col.name, ''),
            'type': col.col_type
        })

    fields.append({
        'label': 'اتمام همکاری',
        'value': 'بله' if person.is_terminated else 'خیر',
        'type': 'text'
    })

    if person.is_terminated:
        fields.append({
            'label': 'تاریخ اتمام همکاری',
            'value': person.extra_data.get('تاریخ اتمام همکاری', ''),
            'type': 'text'
        })

    return render(request, 'personnel/profile.html', {
        'person': person,
        'fields': fields,
        'full_name': f"{person.first_name} {person.last_name}",
        'personnel_code': person.personnel_code,
        'department': person.extra_data.get(department_field, '') if department_field else '',
        'position': person.extra_data.get(position_field, '') if position_field else '',
        'photo_url': person.photo.url if person.photo else None,
        'photo_upload_url': reverse('upload_employee_photo', args=[person.personnel_code]),
    })


@login_required(login_url=LOGIN_URL)
@require_POST
def upload_employee_photo(request, code):
    """Upload/replace a personnel photo, with file-type and size validation."""
    person = services.get_personnel_by_code(code)
    if person is None:
        return JsonResponse({'success': False, 'error': 'پرسنل یافت نشد'}, status=404)

    photo = request.FILES.get('photo')
    if not photo:
        return JsonResponse({'success': False, 'error': 'فایلی ارسال نشده'}, status=400)

    allowed_types = ['image/jpeg', 'image/png', 'image/webp']
    if photo.content_type not in allowed_types:
        return JsonResponse({'success': False, 'error': 'فقط تصویر JPG یا PNG مجاز است'}, status=400)

    if photo.size > 5 * 1024 * 1024:
        return JsonResponse({'success': False, 'error': 'حجم عکس نباید بیشتر از ۵ مگابایت باشد'}, status=400)

    if person.photo:
        person.photo.delete(save=False)

    person.photo = photo
    person.save(update_fields=['photo'])

    return JsonResponse({'success': True, 'photo_url': person.photo.url})


@login_required(login_url=LOGIN_URL)
def manage_columns(request):
    """List columns and available presets (GET), or add a preset/custom column (POST)."""
    if request.method == 'GET':
        columns = list(services.get_all_columns())
        presets = services.get_preset_columns()
        protected = ['کد پرسنلی', 'نام', 'نام خانوادگی', 'اتمام همکاری']

        existing_names = {
            services.normalize_persian_text(col.name) for col in columns
        }
        available_presets = {
            name: values for name, values in presets.items()
            if services.normalize_persian_text(name) not in existing_names
        }

        columns_data = [
            {
                'name': col.name,
                'type': col.col_type,
                'is_deletable': col.is_deletable,
                'is_required': col.is_required,
                'choices': list(col.choices.values_list('value', flat=True))
                           if col.col_type == 'select' else []
            }
            for col in columns
        ]

        return JsonResponse({
            'success': True,
            'columns': columns_data,
            'protected': protected,
            'available_presets': available_presets,
            'column_types': [
                {'value': 'text',     'label': 'متن'},
                {'value': 'number',   'label': 'عدد'},
                {'value': 'date',     'label': 'تاریخ شمسی'},
                {'value': 'checkbox', 'label': 'انتخابی'},
                {'value': 'select',   'label': 'گزینه‌ای'},
            ]
        })

    body, err = _parse_json_body(request)
    if err:
        return err

    action = body.get('action', '')

    if action == 'add_presets':
        selected = body.get('presets', [])
        if not selected:
            return JsonResponse(
                {'success': False, 'error': 'هیچ ستونی انتخاب نشده'}, status=400
            )
        added, skipped = services.add_preset_columns(selected)
        return JsonResponse({
            'success': True,
            'message': f"{len(added)} ستون اضافه شد",
            'added': added,
            'skipped': skipped
        })

    if action == 'add_column':
        column, error = services.add_column(
            body.get('name', ''),
            body.get('col_type', 'text'),
            body.get('choices', [])
        )
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
        return JsonResponse({'success': True, 'message': f"ستون '{column.name}' اضافه شد"})

    return JsonResponse({'success': False, 'error': 'action نامعتبر است'}, status=400)


@login_required(login_url=LOGIN_URL)
@require_POST
def delete_column(request):
    """Delete a column definition by name."""
    body, err = _parse_json_body(request)
    if err:
        return err

    name = body.get('name', '').strip()
    if not name:
        return JsonResponse({'success': False, 'error': 'نام ستون ارسال نشده'}, status=400)

    success, error = services.delete_column(name)
    if not success:
        return JsonResponse({'success': False, 'error': error}, status=400)

    return JsonResponse({'success': True, 'message': f"ستون '{name}' حذف شد"})


@login_required(login_url=LOGIN_URL)
@require_POST
def reorder_columns(request):
    """Persist a new column display order."""
    body, err = _parse_json_body(request)
    if err:
        return err

    success, error = services.reorder_columns(body.get('columns', []))
    if not success:
        return JsonResponse({'success': False, 'error': error}, status=400)

    return JsonResponse({'success': True, 'message': 'ترتیب ستون‌ها آپدیت شد'})



@login_required(login_url=LOGIN_URL)
def analyze(request):
    """Return aggregate personnel statistics as JSON."""
    result = services.analyze_personnel()
    if result is None:
        return JsonResponse(
            {'success': False, 'error': 'هیچ داده‌ای برای تحلیل وجود ندارد'}
        )

    return JsonResponse({
        'success': True,
        'total': result['total'],
        'sections': result['sections'],
        'avg_age': result.get('avg_age'),
        'avg_experience': result.get('avg_experience'),
        'experience_distribution': result.get('experience_distribution', {}),
    })


@login_required(login_url=LOGIN_URL)
def analyze_page(request):
    """Render the analytics page."""
    result = services.analyze_personnel()
    if result is None:
        return render(request, 'personnel/analyze.html', {'no_data': True})

    return render(request, 'personnel/analyze.html', {
        'no_data': False,
        'result': result,
        'result_json': json.dumps(result, ensure_ascii=False)
    })


@login_required(login_url=LOGIN_URL)
def edit_all_page(request):
    """Render the bulk 'edit all' spreadsheet-like page."""
    columns = list(services.get_all_columns())
    has_radif = any(col.name == 'ردیف' for col in columns)

    ordered_cols = []
    if has_radif:
        ordered_cols.append({'name': 'ردیف', 'type': 'text', 'choices': []})

    for col in columns:
        if col.name == 'ردیف':
            continue
        col_info = {
            'name': col.name,
            'type': col.col_type,
            'choices': list(col.choices.values_list('value', flat=True))
                       if col.col_type == 'select' else []
        }
        ordered_cols.append(col_info)

    personnel_list = services.sort_personnel(
        list(services.get_all_personnel())
    )

    return render(request, 'personnel/edit_all.html', {
        'columns': ordered_cols,
        'columns_json': json.dumps(ordered_cols, ensure_ascii=False),
        'personnel': personnel_list,
        'has_radif': has_radif,
    })


@login_required(login_url=LOGIN_URL)
@require_POST
def cell_update(request):
    """Apply a single cell edit from the bulk-edit page, recalculating any dependent fields."""
    body, err = _parse_json_body(request)
    if err:
        return err

    code = body.get('code')
    field = body.get('field')
    value = body.get('value')

    if not code or not field:
        return JsonResponse({'success': False, 'error': 'اطلاعات ناقص است'}, status=400)

    person = services.get_personnel_by_code(code)
    if person is None:
        return JsonResponse({'success': False, 'error': 'پرسنل یافت نشد'}, status=404)

    if field == 'first_name':
        person.first_name = services.normalize_persian_text(value)

    elif field == 'last_name':
        person.last_name = services.normalize_persian_text(value)

    elif field == 'is_terminated':
        new_status = value in [True, 'true', 'True', '1']
        if not new_status and person.is_terminated:
            person.extra_data.pop('تاریخ اتمام همکاری', None)
        person.is_terminated = new_status
    
    elif field == 'termination_date':
        person.extra_data['تاریخ اتمام همکاری'] = str(value)
        person.save()
        services.log_activity(
            'edit_bulk',
            f"{person.personnel_code} - {person.first_name} {person.last_name} (تاریخ اتمام همکاری) از طریق ویرایش کل تغییر کرد"
        )
        services.auto_save_excel()
        return JsonResponse({'success': True})

    else:
        extra = person.extra_data.copy()
        extra[field] = services.normalize_persian_text(str(value)) \
            if isinstance(value, str) else value

        if field == 'تاریخ تولد':
            age = services.calculate_age(value)
            if age is not None:
                extra['سن'] = age

        if field == 'تاریخ استخدام':
            exp = services.calculate_experience(value)
            if exp is not None:
                extra['سابقه درون سازمانی'] = exp

        if field in services.BIRTHDAY_CALCULATED:
            extra = services.calculate_family_ages(extra)

        person.extra_data = extra

    person.save()
    services.log_activity(
        'edit_bulk',
        f"{person.personnel_code} - {person.first_name} {person.last_name} ({field}) از طریق ویرایش کل تغییر کرد"
    )
    services.auto_save_excel()

    return JsonResponse({'success': True})



@login_required(login_url=LOGIN_URL)
def import_excel(request):
    """Import personnel from an uploaded Excel file, optionally into a brand-new project."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'روش نامعتبر'}, status=405)

    if 'file' not in request.FILES:
        return JsonResponse({'success': False, 'error': 'فایلی انتخاب نشده'}, status=400)

    file = request.FILES['file']
    if not file.name.endswith('.xlsx'):
        return JsonResponse(
            {'success': False, 'error': 'فقط فایل xlsx قابل قبول است'}, status=400
        )

    # If this request came from the Home page, first create a new project named after the file
    if request.POST.get('create_new_project') == '1':
        project_name = os.path.splitext(file.name)[0]
        project, error = services.create_project(project_name)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)
        _switch_project(request, project)

    result, error = services.import_from_excel(file)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    return JsonResponse({
        'success': True,
        'message': f"وارد شد: {result['added']} جدید، {result['updated']} بروزرسانی، {result['skipped']} رد شد",
        'details': result
    })


@login_required(login_url=LOGIN_URL)
def download_excel(request):
    """Download all personnel as an Excel file."""
    filename = request.GET.get('filename', 'personnel_data').strip()
    buffer = services.export_to_excel()
    return _excel_response(buffer, filename)


@login_required(login_url=LOGIN_URL)
def transfer_columns(request):
    """List columns for export (GET), or export selected columns to Excel, optionally removing them from personnel in 'move' mode (POST)."""
    if request.method == 'GET':
        columns = list(services.get_all_columns())
        has_radif = any(col.name == 'ردیف' for col in columns)

        result_cols = []
        if has_radif:
            result_cols.append({'name': 'ردیف', 'type': 'text'})

        for name in ['کد پرسنلی', 'نام', 'نام خانوادگی']:
            result_cols.append({'name': name, 'type': 'text'})

        for col in columns:
            if col.name != 'ردیف':
                result_cols.append({'name': col.name, 'type': col.col_type})

        result_cols.append({'name': 'اتمام همکاری', 'type': 'checkbox'})

        return JsonResponse({'success': True, 'columns': result_cols})

    body, err = _parse_json_body(request)
    if err:
        return err

    selected_columns = body.get('columns', [])
    mode = body.get('mode', 'copy')
    filename = body.get('filename', 'personnel_export')

    rows, error = services.export_columns_data(selected_columns, mode)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "پرسنل"
    ws.append(selected_columns)

    for row in rows:
        ws.append([row.get(col, '') for col in selected_columns])

    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(horizontal='right', vertical='center')

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    return _excel_response(buffer, filename)


@login_required(login_url=LOGIN_URL)
def filter_personnel(request):
    """Return the available filter definitions (GET), or apply a simple filter and return/download results (POST)."""
    if request.method == 'GET':
        filter_type = request.GET.get('type', '')
        filter_value = request.GET.get('value', '')

        if not filter_type or not filter_value:
            return JsonResponse(
                {'success': False, 'error': 'پارامترهای فیلتر ناقص است'}, status=400
            )

        results, error = services.filter_personnel(filter_type, filter_value)
        if error:
            return JsonResponse({'success': False, 'error': error}, status=400)

        columns = list(services.get_all_columns())
        data = [_build_personnel_row(p, columns) for p in results]

        return JsonResponse({
            'success': True,
            'results': data,
            'count': len(data),
            'columns': [{'name': col.name, 'type': col.col_type} for col in columns]
        })

    body, err = _parse_json_body(request)
    if err:
        return err

    filter_type = body.get('type', '')
    filter_value = body.get('value', '')
    filename = body.get('filename', 'filtered_personnel')

    results, error = services.filter_personnel(filter_type, filter_value)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    if not results:
        return JsonResponse(
            {'success': False, 'error': 'هیچ نتیجه‌ای برای دانلود وجود ندارد'}, status=400
        )

    buffer = services.export_filtered_to_excel(results)
    return _excel_response(buffer, filename)


@login_required(login_url=LOGIN_URL)
def dynamic_report(request):
    """Return available dynamic filter options (GET), or apply a combination of column filters (POST)."""

    if request.method == 'GET':
        columns = list(services.get_all_columns())
        filters = []

        for col in columns:
            if col.col_type == 'select':
                choices = list(col.choices.values_list('value', flat=True))
                if choices:
                    filters.append({
                        'name': col.name,
                        'type': 'select',
                        'choices': choices
                    })

        if any(col.name == 'سابقه درون سازمانی' for col in columns):
            filters.append({
                'name': 'سابقه درون سازمانی',
                'type': 'range',
                'choices': [
                    {'value': '0-5',   'label': 'کمتر از ۵ سال'},
                    {'value': '5-10',  'label': 'بین ۵ تا ۱۰ سال'},
                    {'value': '10-15', 'label': 'بین ۱۰ تا ۱۵ سال'},
                    {'value': '15-20', 'label': 'بین ۱۵ تا ۲۰ سال'},
                    {'value': '20+',   'label': 'بالای ۲۰ سال'},
                ]
            })

        filters.append({
            'name': 'اتمام همکاری',
            'type': 'select',
            'choices': ['فعال', 'اتمام همکاری']
        })

        return JsonResponse({'success': True, 'filters': filters})

    body, err = _parse_json_body(request)
    if err:
        return err

    action = body.get('action', 'filter')
    raw_filters = body.get('filters', {})

    if not raw_filters:
        return JsonResponse(
            {'success': False, 'error': 'هیچ فیلتری انتخاب نشده'},
            status=400
        )

    results = services.dynamic_filter(raw_filters)
    columns = list(services.get_all_columns())

    if action == 'download':
        filename = body.get('filename', 'dynamic_report')
        buffer = services.export_filtered_to_excel(results)
        return _excel_response(buffer, filename)

    data = [_build_personnel_row(p, columns) for p in results]

    return JsonResponse({
        'success': True,
        'results': data,
        'count': len(data),
        'columns': [{'name': col.name, 'type': col.col_type} for col in columns]
    })


@login_required(login_url=LOGIN_URL)
@require_GET
def api_get_columns(request):
    """Return column names/types, excluding the internal row-number ('ردیف') column."""
    return JsonResponse({
        'columns': [
            {'name': col.name, 'type': col.col_type}
            for col in services.get_all_columns()
            if col.name != 'ردیف'
        ]
    })


@login_required(login_url=LOGIN_URL)
@require_GET
def birthday_notifications(request):
    """Return today's/tomorrow's date-based reminders (birthdays and other date columns)."""
    notifications = services.get_date_reminders()
    return JsonResponse({
        'success': True,
        'notifications': notifications,
        'count': len(notifications)
    })



@login_required(login_url=LOGIN_URL)
@require_POST
def backup_now(request):
    """Trigger an immediate Excel backup of the active project."""
    project = Project.objects.filter(pk=request.session.get('active_project_id')).first()
    if project is None:
        return JsonResponse({'success': False, 'error': 'هیچ پروژه‌ای باز نیست'}, status=400)

    path, error = services.create_project_backup(project)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=500)
    return JsonResponse({'success': True, 'message': 'بکاپ این فایل با موفقیت گرفته شد'})


@login_required(login_url=LOGIN_URL)
@require_GET
def backup_list(request):
    """List available backups for the active project."""
    project = Project.objects.filter(pk=request.session.get('active_project_id')).first()
    if project is None:
        return JsonResponse({'success': False, 'error': 'هیچ پروژه‌ای باز نیست'}, status=400)

    return JsonResponse({
        'success': True,
        'backups': services.get_project_backups_list(project)
    })


@login_required(login_url=LOGIN_URL)
def backup_download(request, timestamp):
    """Download a specific backup file by timestamp."""
    project = Project.objects.filter(pk=request.session.get('active_project_id')).first()
    if project is None:
        return JsonResponse({'success': False, 'error': 'هیچ پروژه‌ای باز نیست'}, status=400)

    timestamp = re.sub(r'[^0-9_]', '', timestamp)  # prevent path traversal
    backup_dir = os.path.join('backups', f'project_{project.id}')
    file_path = os.path.join(backup_dir, f'backup_{timestamp}.xlsx')

    if not os.path.exists(file_path):
        return JsonResponse({'success': False, 'error': 'بکاپ یافت نشد'}, status=404)

    with open(file_path, 'rb') as f:
        response = HttpResponse(f.read(), content_type=EXCEL_CONTENT_TYPE)

    safe_name = re.sub(r'[\\/*?:"<>|]', '', project.name) or 'backup'
    response['Content-Disposition'] = f'attachment; filename="{safe_name}_{timestamp}.xlsx"'
    return response



@login_required(login_url=LOGIN_URL)
def new_file(request):
    """List available presets (GET), or create a new project ('file') with selected presets (POST)."""
    if request.method == 'GET':
        return JsonResponse({'presets': list(services.get_preset_columns().keys())})

    body, err = _parse_json_body(request)
    if err:
        return err

    name = body.get('name', '').strip()
    if not name:
        return JsonResponse(
            {'success': False, 'error': 'نام فایل نمی‌تواند خالی باشد'}, status=400
        )

    project, error = services.create_project(name)
    if error:
        return JsonResponse({'success': False, 'error': error}, status=400)

    _switch_project(request, project)

    selected = body.get('presets', [])
    if selected:
        services.add_preset_columns(selected)

    return JsonResponse({
        'success': True,
        'message': f"فایل «{project.name}» ایجاد شد. {len(selected)} ستون پیش‌فرض اضافه شد."
    })


@login_required(login_url=LOGIN_URL)
@require_POST
def recalculate(request):
    """Recalculate all computed columns (age, tenure, etc.) on demand."""
    updated = services.recalculate_computed_columns()
    return JsonResponse({
        'success': True,
        'message': f"سن و سابقه {updated} نفر بروزرسانی شد"
    })


def login_page(request):
    """Render the login form (GET) or authenticate the user (POST); tolerates Arabic/Persian character variants in the username."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        body, err = _parse_json_body(request)
        if err:
            return err
        username = services.normalize_persian_text(
            body.get('username', '').strip()
        )
        password = body.get('password', '').strip()
        from django.contrib.auth.models import User
        user = authenticate(request, username=username, password=password)

        if user is None:
            for u in User.objects.all():
                if services.normalize_persian_text(u.username) == username:
                    user = authenticate(
                        request, username=u.username, password=password
                    )
                    if user:
                        break

        if user is not None:
            login(request, user)
            return JsonResponse({'success': True})

        return JsonResponse(
            {'success': False, 'error': 'نام کاربری یا رمز عبور اشتباه است'},
            status=401
        )

    return render(request, 'personnel/login.html')


def logout_page(request):
    """Log the current user out."""
    logout(request)
    return redirect('login')


@login_required(login_url=LOGIN_URL)
def change_password(request):
    """Render the change-password form (GET) or apply the new password (POST)."""
    if request.method == 'GET':
        return render(request, 'personnel/change_password.html')

    body, err = _parse_json_body(request)
    if err:
        return err

    old_password = body.get('old_password', '')
    new_password = body.get('new_password', '')
    confirm_password = body.get('confirm_password', '')

    if not all([old_password, new_password, confirm_password]):
        return JsonResponse(
            {'success': False, 'error': 'همه فیلدها را پر کنید'}, status=400
        )

    if new_password != confirm_password:
        return JsonResponse(
            {'success': False, 'error': 'رمز جدید و تکرار آن یکسان نیستند'}, status=400
        )

    if len(new_password) < 8:
        return JsonResponse(
            {'success': False, 'error': 'رمز جدید باید حداقل ۸ کاراکتر باشد'}, status=400
        )

    if not request.user.check_password(old_password):
        return JsonResponse(
            {'success': False, 'error': 'رمز فعلی اشتباه است'}, status=400
        )

    request.user.set_password(new_password)
    request.user.save()
    login(request, request.user)

    return JsonResponse({'success': True, 'message': 'رمز عبور با موفقیت تغییر کرد'})
