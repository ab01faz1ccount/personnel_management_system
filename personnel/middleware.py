# personnel/middleware.py
from .models import Project
from .current_project import set_current_project, clear_current_project
from .current_user import set_current_user, clear_current_user


class CurrentProjectMiddleware:
    """
    At the start of each request, it makes the current user's active project (based on their own session, 
    rather than a variable shared among everyone) and the user themselves available to `services.py`.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        project = None
        project_id = request.session.get('active_project_id')

        if project_id:
            project = Project.objects.filter(pk=project_id).first()
            if project is None:
                # The project no longer exists (e.g., it has been deleted) – the session should be cleared.
                request.session.pop('active_project_id', None)

        set_current_project(project)

        user = getattr(request, 'user', None)
        set_current_user(user if user and user.is_authenticated else None)

        try:
            response = self.get_response(request)
        finally:
            clear_current_project()
            clear_current_user()

        return response
