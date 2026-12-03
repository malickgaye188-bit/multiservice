"""
Configuration Django de la plateforme multiservice.

Principe : AUCUN secret dans le code. Tout ce qui change entre l'ordinateur
local, les tests et le serveur (Render + Supabase) est lu dans des variables
d'environnement. En local, ces variables viennent du fichier `.env`
(voir `.env.example`).
"""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Charge backend/.env s'il existe (en production, Render fournit les variables).
load_dotenv(BASE_DIR / ".env")


def env_bool(nom: str, defaut: bool = False) -> bool:
    """Lit une variable d'environnement de type oui/non."""
    return os.environ.get(nom, str(defaut)).strip().lower() in {"1", "true", "yes", "oui"}


def env_liste(nom: str, defaut: str = "") -> list[str]:
    """Lit une liste séparée par des virgules (ex. : domaines autorisés)."""
    return [x.strip() for x in os.environ.get(nom, defaut).split(",") if x.strip()]


# --------------------------------------------------------------------------
# Sécurité de base
# --------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        # Clé jetable, uniquement pour le développement local.
        SECRET_KEY = "dev-uniquement-ne-pas-utiliser-en-production"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY doit être défini en production.")

ALLOWED_HOSTS = env_liste("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Render fournit automatiquement le nom d'hôte du service.
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Bibliothèques tierces
    "rest_framework",
    "corsheaders",
    # Applications du projet (une application = un domaine métier)
    "apps.comptes",  # utilisateurs et rôles
    "apps.referentiel",  # points de vente, services, barèmes, soldes de départ
    "apps.caisse",  # sessions de caisse et registre des opérations
    "apps.credits",  # clients, prêts, remboursements
    "apps.controle",  # contrôles de caisse, clôtures, alertes
    "apps.audit",  # journal d'audit
    "apps.bilans",  # bilans automatiques et exports (aucune table : tout est recalculé)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --------------------------------------------------------------------------
# Base de données : PostgreSQL (local, puis Supabase en ligne)
# DATABASE_URL a la forme postgresql://utilisateur:motdepasse@hote:5432/base
# --------------------------------------------------------------------------
DATABASES = {
    "default": dj_database_url.config(
        env="DATABASE_URL",
        default="postgresql://multiservice:multiservice@localhost:5432/multiservice",
        conn_max_age=60,
        # Supabase exige une connexion chiffrée ; en local ce n'est pas nécessaire.
        ssl_require=env_bool("DATABASE_SSL", False),
    )
}
# Chaque requête HTTP s'exécute dans une transaction : si une erreur survient
# au milieu d'une écriture, rien n'est enregistré à moitié.
DATABASES["default"]["ATOMIC_REQUESTS"] = True

# Modèle d'utilisateur personnalisé (avec rôle et point de vente).
AUTH_USER_MODEL = "comptes.Utilisateur"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# Langue, fuseau horaire : français, Dakar (GMT, pas d'heure d'été)
# --------------------------------------------------------------------------
LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Dakar"
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------
# Fichiers statiques (interface d'administration Django)
# --------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# API REST
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    # Par défaut, toute l'API exige d'être connecté ; les droits par rôle
    # sont ajoutés vue par vue (étape 2).
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
}

# Le front React tourne sur un autre domaine (Render static site).
CORS_ALLOWED_ORIGINS = env_liste("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_liste("CSRF_TRUSTED_ORIGINS", "http://localhost:5173")

# --------------------------------------------------------------------------
# Durcissement en production (HTTPS obligatoire)
# --------------------------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True

# --------------------------------------------------------------------------
# Sessions et connexion
# --------------------------------------------------------------------------
# Déconnexion automatique après N minutes SANS activité : le délai est
# repoussé à chaque requête (SESSION_SAVE_EVERY_REQUEST).
DUREE_INACTIVITE_MINUTES = int(os.environ.get("DUREE_INACTIVITE_MINUTES", "30"))
SESSION_COOKIE_AGE = DUREE_INACTIVITE_MINUTES * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True  # JavaScript ne peut pas lire le cookie de session
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # React doit lire le jeton CSRF pour le renvoyer

# Limitation des tentatives de connexion
CONNEXION_MAX_ECHECS = int(os.environ.get("CONNEXION_MAX_ECHECS", "5"))
CONNEXION_BLOCAGE_MINUTES = int(os.environ.get("CONNEXION_BLOCAGE_MINUTES", "15"))

# Double authentification obligatoire pour l'administrateur
ADMIN_2FA_OBLIGATOIRE = env_bool("ADMIN_2FA_OBLIGATOIRE", True)

# L'interface /django-admin/ ne passe pas par la double authentification :
# elle est donc DÉSACTIVÉE par défaut en production.
DJANGO_ADMIN_ACTIF = env_bool("DJANGO_ADMIN_ACTIF", DEBUG)

# Derrière le proxy de Render, l'IP réelle du client est dans X-Forwarded-For.
DERRIERE_PROXY = env_bool("DERRIERE_PROXY", False)

# --------------------------------------------------------------------------
# Paramètres métier
# --------------------------------------------------------------------------
# Devise unique : franc CFA (XOF). Tous les montants sont des ENTIERS.
DEVISE = "XOF"

# Alerte « annulations répétées » : à partir de N opérations d'un employé annulées le même jour.
ALERTE_ANNULATIONS_MAX = int(os.environ.get("ALERTE_ANNULATIONS_MAX", "3"))
# Le tableau de bord se rafraîchit tout seul toutes les N secondes (lu par React via /api/tableau-de-bord/).
TABLEAU_DE_BORD_RAFRAICHISSEMENT_SECONDES = int(os.environ.get("TABLEAU_DE_BORD_RAFRAICHISSEMENT_SECONDES", "15"))
