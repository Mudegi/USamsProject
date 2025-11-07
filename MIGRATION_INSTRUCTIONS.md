# Migration Instructions for Function Items Feature

## Step 1: Activate Virtual Environment

**Windows (PowerShell):**
```powershell
venv\Scripts\activate
```

**Windows (CMD):**
```cmd
venv\Scripts\activate.bat
```

**Linux/Mac:**
```bash
source venv/bin/activate
```

## Step 2: Run Migrations

Once your virtual environment is activated, run:

```bash
python manage.py makemigrations rentals
python manage.py migrate
```

This will create the `FunctionItemAssignment` model in your database.

## Step 3: Test the Feature

1. Navigate to a function detail page
2. Click "Add Item/Asset" to add items or assets to the function
3. Check the item/asset dashboards to see booking status
4. Alerts will be created automatically 2 days before function dates

## Step 4: Set Up Daily Alert Check (Optional)

To automatically check for upcoming functions and create alerts, you can:

### Option A: Create a Scheduled Task (Windows)

1. Open Task Scheduler
2. Create a new task
3. Set it to run daily at a specific time (e.g., 9 AM)
4. Action: Start a program
5. Program: `python`
6. Arguments: `manage.py check_function_availability`
7. Start in: `C:\Users\EmmaH\usams_project`

### Option B: Use Cron (Linux/Mac)

Add to your crontab:
```bash
crontab -e
```

Add this line (runs daily at 9 AM):
```
0 9 * * * cd /path/to/usams_project && python manage.py check_function_availability
```

### Option C: Manual Check

You can also run the command manually anytime:
```bash
python manage.py check_function_availability
```

## Troubleshooting

If you encounter import errors:
- Make sure your virtual environment is activated
- Verify Django is installed: `pip list | grep Django`
- Check that all dependencies are installed: `pip install -r requirements.txt`

