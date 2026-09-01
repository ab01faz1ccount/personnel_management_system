Personnel Management System
A multi-project personnel management system built with Django, specifically
designed and optimized for organizations. It features full Jalali calendar
support, dynamic columns, automated age and tenure calculations, Excel
import/export, and automated backups.
---
Features
Project Management
Create and manage multiple independent projects.
Sort projects based on recent access times.
Rename and delete projects securely.
Personnel Management
Add, edit, and delete personnel records.
Core fields: personnel ID, first name, last name, employment status,
and profile photo.
Search and filter records by ID or name.
Track active and terminated employment statuses.
Dynamic Columns
Supports various column types tailored to organizational needs:
Text
Number
Jalali Date
Checkbox
Select (Dropdown)
Calculated fields (age, tenure, etc.)
Automated Calculations
Automatic age calculation based on date of birth.
Automatic internal tenure calculation based on hire date.
Age calculation for spouses and dependents.
Real-time updates for calculated fields.
Analytics and Reporting
Statistics on active and terminated personnel.
Department or service location-based reports.
Automated birthday notification alerts.
Import and Export
Import data directly from Excel files.
Export data to Excel format.
Automated background Excel data persistence.
Additional Capabilities
Activity logging (tracking additions, edits, and deletions).
Automated daily backups via cron jobs.
Full Jalali calendar support using `jdatetime`.
Responsive Persian/RTL user interface.
Authentication and password management.
---
Technology Stack
Technology	Version / Description
Python	3.12+
Django	6.0.5
jdatetime	Jalali calendar support
openpyxl & pandas	Excel processing and data manipulation
WhiteNoise	Static file handling
Gunicorn	WSGI application server
django-crontab	Scheduled backup tasks
---
Project Structure
```
personnel_management_system/
├── manage.py
├── requirements.txt
├── update_locations.py
├── .gitignore
├── .env.example
├── personnel/
│   ├── models.py
│   ├── views.py
│   ├── services.py
│   ├── urls.py
│   ├── forms.py
│   ├── middleware.py
│   ├── cron.py
│   └── templates/personnel/
├── personnel_project/
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
└── static/
```
---
Installation and Setup
Prerequisites
Ensure the following are installed on your system:
Python 3.12 or higher
Git
1. Clone the Repository
```bash
git clone https://github.com/ab01faz1ccount/personnel_management_system.git
cd personnel_management_system
```
2. Create and Activate a Virtual Environment
```bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate
```
3. Install Dependencies
```bash
pip install -r requirements.txt
```
4. Configure Environment Variables
Copy the example file and fill in your own values:
```bash
cp .env.example .env
```
> **Note:** `settings.py` reads configuration only via `os.environ.get(...)` — it does
> not automatically load a `.env` file. Simply creating `.env` has no effect on its own.
> Either export the variables in your shell/session before running any `manage.py`
> command (e.g. `export SECRET_KEY=...` on Linux/macOS, `set SECRET_KEY=...` on
> Windows), set them in your hosting platform's environment-variables panel for
> deployment, or add [`python-dotenv`](https://pypi.org/project/python-dotenv/) to
> `requirements.txt` and call `load_dotenv()` at the top of `settings.py` if you'd
> rather have `.env` picked up automatically.

Variable	Required	Description
`SECRET_KEY`	Yes (required when `DEBUG=False`)	Django secret key. Generate one with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`. In `DEBUG=True` mode an insecure development key is used automatically if this is left empty.
`DEBUG`	No (default `False`)	Set to `True` for local development only. Never `True` in production.
`DATABASE_URL`	No	If set, connects to that database (e.g. Postgres on Render) instead of the local SQLite file.
`ALLOWED_HOSTS`	No (default `127.0.0.1,localhost`)	Comma-separated list of hostnames allowed to serve the app.
`CSRF_TRUSTED_ORIGINS`	No	Comma-separated list of trusted origins for forms/POST requests in production, e.g. `https://your-app.onrender.com`.
5. Apply Database Migrations
```bash
python manage.py makemigrations
python manage.py migrate
```
6. Create a Superuser
```bash
python manage.py createsuperuser
```
7. Run the Development Server
```bash
python manage.py runserver
```
Access the application at `http://127.0.0.1:8000`.
---
Deployment
This project is ready for deployment on Render or similar cloud platforms
via Gunicorn and WhiteNoise. Set the environment variables listed above
(with `DEBUG=False` and a real `SECRET_KEY`), point `DATABASE_URL` at a
managed database, and run:
```bash
python manage.py collectstatic --noinput
python manage.py migrate
gunicorn personnel_project.wsgi
```
Note: scheduled backups (`django-crontab`) and Excel exports are written to
the local filesystem (`backups/`, `exports/`). On platforms with an
ephemeral filesystem, these files will not persist across restarts or
deploys unless you attach a persistent disk or move backups to external
storage.

Also note: `django-crontab` relies on the Unix `cron` daemon and does not
work on Windows at all — `python manage.py crontab add` will fail silently
or do nothing. If you're running this on a Windows machine (e.g. via
`runserver` on a local/office PC rather than deploying to Linux), schedule
`python manage.py run_daily_backup` (or an equivalent management command
that calls `personnel.cron.daily_backup`) with Windows Task Scheduler
instead.
---
License
This project is developed for personal and organizational use. All rights
reserved.
