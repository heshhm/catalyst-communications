
```bash

KYC - VERIFICATION (SYSTEM UNDER DEVELOPMENT @ hesham-04)

git clone https://github.com/hesham-04/kyc-verification
cd NetSuiteErp

python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

pip install -r requirements.txt

python manage.py makemigrations 
python manage.py migrate

python manage.py createsuperuser

python manage.py runserver
```

```bash

Migrations: find . -path "./.venv" -prune -o -type d -name "migrations" -exec git rm -r --cached {} +
```

