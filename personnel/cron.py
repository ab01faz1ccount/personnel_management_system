from .models import Project
from . import services
from .current_project import set_current_project, clear_current_project


def daily_backup():
    for project in Project.objects.all():
        set_current_project(project)
        try:
            services.create_project_backup(project)
        finally:
            clear_current_project()
