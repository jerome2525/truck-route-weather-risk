"""Settings. Secrets and deploy-specific values come from the environment (.env locally, see .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_list(name, default=''):
    return [v.strip() for v in os.environ.get(name, default).split(',') if v.strip()]


SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'django-insecure-dev-only-change-me')
DEBUG = os.environ.get('DJANGO_DEBUG', '1') == '1'          # set DJANGO_DEBUG=0 in production
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')

INSTALLED_APPS = ['corsheaders', 'rest_framework', 'planner']
MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.common.CommonMiddleware',
]
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
DATABASES = {}                                   # no database: nothing is stored, results are cached in memory
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True
TIME_ZONE = 'UTC'

# Browser calls come from the React app, which lives on another origin (localhost:5173 in dev).
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173')

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.AllowAny'],
    'UNAUTHENTICATED_USER': None,
}

CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
PLAN_CACHE_SECONDS = 15 * 60       # a whole plan (same inputs -> instant repeat)
ROUTE_CACHE_SECONDS = 24 * 3600    # routes for an origin/destination pair
WEATHER_CACHE_SECONDS = 30 * 60    # forecasts change slowly; Open-Meteo refreshes hourly

# Routing: OpenRouteService (free key). Truck profile as the brief asks.
ORS_API_KEY = os.environ.get('ORS_API_KEY', '')
ORS_PROFILE = os.environ.get('ORS_PROFILE', 'driving-hgv')
ORS_BASE_URL = 'https://api.heigit.org/openrouteservice/v2/directions'
GEOCODER_URL = 'https://photon.komoot.io/api/'
WEATHER_URL = 'https://api.open-meteo.com/v1/forecast'
HTTP_USER_AGENT = 'TruckWeatherRoutePlanner/1.0 (take-home assessment)'   # Photon rejects requests without one

HEATMAP_MAX_POINTS = 120           # grid size cap: keeps the payload small and the free weather quota (600 calls/min) safe
HEATMAP_HOURS = 48

LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'loggers': {'planner': {'handlers': ['console'], 'level': 'INFO'}},
}
