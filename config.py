"""
Configuration settings for Vireon-INTEL
"""

import os
from pathlib import Path

class Config:
    """Application configuration"""

    # Application settings
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'vireon-intel-dev-key-2025'
    DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'

    # Database settings
    DATABASE_PATH = os.environ.get('DATABASE_PATH') or 'data/vireon_intel.db'

    # AI API settings
    OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY') or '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'
    OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY') or ''
    ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY') or ''
    GOOGLE_API_KEY = os.environ.get('GOOGLE_API_KEY') or ''

    # Default AI model
    DEFAULT_AI_MODEL = 'deepseek/deepseek-r1-0528:free'
    DEFAULT_AI_PROVIDER = 'openrouter'
    DEFAULT_BASE_URL = 'https://openrouter.ai/api/v1'

    # Tor settings
    TOR_PROXY_HOST = os.environ.get('TOR_PROXY_HOST') or '127.0.0.1'
    TOR_PROXY_PORT = int(os.environ.get('TOR_PROXY_PORT') or 9050)
    TOR_CONTROL_HOST = os.environ.get('TOR_CONTROL_HOST') or '127.0.0.1'
    TOR_CONTROL_PORT = int(os.environ.get('TOR_CONTROL_PORT') or 9051)
    TOR_CONTROL_PASSWORD = os.environ.get('TOR_CONTROL_PASSWORD') or ''

    # Crawling settings
    DEFAULT_THREADS = int(os.environ.get('DEFAULT_THREADS') or 5)
    REQUEST_TIMEOUT = int(os.environ.get('REQUEST_TIMEOUT') or 30)
    MAX_RETRIES = int(os.environ.get('MAX_RETRIES') or 3)
    DELAY_BETWEEN_REQUESTS = float(os.environ.get('DELAY_BETWEEN_REQUESTS') or 1.0)

    # Search engine settings
    AHMIA_BASE_URL = 'https://ahmia.fi/search/?q='
    TORCH_BASE_URL = 'http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/cgi-bin/omega/omega'

    # File upload settings
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
    UPLOAD_FOLDER = 'temp'
    ALLOWED_EXTENSIONS = {'txt', 'csv', 'json'}

    # Logging settings
    LOG_LEVEL = os.environ.get('LOG_LEVEL') or 'INFO'
    LOG_FILE = os.environ.get('LOG_FILE') or 'logs/vireon_intel.log'

    # Report settings
    REPORTS_FOLDER = 'reports'
    SCREENSHOTS_FOLDER = 'screenshots'

    # User agent strings for web scraping
    USER_AGENTS = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    ]

    # Rate limiting
    RATE_LIMIT_ENABLED = True
    RATE_LIMIT_PER_MINUTE = 60

    # Security settings
    CORS_ENABLED = True
    CORS_ORIGINS = ['http://localhost:5000', 'http://127.0.0.1:5000']

    def __init__(self):
        # Load environment variables
        from dotenv import load_dotenv
        load_dotenv()

        # Basic Flask configuration
        self.SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
        self.DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'

        # Database
        self.DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/vireon_intel.db')

        # Create data directory if it doesn't exist
        os.makedirs(os.path.dirname(self.DATABASE_PATH), exist_ok=True)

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