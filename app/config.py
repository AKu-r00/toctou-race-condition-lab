import os

DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql+psycopg://racelab:local_demo_change_me@localhost:5432/racelab')
DB_SCHEMA = os.getenv('DB_SCHEMA', 'public')
ALLOWED_ORIGINS = set(os.getenv('ALLOWED_ORIGINS', 'http://localhost:8000,http://127.0.0.1:8000').split(','))
COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
LAB_MODE = os.getenv('LAB_MODE', 'false').lower() == 'true'
LAB_CHECKOUT_DELAY = int(os.getenv('LAB_CHECKOUT_DELAY', '5'))
if not 0 <= LAB_CHECKOUT_DELAY <= 120:
    raise RuntimeError('LAB_CHECKOUT_DELAY must be between 0 and 120 seconds')
if LAB_MODE and ('@labdb:5432/racelab_lab' not in DATABASE_URL or DB_SCHEMA != 'public'):
    raise RuntimeError('LAB_MODE requires the isolated labdb database')
SESSION_COOKIE = 'nova_lab_session' if LAB_MODE else 'nova_session'

