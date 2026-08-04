# LNR - Personnel Management System

A multi-project personnel management system built with Django,
specifically designed and optimized for organizations. It features full
Jalali calendar support, dynamic columns, automated age and tenure
calculations, Excel import/export, and automated backups.

------------------------------------------------------------------------

## Features

### Project Management

-   Create and manage multiple independent projects.
-   Sort projects based on recent access times.
-   Rename and delete projects securely.

### Personnel Management

-   Add, edit, and delete personnel records.
-   Core fields: personnel ID, first name, last name, employment status,
    and profile photo.
-   Search and filter records by ID or name.
-   Track active and terminated employment statuses.

### Dynamic Columns

Supports various column types tailored to organizational needs: - Text -
Number - Jalali Date - Checkbox - Select (Dropdown) - Calculated fields
(age, tenure, etc.)

### Automated Calculations

-   Automatic age calculation based on date of birth.
-   Automatic internal tenure calculation based on hire date.
-   Age calculation for spouses and dependents.
-   Real-time updates for calculated fields.

### Analytics and Reporting

-   Statistics on active and terminated personnel.
-   Department or service location-based reports.
-   Automated birthday notification alerts.

### Import and Export

-   Import data directly from Excel files.
-   Export data to Excel format.
-   Automated background Excel data persistence.

### Additional Capabilities

-   Activity logging (tracking additions, edits, and deletions).
-   Automated daily backups via cron jobs.
-   Full Jalali calendar support using `jdatetime`.
-   Responsive Persian/RTL user interface.
-   Authentication and password management.

------------------------------------------------------------------------

## Technology Stack

  Technology              Version / Description
  ----------------------- ----------------------------------------
  **Python**              3.11+
  **Django**              6.0.5
  **jdatetime**           Jalali calendar support
  **openpyxl & pandas**   Excel processing and data manipulation
  **WhiteNoise**          Static file handling
  **Gunicorn**            WSGI application server
  **django-crontab**      Scheduled backup tasks

------------------------------------------------------------------------

## Project Structure

``` text
LNR/
├── manage.py
├── requirements.txt
├── update_locations.py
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

------------------------------------------------------------------------

## Installation and Setup

### Prerequisites

Ensure the following are installed on your system: - Python 3.11 or
higher - Git

### 1. Clone the Repository

``` bash
git clone https://github.com/abolfazl-design/LNR.git
cd LNR
```

### 2. Create and Activate a Virtual Environment

``` bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate
```

### 3. Install Dependencies

``` bash
pip install -r requirements.txt
```

### 4. Apply Database Migrations

``` bash
python manage.py makemigrations
python manage.py migrate
```

### 5. Create a Superuser

``` bash
python manage.py createsuperuser
```

### 6. Run the Development Server

``` bash
python manage.py runserver
```

Access the application at `http://127.0.0.1:8000`
------------------------------------------------------------------------

## License

This project is developed for personal and organizational use. All
rights reserved.
 All
rights reserved.
loyment on Render or similar cloud platforms.
