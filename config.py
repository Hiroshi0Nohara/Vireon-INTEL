"""
Configuration settings for Vireon-INTEL
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

import json as _json
from pathlib import Path as _Path


def _load_json_config():
    """Load config.json overlay (optional). Env vars still take precedence."""
    path = _Path(__file__).resolve().parent / "config.json"
    if not path.exists():
        return {}
    try:
        return _json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


_JSON_CFG = _load_json_config()


class Config:
    """Configuration class for the application"""

    # Flask settings
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    DEBUG = os.getenv('DEBUG', 'True').lower() == 'true'

    # Tor settings
    TOR_PROXY_HOST = os.getenv('TOR_PROXY_HOST', '127.0.0.1')
    TOR_PROXY_PORT = int(os.getenv('TOR_PROXY_PORT', '9050'))
    TOR_CONTROL_PORT = int(os.getenv('TOR_CONTROL_PORT', '9051'))
    TOR_CONTROL_PASSWORD = os.getenv('TOR_CONTROL_PASSWORD', '')

    # AI API Keys
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY', '')
    ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY', '')
    GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY', '')

    # Database settings
    DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///vireon_intel.db')
    DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/vireon_intel.db')
    
    # Tor control settings
    TOR_CONTROL_HOST = os.getenv('TOR_CONTROL_HOST', '127.0.0.1')

    # Search settings
    MAX_SEARCH_RESULTS = int(os.getenv('MAX_SEARCH_RESULTS', '50'))
    SEARCH_TIMEOUT = int(os.getenv('SEARCH_TIMEOUT', '30'))

    # Crawling settings
    MAX_CRAWL_DEPTH = int(os.getenv('MAX_CRAWL_DEPTH', '3'))
    CRAWL_DELAY = float(os.getenv('CRAWL_DELAY', '1.0'))

    # File paths
    SCREENSHOTS_DIR = os.getenv('SCREENSHOTS_DIR', 'screenshots')
    SCREENSHOTS_FOLDER = os.getenv('SCREENSHOTS_FOLDER', 'screenshots')
    REPORTS_DIR = os.getenv('REPORTS_DIR', 'reports')
    REPORTS_FOLDER = os.getenv('REPORTS_FOLDER', 'reports')
    DATA_DIR = os.getenv('DATA_DIR', 'data')
    LOGS_DIR = os.getenv('LOGS_DIR', 'logs')

    # Application settings (From original, keeping if not redundant)
    DEFAULT_AI_MODEL = 'deepseek/deepseek-r1-0528:free'
    DEFAULT_AI_PROVIDER = 'openrouter'
    DEFAULT_BASE_URL = 'https://openrouter.ai/api/v1'
    DEFAULT_THREADS = int(os.environ.get('DEFAULT_THREADS') or 5)
    REQUEST_TIMEOUT = int(os.environ.get('REQUEST_TIMEOUT') or 30)
    MAX_RETRIES = int(os.environ.get('MAX_RETRIES') or 3)
    DELAY_BETWEEN_REQUESTS = float(os.environ.get('DELAY_BETWEEN_REQUESTS') or 1.0)
    AHMIA_BASE_URL = 'https://ahmia.fi/search/?q='
    TORCH_BASE_URL = 'http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/cgi-bin/omega/omega'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
    UPLOAD_FOLDER = 'temp'
    ALLOWED_EXTENSIONS = {'txt', 'csv', 'json'}
    LOG_LEVEL = os.environ.get('LOG_LEVEL') or 'INFO'
    LOG_FILE = os.environ.get('LOG_FILE') or 'logs/vireon_intel.log'
    USER_AGENTS = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    ]
    RATE_LIMIT_ENABLED = True
    RATE_LIMIT_PER_MINUTE = 60
    CORS_ENABLED = True
    CORS_ORIGINS = ['http://localhost:5000', 'http://127.0.0.1:5000']

    def __init__(self):
        # Load environment variables (Already loaded above)
        # Basic Flask configuration (Already handled above)
        # Database (Already handled above)

        # Create the DATABASE_PATH parent directory. (The old code derived
        # this from DATABASE_URL, so the default 'sqlite:///vireon_intel.db'
        # created a literal './sqlite:' directory in the cwd.)
        _db_parent = Path(self.DATABASE_PATH).expanduser().resolve().parent
        _db_parent.mkdir(parents=True, exist_ok=True)

        # Create default directories if they don't exist
        os.makedirs(self.SCREENSHOTS_DIR, exist_ok=True)
        os.makedirs(self.REPORTS_DIR, exist_ok=True)
        os.makedirs(self.DATA_DIR, exist_ok=True)
        os.makedirs(self.LOGS_DIR, exist_ok=True)
        os.makedirs(os.path.join(self.DATA_DIR, 'temp'), exist_ok=True)

        # Merge config.json defaults (env vars already loaded above take precedence).
        try:
            app = _JSON_CFG.get("application", {})
            if app.get("host"):
                self.TOR_PROXY_HOST = self.TOR_PROXY_HOST  # no-op guard
            crawl = _JSON_CFG.get("crawling", {})
            self.DEFAULT_THREADS = int(os.environ.get("DEFAULT_THREADS") or crawl.get("default_threads") or 5)
            self.REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT") or crawl.get("request_timeout") or 30)
            self.MAX_RETRIES = int(os.environ.get("MAX_RETRIES") or crawl.get("max_retries") or 3)
            self.DELAY_BETWEEN_REQUESTS = float(os.environ.get("DELAY_BETWEEN_REQUESTS") or crawl.get("delay_between_requests") or 0.5)
        except Exception:
            pass


    @staticmethod
    def init_app(app):
        """Initialize application with config"""
        # Create necessary directories
        directories = [
            'data',
            'logs',
            'reports',
            'screenshots',
            'temp'
        ]

        for directory in directories:
            Path(directory).mkdir(exist_ok=True)

        # Set up logging
        import logging
        from logging.handlers import RotatingFileHandler

        if not app.debug:
            if not os.path.exists('logs'):
                os.mkdir('logs')

            file_handler = RotatingFileHandler(
                Config.LOG_FILE,
                maxBytes=10240000,
                backupCount=10
            )
            file_handler.setFormatter(logging.Formatter(
                '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
            ))
            file_handler.setLevel(logging.INFO)
            app.logger.addHandler(file_handler)

            app.logger.setLevel(logging.INFO)
            app.logger.info('Vireon-INTEL startup')

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}