# USAMS - Universal Staff & Asset Management System

A comprehensive Django-based rental management system for tracking assets, managing customers, handling orders, and monitoring business operations.

## 📋 Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Testing](#testing)
- [Documentation](#documentation)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)

## ✨ Features

### Core Functionality
- **Inventory Management**: Track rental items, manage stock levels, and receive low-stock alerts
- **Asset Tracking**: Monitor serialized assets (tools, equipment) with serial numbers and status tracking
- **Customer Management**: Maintain customer records, rental history, and contact information
- **Rental Orders**: Create, manage, and track rental orders with automatic fee calculations
- **Invoicing**: Generate PDF invoices for orders and dispatches
- **Employee & Site Management**: Assign employees to sites, track functions, and manage schedules
- **Reporting**: Generate reports on sites, dispatches, and business metrics
- **Subscription Plans**: Multi-tier subscription system with Stripe integration

### Additional Features
- User authentication with email verification
- Role-based permissions and access control
- Dashboard with alerts and notifications
- Help center and tutorials
- Import/Export functionality (CSV, Excel)
- Automated late fee and replacement fee calculations
- Reconciliation tracking for payments

## 🔧 Requirements

### Software
- **Python**: 3.8 or higher
- **PostgreSQL**: 12 or higher (or SQLite for development)
- **pip**: Python package manager

### System Dependencies
- PostgreSQL client libraries (for production)
- Git (for version control)

## 📦 Installation

### 1. Clone the Repository
```bash
git clone <repository-url>
cd usams_project
```

### 2. Create Virtual Environment
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

If `requirements.txt` doesn't exist, install manually:
```bash
pip install django djangorestframework python-dotenv reportlab openpyxl pandas psycopg2-binary
```

### 4. Set Up Database

#### For PostgreSQL (Production/Recommended):
```bash
# Create database
createdb usams_db

# Or using psql:
psql -U postgres
CREATE DATABASE usams_db;
```

#### For SQLite (Development):
SQLite is automatically used if PostgreSQL is not configured. No setup needed.

### 5. Configure Environment Variables

1. Copy the example environment file:
   ```bash
   # Windows
   copy .env.example .env
   
   # Linux/Mac
   cp .env.example .env
   ```

2. Edit `.env` and fill in your values:
   - Generate a SECRET_KEY (see Configuration section)
   - Set database credentials
   - Configure email settings (optional)
   - Add Stripe keys (if using payments)

### 6. Run Migrations
```bash
python manage.py migrate
```

### 7. Create Superuser (Optional)
```bash
python manage.py createsuperuser
```

### 8. Collect Static Files
```bash
python manage.py collectstatic --noinput
```

## ⚙️ Configuration

### Environment Variables

Create a `.env` file in the project root with the following variables:

#### Required
```env
SECRET_KEY=your-secret-key-here
DEBUG=True
```

#### Database (PostgreSQL)
```env
DB_NAME=usams_db
DB_USER=postgres
DB_PASSWORD=your-password
DB_HOST=localhost
DB_PORT=5432
```

#### Email (Optional)
```env
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=USAMS <your-email@gmail.com>
ADMIN_EMAIL=admin@usams.com
```

#### Stripe (Optional - for subscriptions)
```env
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
```

#### Production Settings
```env
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
```

### Generating SECRET_KEY

Generate a new SECRET_KEY:
```bash
python manage.py shell -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Copy the output and paste it in your `.env` file as `SECRET_KEY=...`

## 🚀 Running the Application

### Development Server
```bash
python manage.py runserver
```

The application will be available at `http://127.0.0.1:8000/`

### Run with Custom Port
```bash
python manage.py runserver 8080
```

### Production Deployment

See [Deployment](#deployment) section for production setup instructions.

## 🧪 Testing

### Run All Tests
```bash
python manage.py test
```

### Run Tests for Specific App
```bash
python manage.py test rentals
```

### Run with Coverage
```bash
pip install coverage
coverage run --source='.' manage.py test rentals
coverage report
coverage html  # Generates HTML report in htmlcov/
```

For more details, see [TESTING_GUIDE.md](TESTING_GUIDE.md)

## 📚 Documentation

### Available Guides
- **[SETUP_ENV.md](SETUP_ENV.md)** - Environment variables setup
- **[TESTING_GUIDE.md](TESTING_GUIDE.md)** - Testing instructions
- **[LOGGING_GUIDE.md](LOGGING_GUIDE.md)** - Logging configuration and usage
- **[FORMS_MIGRATION_GUIDE.md](FORMS_MIGRATION_GUIDE.md)** - Django Forms migration guide
- **[SYSTEM_IMPROVEMENTS.md](SYSTEM_IMPROVEMENTS.md)** - List of improvements and recommendations

## 🚢 Deployment

### Production Checklist

1. **Environment Variables**
   - Set `DEBUG=False`
   - Configure `ALLOWED_HOSTS`
   - Use secure SECRET_KEY
   - Set production database credentials

2. **Database**
   - Use PostgreSQL (not SQLite)
   - Run migrations: `python manage.py migrate`
   - Create database backups regularly

3. **Static Files**
   ```bash
   python manage.py collectstatic
   ```
   Configure your web server (Nginx, Apache) to serve static files.

4. **Media Files**
   - Configure `MEDIA_ROOT` and `MEDIA_URL`
   - Ensure web server serves media files

5. **Web Server**
   - Use Gunicorn or uWSGI for Django
   - Configure Nginx or Apache as reverse proxy
   - Enable HTTPS/SSL

6. **Security**
   - Use environment variables for all secrets
   - Enable CSRF protection (enabled by default)
   - Configure CORS if using API
   - Set secure cookie flags
   - Use HTTPS in production

7. **Monitoring**
   - Set up log aggregation
   - Monitor error logs (`logs/django_errors.log`)
   - Set up alerts for critical errors

### Example Production Deployment

Using Gunicorn:
```bash
pip install gunicorn
gunicorn usams.wsgi:application --bind 0.0.0.0:8000
```

## 🐛 Troubleshooting

### Common Issues

#### Database Connection Error
- Verify database credentials in `.env`
- Ensure PostgreSQL is running
- Check database exists: `psql -U postgres -l`

#### Import Errors
- Ensure virtual environment is activated
- Install dependencies: `pip install -r requirements.txt`
- Check Python version: `python --version` (should be 3.8+)

#### Static Files Not Loading
- Run: `python manage.py collectstatic`
- Check `STATIC_ROOT` and `STATIC_URL` in settings
- Verify web server configuration

#### Email Not Sending
- Check email credentials in `.env`
- For Gmail, use App Password (not regular password)
- Verify SMTP settings

#### Permission Denied Errors
- Check file permissions on `logs/` directory
- Ensure database user has proper permissions
- Verify `.env` file is readable

### Getting Help

1. Check the logs: `logs/django.log` and `logs/django_errors.log`
2. Review [SYSTEM_IMPROVEMENTS.md](SYSTEM_IMPROVEMENTS.md) for known issues
3. Check Django documentation: https://docs.djangoproject.com/

## 📁 Project Structure

```
usams_project/
├── manage.py                 # Django management script
├── requirements.txt         # Python dependencies
├── .env                     # Environment variables (not in git)
├── .env.example            # Example environment file
├── README.md               # This file
├── rentals/                # Main application
│   ├── models.py           # Database models
│   ├── views/              # View modules
│   ├── forms.py            # Django forms
│   ├── templates/          # HTML templates
│   ├── static/             # Static files (CSS, JS)
│   ├── migrations/         # Database migrations
│   └── tests.py            # Test suite
├── usams/                  # Project settings
│   ├── settings.py         # Django settings
│   ├── urls.py             # URL configuration
│   └── wsgi.py             # WSGI configuration
└── logs/                   # Application logs
```

## 🔐 Security Notes

- **Never commit `.env` file** - It contains sensitive credentials
- **Use strong SECRET_KEY** - Generate a new one for each environment
- **Set DEBUG=False** in production
- **Configure ALLOWED_HOSTS** properly
- **Use HTTPS** in production
- **Keep dependencies updated** - Run `pip list --outdated` regularly

## 📝 License

[Add your license information here]

## 👥 Contributors

[Add contributor information here]

## 📞 Support

[Add support contact information here]

---

**Last Updated**: November 2025

For more information, see the documentation files in the project root.

