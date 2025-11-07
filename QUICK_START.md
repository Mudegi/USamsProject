# Quick Start Guide - Which Terminal to Use

## ✅ For Django/Python Commands - Use Either One!

**Both Command Prompt AND PowerShell work the same for Django commands:**

```bash
# Activate virtual environment
venv\Scripts\activate

# Run Django commands (works in both)
python manage.py runserver
python manage.py migrate
python manage.py shell
```

## 🔍 How to Tell Which One You're Using

**Command Prompt (cmd.exe):**
- Prompt looks like: `C:\Users\EmmaH\usams_project>`
- Title bar says: "Command Prompt" or "cmd.exe"

**PowerShell:**
- Prompt looks like: `PS C:\Users\EmmaH\usams_project>`
- Title bar says: "Windows PowerShell" or "PowerShell"
- Notice the `PS` prefix

## 🎯 Common Commands - Both Work the Same

All these work in **BOTH** Command Prompt and PowerShell:

```bash
# Activate virtual environment
venv\Scripts\activate

# Install packages
pip install python-dotenv

# Django commands
python manage.py runserver
python manage.py migrate
python manage.py createsuperuser
python manage.py shell

# Generate SECRET_KEY
python manage.py shell -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

## ⚠️ Commands That Are Different

**Copying files:**

Command Prompt (cmd.exe):
```bash
copy .env.example .env
```

PowerShell:
```powershell
Copy-Item .env.example .env
```

**Opening files:**

Command Prompt (cmd.exe):
```bash
notepad .env
```

PowerShell:
```powershell
notepad .env
```
(Works the same in both!)

## 💡 Recommendation

**Just use Command Prompt (cmd.exe) for everything** - it's simpler and all Django commands work the same!

The only time you need PowerShell is if you're doing advanced file operations, but for Django development, Command Prompt is perfectly fine.

## 🚀 Your Daily Workflow

1. Open **Command Prompt** (cmd.exe)
2. Navigate to your project:
   ```bash
   cd C:\Users\EmmaH\usams_project
   ```
3. Activate virtual environment:
   ```bash
   venv\Scripts\activate
   ```
4. Run Django commands:
   ```bash
   python manage.py runserver
   ```

That's it! No need to worry about which terminal - just use Command Prompt for simplicity.

