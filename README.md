# Rastro Django Shop

Rastro is a Django storefront for games and gaming gear. It includes product
catalog and search, a shopping cart, checkout, order history, user profiles,
product comparison, a PC builder, and social sign-in providers (Google,
GitHub, and Discord).

## Project layout

```text
config/                     Django settings and server entry points
ShopApp/
  views/                    Views grouped by feature
  tests/                    Tests grouped by feature
  migrations/               Database migrations
  templates/ShopApp/         Django templates
  static/ShopApp/            App static assets
  management/commands/      Project management commands
compose.yaml                Local Docker Compose setup
Dockerfile                  Django development image
```

## Requirements

- Python 3.13 or newer
- pip

## Local setup (Windows PowerShell)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. The development server generates a temporary
secret key when `DJANGO_SECRET_KEY` is not set. This is for local development
only; set a private key in the deployment environment.

## Run with Docker Compose

Install Docker Desktop, then from the project directory run:

```powershell
docker compose up --build
```

Open <http://127.0.0.1:8000/>. Migrations run automatically on startup. The
SQLite database and uploaded images are stored in Docker volumes and persist
when the container stops. Stop the app with `Ctrl+C`; start it again with
`docker compose up`. To remove the containers and their stored data, run
`docker compose down --volumes`.

This Compose setup is for local development and uses Django's development
server. Do not use it as-is for a public production deployment.

## Configuration

Configure these environment variables in the shell or your hosting provider.
Never commit real secrets:

| Variable | Purpose | Local default |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key | Random key generated at startup in debug mode |
| `DJANGO_DEBUG` | Enables Django debug mode | `True` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames | `127.0.0.1,localhost,0.0.0.0` |
| `DJANGO_CSRF_COOKIE_SECURE` | Serve CSRF cookies over HTTPS only | `False` |
| `GOOGLE_TRANSLATE_API_KEY` | Google Cloud Translation API key used by review translation | Not set |

`DJANGO_SECRET_KEY` is required when `DJANGO_DEBUG=False`. For example, in
PowerShell generate a key with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Set the generated value in `DJANGO_SECRET_KEY` before starting Django. The
`.env.example` file is a reference only; Django does not load it automatically.

## Review translation

The review page's translate button sends that review's text to Google Cloud
Translation only after the visitor clicks it. Google Cloud Translation must be
enabled for the Google Cloud project, and usage may incur charges. Create an
API key restricted to the Cloud Translation API, then set
`GOOGLE_TRANSLATE_API_KEY` in your environment. For Docker Compose, put the key
in an ignored local `.env` file. Never commit the real key.

## Social sign-in

Social providers are configured through Django Allauth:

1. Run migrations and create a superuser.
2. Open `/admin/` and update the Site (ID `1`) to the address used by your app.
3. Create a Social Application for each provider you want to enable.
4. Enter provider credentials in the admin and associate the application with
   the Site. Do not put client secrets in source code or commit them.

Social sign-in requires valid OAuth applications and callback URLs configured
with Google, GitHub, or Discord.

## Product images

Uploaded images and the local SQLite database are intentionally ignored by
Git. After adding products, you can optionally run:

```powershell
python manage.py load_product_images
```

The command downloads images from external providers and may create fallback
images. Check image licensing and attribution requirements before using them
in a public or commercial deployment.

For local demonstrations, add clearly marked sample reviews in five languages
to every product:

```powershell
python manage.py load_sample_reviews
```

The command is safe to rerun and does not replace customer reviews. Remove
sample reviews before using the catalog as a real store.

## Checks and tests

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

GitHub Actions runs these checks for pushes and pull requests.

## Before publishing

- Review `git status` and confirm no database, uploads, credentials, or private
  files are being committed.
- Configure deployment secrets outside the repository.
- Choose and add a license if you want others to have explicit permission to
  use, modify, or distribute the project.
