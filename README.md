
```bash

KYC - VERIFICATION (SYSTEM UNDER DEVELOPMENT @ hesham-04)
> Notes: On an older version of all-auth to avoid issues/warnings caused by dj-resst-auth. (65.2)


git clone https://github.com/hesham-04/kyc-verification
cd kyc-verification

python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

pip install -r requirements.txt

python manage.py makemigrations user dashboard
python manage.py migrate

python manage.py createsuperuser

python manage.py runserver
```

```bash

Migrations: find . -path "./.venv" -prune -o -type d -name "migrations" -exec git rm -r --cached {} +
```

```newfather
python manage.py makemessages -l fr --ignore=requirements.txt
python manage.py compilemessages

```
