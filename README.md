# LabourLink

LabourLink is a website for hiring migrant workers in two steps: an owner chooses one contractor, and that contractor hires migrants. This repository is at Phase 1: accounts, profiles, identity verification and notifications.

## What you need

- Windows with WSL (Ubuntu)
- Python 3.12
- MySQL 8

Open Ubuntu from the Start menu, then move into this project:

```bash
cd /mnt/c/Users/avani/OneDrive/Documents/LabourLink
```

## 1. Install system packages

`mysqlclient` is the Python package Django uses to reach MySQL. It has to be compiled on your machine, so WSL needs the MySQL client library, header files, a C compiler, and `pkg-config` before `pip` can install it.

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3-dev default-libmysqlclient-dev build-essential pkg-config
```

Check the Python version:

```bash
python3.12 --version
```

It should report Python 3.12. If the `python3.12` package is not found, use Ubuntu 24.04 in WSL.

Install and start MySQL if it is not already running in WSL:

```bash
sudo apt install -y mysql-server
sudo service mysql start
```

## 2. Create the database

`sudo mysql` opens MySQL as the WSL administrator. It does not use the LabourLink password.

```bash
sudo mysql
```

At the `mysql>` prompt, run these statements. Replace `choose_a_password` with a password you choose. Do not commit that password or paste it into chat.

```sql
CREATE DATABASE labourlink CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'labourlink'@'localhost' IDENTIFIED BY 'choose_a_password';
GRANT ALL PRIVILEGES ON labourlink.* TO 'labourlink'@'localhost';
GRANT ALL PRIVILEGES ON test_labourlink.* TO 'labourlink'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

`utf8mb4` lets the database store the full range of text, including names with accents and Indian-language characters later.

## 3. Create the Python environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Leave this terminal open. The next commands need the `(.venv)` prefix.

## 4. Fill in `.env`

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Open `.env` in an editor and paste that long string as `SECRET_KEY`. Set `DB_PASSWORD` to the same password you used in the `CREATE USER` statement. `.env` stays off Git.

## 5. Create the tables and start the site

Run these only after the user model in `accounts/models.py` has been approved:

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py runserver
```

Leave that command running. In the Windows browser, open `http://127.0.0.1:8000/`.

You should see the LabourLink header and the text “LabourLink is running”. Use Register or Log in at the top of the page.

Stop the site with Ctrl+C.

## Optional check of the admin command

After migrate, you can create the first administrator from the terminal. This is a command, not a website form. Use a made-up mobile number and name.

```bash
python manage.py createsuperuser
```

Django asks for the mobile number, full name, and password. The password must be at least 8 characters. The command sets the role to admin and records the consent time itself.

## Run the tests

```bash
python manage.py test
```

After pulling new code, run `python manage.py migrate`.

Use only made-up test files as documents. The `private_documents` folder is not committed to Git.
