import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'personnel_project.settings')
django.setup()

from personnel.models import ColumnChoice, Personnel

# Update column options
ColumnChoice.objects.filter(value='تهران').update(value='دفتر مرکزی')
ColumnChoice.objects.filter(value='کنگان').update(value='سایت')

# Personnel Data Update
for person in Personnel.objects.all():
    changed = False
    if person.extra_data.get('محل خدمت') == 'تهران':
        person.extra_data['محل خدمت'] = 'دفتر مرکزی'
        changed = True
    elif person.extra_data.get('محل خدمت') == 'کنگان':
        person.extra_data['محل خدمت'] = 'سایت'
        changed = True
    if changed:
        person.save()

print('آپدیت شد!')
