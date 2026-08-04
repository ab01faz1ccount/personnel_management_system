# personnel/urls.py
from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    #Login_Logout
    path('login/', views.login_page, name='login'),
    path('logout/', views.logout_page, name='logout'),
    path('change-password/', views.change_password, name='change_password'),

    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Projects (Home Page)
    path('projects/create/', views.project_create, name='project_create'),
    path('projects/<int:project_id>/open/', views.project_open, name='project_open'),
    path('projects/<int:project_id>/rename/', views.project_rename, name='project_rename'),
    path('projects/<int:project_id>/delete/', views.project_delete, name='project_delete'),
    path('activity-log/', views.activity_log_full, name='activity_log_full'),

    path('notifications/birthdays/', views.birthday_notifications, name='birthday_notifications'),
    # Personnel
    path('personnel/', views.personnel_list, name='personnel_list'),
    path('personnel/add/', views.personnel_add, name='personnel_add'),
    path('personnel/<str:code>/', views.personnel_detail, name='personnel_detail'),
    path('personnel/<str:code>/edit/', views.personnel_edit, name='personnel_edit'),
    path('personnel/<str:code>/delete/', views.personnel_delete, name='personnel_delete'),

    # Search
    path('search/', views.search, name='search'),

    # Columns
    path('columns/', views.manage_columns, name='manage_columns'),
    path('columns/delete/', views.delete_column, name='delete_column'),

    # Analysis
    path('analyze/page/', views.analyze_page, name='analyze_page'),
    path('analyze/', views.analyze, name='analyze'),

    # Transfer/Copy
    path('transfer/', views.transfer_columns, name='transfer_columns'),

    # API (for AJAX Request)
    path('api/columns/', views.api_get_columns, name='api_columns'),

    path('import/', views.import_excel, name= 'import_excel'),
    path('columns/order/', views.reorder_columns, name='reorder_columns'),
    path('new-file/', views.new_file, name= 'new_file'),
    path('new-file/presets/', views.new_file, name= 'new_file_presets'),
    path('download/', views.download_excel, name='download_excel'),
    path('recalculate/', views.recalculate, name='recalculate'),
    path('edit-all/', views.edit_all_page, name='edit_all_page'),
    path('api/cell-update/', views.cell_update, name='cell_update'),
    path('personnel/<str:code>/profile/', views.personnel_profile, name='personnel_profile'),
    path('personnel/<str:code>/upload-photo/',views.upload_employee_photo, name= 'upload_employee_photo'),
    path('backup/', views.backup_list, name='backup_list'),
    path('backup/now/', views.backup_now, name='backup_now'),
    path('backup/download/<str:timestamp>/', views.backup_download, name='backup_download'),
    path('filter/', views.filter_personnel, name='filter_personnel'),
    path('report/', views.dynamic_report, name='dynamic_report'),

]
