# personnel/current_project.py
"""
Storing the "active project for the current request" in thread-local storage.
Each user (session) has their own project; this serves merely as a temporary location
to make the project accessible to `services.py` without needing to pass
the `request` object to every function within the services layer.
Its value is set by `CurrentProjectMiddleware` at the start of each request.
"""
import threading

_local = threading.local()


def set_current_project(project):
    _local.project = project


def get_current_project():
    return getattr(_local, 'project', None)


def clear_current_project():
    _local.project = None
