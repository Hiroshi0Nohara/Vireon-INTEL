"""
Database utilities for Vireon-INTEL
SQLite database management with schema creation and migrations
"""

import sqlite3
import asyncio
import aiosqlite
from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import os
from pathlib import Path

from config import Config

class DatabaseManager:
    """
    Database manager for Vireon-INTEL
    Handles SQLite database operations, schema management, and data persistence
    """
    
    def __init__(self, db_path: Optional[str] = None):
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        
        # Ensure database directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
    
    async def init_database(self):
        """
        Initialize database with required tables.

        Delegates to the idempotent synchronous initializer so a DatabaseManager
        instance and the app factory produce the identical full schema.
        """
        import asyncio
        await asyncio.to_thread(init_db_sync, self.db_path)
        print(f"🗄️ Database initialized: {self.db_path}")
    
    async def create_investigations_table(self, db: aiosqlite.Connection):
        """Create investigations table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT NOT NULL,
                refined_query TEXT,
                status TEXT DEFAULT 'pending',
                results_count INTEGER DEFAULT 0,
                summary TEXT,
                report_path TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP
            )
        ''')
    
    async def create_crawl_results_table(self, db: aiosqlite.Connection):
        """Create crawl results table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS crawl_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                url TEXT NOT NULL,
                title TEXT,
                description TEXT,
                content TEXT,
                metadata TEXT,
                emails TEXT,
                links TEXT,
                link_status TEXT DEFAULT 'unknown',
                screenshot_path TEXT,
                content_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        ''')
        
        # Create indexes for better performance
        await db.execute('CREATE INDEX IF NOT EXISTS idx_crawl_results_investigation ON crawl_results(investigation_id)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_crawl_results_url ON crawl_results(url)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_crawl_results_status ON crawl_results(link_status)')
    
    async def create_ai_configs_table(self, db: aiosqlite.Connection):
        """Create AI configurations table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS ai_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                base_url TEXT NOT NULL,
                api_key TEXT,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Insert default configuration
        default_api_key = getattr(self.config, 'OPENROUTER_API_KEY', '')
        await db.execute('''
            INSERT OR IGNORE INTO ai_configs (provider, model_name, base_url, api_key)
            VALUES ('openrouter', 'deepseek/deepseek-r1-0528:free', 'https://openrouter.ai/api/v1', ?)
        ''', (default_api_key,))
    
    async def create_keyword_alerts_table(self, db: aiosqlite.Connection):
        """Create keyword monitoring table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS keyword_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT,
                content_snippet TEXT,
                first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                alert_count INTEGER DEFAULT 1,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        await db.execute('CREATE INDEX IF NOT EXISTS idx_keyword_alerts_keyword ON keyword_alerts(keyword)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_keyword_alerts_url ON keyword_alerts(url)')
    
    async def create_forum_posts_table(self, db: aiosqlite.Connection):
        """Create forum posts table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS forum_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                forum_url TEXT NOT NULL,
                thread_title TEXT,
                post_title TEXT,
                author TEXT,
                content TEXT,
                post_date TIMESTAMP,
                post_url TEXT,
                thread_url TEXT,
                replies_count INTEGER DEFAULT 0,
                views_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        ''')
        
        await db.execute('CREATE INDEX IF NOT EXISTS idx_forum_posts_investigation ON forum_posts(investigation_id)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_forum_posts_author ON forum_posts(author)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_forum_posts_forum ON forum_posts(forum_url)')
    
    async def create_link_verifications_table(self, db: aiosqlite.Connection):
        """Create link verifications table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS link_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                status TEXT NOT NULL,
                status_code INTEGER,
                response_time REAL,
                headers TEXT,
                security_analysis TEXT,
                content_analysis TEXT,
                verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        await db.execute('CREATE INDEX IF NOT EXISTS idx_link_verifications_url ON link_verifications(url)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_link_verifications_status ON link_verifications(status)')
    
    async def create_email_extractions_table(self, db: aiosqlite.Connection):
        """Create email extractions table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS email_extractions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                url TEXT NOT NULL,
                email TEXT NOT NULL,
                context TEXT,
                extraction_method TEXT,
                is_valid BOOLEAN DEFAULT 1,
                domain TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        ''')
        
        await db.execute('CREATE INDEX IF NOT EXISTS idx_email_extractions_investigation ON email_extractions(investigation_id)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_email_extractions_email ON email_extractions(email)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_email_extractions_domain ON email_extractions(domain)')
    
    async def create_screenshots_table(self, db: aiosqlite.Connection):
        """Create screenshots table"""
        await db.execute('''
            CREATE TABLE IF NOT EXISTS screenshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                url TEXT NOT NULL,
                screenshot_path TEXT NOT NULL,
                thumbnail_path TEXT,
                file_size INTEGER,
                width INTEGER,
                height INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        ''')
        
        await db.execute('CREATE INDEX IF NOT EXISTS idx_screenshots_investigation ON screenshots(investigation_id)')
        await db.execute('CREATE INDEX IF NOT EXISTS idx_screenshots_url ON screenshots(url)')

def get_db() -> sqlite3.Connection:
    """
    Get synchronous database connection
    Used for Flask routes that need immediate DB access
    """
    config = Config()
    db = sqlite3.connect(config.DATABASE_PATH)
    db.row_factory = sqlite3.Row  # Enable named access to columns
    return db


    async def create_onion_sites_table(self, db):
        await db.execute("""
            CREATE TABLE IF NOT EXISTS onion_sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE, name TEXT, category TEXT,
                source TEXT, status TEXT DEFAULT 'unknown',
                description TEXT, added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_checked TIMESTAMP
            )""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_onion_sites_url ON onion_sites(url)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_onion_sites_category ON onion_sites(category)")

    async def create_documents_index(self, db):
        await db.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE, title TEXT, body TEXT, category TEXT,
                content_hash TEXT, source TEXT, fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_documents_url ON documents(url)")
        await db.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
                title, body, url, content='documents', content_rowid='id')""")
        await db.execute("""
            CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
                INSERT INTO docs_fts(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""")
        await db.execute("""
            CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
                INSERT INTO docs_fts(docs_fts, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url); END""")
        await db.execute("""
            CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
                INSERT INTO docs_fts(docs_fts, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url);
                INSERT INTO docs_fts(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""")

    async def create_analysis_results_table(self, db):
        await db.execute("""
            CREATE TABLE IF NOT EXISTS analysis_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, analysis_type TEXT,
                threat_level TEXT, categories TEXT, entities TEXT, findings TEXT,
                analysis_json TEXT, analysis_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_analysis_results_url ON analysis_results(url)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_analysis_results_time ON analysis_results(analysis_timestamp)")

    async def create_monitor_tables(self, db):
        await db.execute("""
            CREATE TABLE IF NOT EXISTS monitor_keywords (
                id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL,
                category TEXT DEFAULT 'general', enabled BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_monitor_keywords_keyword ON monitor_keywords(keyword)")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL, url TEXT,
                title TEXT, snippet TEXT, severity TEXT DEFAULT 'info',
                status TEXT DEFAULT 'new', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_alerts_keyword ON alerts(keyword)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status)")

    async def create_license_table(self, db):
        await db.execute("""
            CREATE TABLE IF NOT EXISTS license_info (
                id INTEGER PRIMARY KEY AUTOINCREMENT, licensee TEXT, edition TEXT,
                seats INTEGER, machine_fingerprint TEXT,
                issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, valid_until TIMESTAMP,
                is_active BOOLEAN DEFAULT 1)""")

async def init_database():
    """
    Initialize database (async version).

    Delegates to the synchronous, idempotent schema initializer so both the
    async entry point (main.py) and the Flask app factory produce an identical
    schema regardless of how the process is launched.
    """
    import asyncio
    await asyncio.to_thread(init_db_sync)


_SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS investigations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL, refined_query TEXT,
        status TEXT DEFAULT 'pending', results_count INTEGER DEFAULT 0, summary TEXT,
        report_path TEXT, error_message TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        completed_at TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS crawl_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER, url TEXT NOT NULL,
        title TEXT, description TEXT, content TEXT, metadata TEXT, emails TEXT, links TEXT,
        link_status TEXT DEFAULT 'unknown', screenshot_path TEXT, content_hash TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (investigation_id) REFERENCES investigations (id))""",
    "CREATE INDEX IF NOT EXISTS idx_crawl_results_investigation ON crawl_results(investigation_id)",
    "CREATE INDEX IF NOT EXISTS idx_crawl_results_url ON crawl_results(url)",
    "CREATE INDEX IF NOT EXISTS idx_crawl_results_status ON crawl_results(link_status)",
    """CREATE TABLE IF NOT EXISTS ai_configs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, model_name TEXT NOT NULL,
        base_url TEXT NOT NULL, api_key TEXT, is_active BOOLEAN DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS keyword_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL, url TEXT NOT NULL,
        title TEXT, content_snippet TEXT, first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP, alert_count INTEGER DEFAULT 1,
        is_active BOOLEAN DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS forum_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER, forum_url TEXT NOT NULL,
        thread_title TEXT, post_title TEXT, author TEXT, content TEXT, post_date TIMESTAMP,
        post_url TEXT, thread_url TEXT, replies_count INTEGER DEFAULT 0, views_count INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (investigation_id) REFERENCES investigations (id))""",
    """CREATE TABLE IF NOT EXISTS link_verifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, status TEXT NOT NULL,
        status_code INTEGER, response_time REAL, headers TEXT, security_analysis TEXT,
        content_analysis TEXT, verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS email_extractions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER, url TEXT NOT NULL,
        email TEXT NOT NULL, context TEXT, extraction_method TEXT, is_valid BOOLEAN DEFAULT 1,
        domain TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (investigation_id) REFERENCES investigations (id))""",
    """CREATE TABLE IF NOT EXISTS screenshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id INTEGER, url TEXT NOT NULL,
        screenshot_path TEXT NOT NULL, thumbnail_path TEXT, file_size INTEGER, width INTEGER,
        height INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (investigation_id) REFERENCES investigations (id))""",
    """CREATE TABLE IF NOT EXISTS onion_sites (
        id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE, name TEXT, category TEXT,
        source TEXT, status TEXT DEFAULT 'unknown', description TEXT,
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, last_checked TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE, title TEXT, body TEXT,
        category TEXT, content_hash TEXT, source TEXT, fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
        title, body, url, content='documents', content_rowid='id')""",
    """CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
        INSERT INTO docs_fts(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""",
    """CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
        INSERT INTO docs_fts(docs_fts, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url); END""",
    """CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
        INSERT INTO docs_fts(docs_fts, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url);
        INSERT INTO docs_fts(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""",
    # Gold Master Dec-2026: trigram FTS for exact substring lookup
    # (56-char .onion / wallet / PGP fragments that unicode61 tokenizes away).
    """CREATE VIRTUAL TABLE IF NOT EXISTS docs_trigram USING fts5(
        title, body, url, content='documents', content_rowid='id', tokenize='trigram')""",
    """CREATE TRIGGER IF NOT EXISTS documents_tri_ai AFTER INSERT ON documents BEGIN
        INSERT INTO docs_trigram(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""",
    """CREATE TRIGGER IF NOT EXISTS documents_tri_ad AFTER DELETE ON documents BEGIN
        INSERT INTO docs_trigram(docs_trigram, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url); END""",
    """CREATE TRIGGER IF NOT EXISTS documents_tri_au AFTER UPDATE ON documents BEGIN
        INSERT INTO docs_trigram(docs_trigram, rowid, title, body, url) VALUES('delete', old.id, old.title, old.body, old.url);
        INSERT INTO docs_trigram(rowid, title, body, url) VALUES (new.id, new.title, new.body, new.url); END""",
    """CREATE TABLE IF NOT EXISTS analysis_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, analysis_type TEXT, threat_level TEXT,
        categories TEXT, entities TEXT, findings TEXT, analysis_json TEXT,
        analysis_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS monitor_keywords (
        id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL, category TEXT DEFAULT 'general',
        enabled BOOLEAN DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL, url TEXT, title TEXT,
        snippet TEXT, severity TEXT DEFAULT 'info', status TEXT DEFAULT 'new',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS license_info (
        id INTEGER PRIMARY KEY AUTOINCREMENT, licensee TEXT, edition TEXT, seats INTEGER,
        machine_fingerprint TEXT, issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        valid_until TIMESTAMP, is_active BOOLEAN DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS research_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        standalone TEXT,
        classification TEXT,
        sources TEXT,
        answer TEXT,
        candidate_count INTEGER DEFAULT 0,
        elapsed_ms INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_research_history_query ON research_history(query)",
    "CREATE INDEX IF NOT EXISTS idx_research_history_time ON research_history(created_at)",
    """CREATE TABLE IF NOT EXISTS page_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        title TEXT,
        observed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        first_seen TIMESTAMP,
        last_seen TIMESTAMP,
        change_type TEXT DEFAULT 'new',
        UNIQUE(url, content_hash)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_page_versions_url ON page_versions(url)",
    "CREATE INDEX IF NOT EXISTS idx_page_versions_hash ON page_versions(content_hash)",
]


def init_db_sync(db_path=None):
    """Create the application database schema synchronously. Idempotent."""
    import logging
    config = Config()
    path = db_path or config.DATABASE_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    try:
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            for stmt in _SCHEMA_STATEMENTS:
                db.execute(stmt)
            try:  # backfill trigram index for pre-existing documents
                db.execute("INSERT INTO docs_trigram(docs_trigram) VALUES('rebuild')")
            except Exception:
                pass
            default_key = getattr(config, 'OPENROUTER_API_KEY', '')
            db.execute(
                """INSERT OR IGNORE INTO ai_configs (provider, model_name, base_url, api_key)
                   VALUES ('openrouter', 'deepseek/deepseek-r1-0528:free', 'https://openrouter.ai/api/v1', ?)""",
                (default_key,))
            db.commit()
        return True
    except Exception as exc:
        logging.getLogger(__name__).error("Database init failed: %s", exc)
        return False


class DatabaseQueries:
    """
    Common database queries for Vireon-INTEL
    """
    
    @staticmethod
    async def save_investigation(query: str, refined_query: str = None) -> int:
        """Save new investigation and return ID"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            cursor = await db.execute('''
                INSERT INTO investigations (query, refined_query, status, created_at)
                VALUES (?, ?, 'running', ?)
            ''', (query, refined_query, datetime.utcnow()))
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def update_investigation_status(investigation_id: int, status: str, **kwargs):
        """Update investigation status and optional fields"""
        config = Config()
        
        # Build dynamic update query
        update_fields = ['status = ?']
        values = [status]
        
        for field, value in kwargs.items():
            if field in ['summary', 'report_path', 'error_message', 'results_count']:
                update_fields.append(f'{field} = ?')
                values.append(value)
        
        if status == 'completed':
            update_fields.append('completed_at = ?')
            values.append(datetime.utcnow())
        
        values.append(investigation_id)
        
        query = f'''
            UPDATE investigations 
            SET {', '.join(update_fields)}
            WHERE id = ?
        '''
        
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            await db.execute(query, values)
            await db.commit()
    
    @staticmethod
    async def save_crawl_result(investigation_id: int, result_data: Dict[str, Any]) -> int:
        """Save crawl result"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            cursor = await db.execute('''
                INSERT INTO crawl_results (
                    investigation_id, url, title, description, content,
                    metadata, emails, links, link_status, content_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                investigation_id,
                result_data.get('url', ''),
                result_data.get('title', ''),
                result_data.get('description', ''),
                result_data.get('content', ''),
                json.dumps(result_data.get('metadata', {})),
                json.dumps(result_data.get('emails', [])),
                json.dumps(result_data.get('links', [])),
                result_data.get('link_status', 'unknown'),
                result_data.get('content_hash', ''),
                datetime.utcnow()
            ))
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def save_forum_post(investigation_id: int, post_data: Dict[str, Any]) -> int:
        """Save forum post"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            cursor = await db.execute('''
                INSERT INTO forum_posts (
                    investigation_id, forum_url, thread_title, post_title,
                    author, content, post_date, post_url, thread_url,
                    replies_count, views_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                investigation_id,
                post_data.get('forum_url', ''),
                post_data.get('thread_title', ''),
                post_data.get('post_title', ''),
                post_data.get('author', ''),
                post_data.get('content', ''),
                post_data.get('post_date'),
                post_data.get('post_url', ''),
                post_data.get('thread_url', ''),
                post_data.get('replies_count', 0),
                post_data.get('views_count', 0),
                datetime.utcnow()
            ))
            await db.commit()
            return cursor.lastrowid
    
    @staticmethod
    async def save_email_extraction(investigation_id: int, url: str, emails: List[str]):
        """Save extracted emails"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            for email in emails:
                domain = email.split('@')[-1] if '@' in email else ''
                await db.execute('''
                    INSERT OR IGNORE INTO email_extractions (
                        investigation_id, url, email, domain, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                ''', (investigation_id, url, email, domain, datetime.utcnow()))
            await db.commit()
    
    @staticmethod
    async def save_keyword_alert(keyword: str, url: str, title: str, content_snippet: str):
        """Save keyword alert"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            # Check if alert already exists
            cursor = await db.execute('''
                SELECT id, alert_count FROM keyword_alerts 
                WHERE keyword = ? AND url = ?
            ''', (keyword, url))
            
            existing = await cursor.fetchone()
            
            if existing:
                # Update existing alert
                await db.execute('''
                    UPDATE keyword_alerts 
                    SET alert_count = alert_count + 1, last_seen = ?
                    WHERE id = ?
                ''', (datetime.utcnow(), existing[0]))
            else:
                # Create new alert
                await db.execute('''
                    INSERT INTO keyword_alerts (
                        keyword, url, title, content_snippet, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                ''', (keyword, url, title, content_snippet, datetime.utcnow()))
            
            await db.commit()
    
    @staticmethod
    async def get_investigation_results(investigation_id: int) -> Dict[str, Any]:
        """Get complete investigation results"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            db.row_factory = aiosqlite.Row
            
            # Get investigation details
            cursor = await db.execute('''
                SELECT * FROM investigations WHERE id = ?
            ''', (investigation_id,))
            investigation = await cursor.fetchone()
            
            if not investigation:
                return {}
            
            # Get crawl results
            cursor = await db.execute('''
                SELECT * FROM crawl_results WHERE investigation_id = ?
                ORDER BY created_at DESC
            ''', (investigation_id,))
            crawl_results = await cursor.fetchall()
            
            # Get forum posts
            cursor = await db.execute('''
                SELECT * FROM forum_posts WHERE investigation_id = ?
                ORDER BY created_at DESC
            ''', (investigation_id,))
            forum_posts = await cursor.fetchall()
            
            # Get email extractions
            cursor = await db.execute('''
                SELECT * FROM email_extractions WHERE investigation_id = ?
                ORDER BY created_at DESC
            ''', (investigation_id,))
            emails = await cursor.fetchall()
            
            # Get screenshots
            cursor = await db.execute('''
                SELECT * FROM screenshots WHERE investigation_id = ?
                ORDER BY created_at DESC
            ''', (investigation_id,))
            screenshots = await cursor.fetchall()
            
            return {
                'investigation': dict(investigation),
                'crawl_results': [dict(row) for row in crawl_results],
                'forum_posts': [dict(row) for row in forum_posts],
                'emails': [dict(row) for row in emails],
                'screenshots': [dict(row) for row in screenshots]
            }
    
    @staticmethod
    async def search_results(query: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Search through all results"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            db.row_factory = aiosqlite.Row
            
            search_query = f'%{query.lower()}%'
            
            cursor = await db.execute('''
                SELECT cr.*, i.query as investigation_query
                FROM crawl_results cr
                JOIN investigations i ON cr.investigation_id = i.id
                WHERE LOWER(cr.title) LIKE ? 
                   OR LOWER(cr.description) LIKE ?
                   OR LOWER(cr.content) LIKE ?
                ORDER BY cr.created_at DESC
                LIMIT ?
            ''', (search_query, search_query, search_query, limit))
            
            results = await cursor.fetchall()
            return [dict(row) for row in results]
    
    @staticmethod
    async def get_statistics() -> Dict[str, Any]:
        """Get database statistics"""
        config = Config()
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            stats = {}
            
            # Total investigations
            cursor = await db.execute('SELECT COUNT(*) FROM investigations')
            stats['total_investigations'] = (await cursor.fetchone())[0]
            
            # Total crawl results
            cursor = await db.execute('SELECT COUNT(*) FROM crawl_results')
            stats['total_crawl_results'] = (await cursor.fetchone())[0]
            
            # Total forum posts
            cursor = await db.execute('SELECT COUNT(*) FROM forum_posts')
            stats['total_forum_posts'] = (await cursor.fetchone())[0]
            
            # Total emails
            cursor = await db.execute('SELECT COUNT(*) FROM email_extractions')
            stats['total_emails'] = (await cursor.fetchone())[0]
            
            # Unique domains
            cursor = await db.execute('SELECT COUNT(DISTINCT domain) FROM email_extractions')
            stats['unique_email_domains'] = (await cursor.fetchone())[0]
            
            # Active keyword alerts
            cursor = await db.execute('SELECT COUNT(*) FROM keyword_alerts WHERE is_active = 1')
            stats['active_keyword_alerts'] = (await cursor.fetchone())[0]
            
            # Recent activity (last 24 hours)
            cursor = await db.execute('''
                SELECT COUNT(*) FROM investigations 
                WHERE created_at > datetime('now', '-1 day')
            ''')
            stats['investigations_last_24h'] = (await cursor.fetchone())[0]
            
            return stats

async def cleanup_database():
    """
    Clean up old data and optimize database
    """
    config = Config()
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        # Delete old completed investigations (older than 30 days)
        await db.execute('''
            DELETE FROM investigations 
            WHERE status = 'completed' 
            AND completed_at < datetime('now', '-30 days')
        ''')
        
        # Clean up orphaned records
        await db.execute('''
            DELETE FROM crawl_results 
            WHERE investigation_id NOT IN (SELECT id FROM investigations)
        ''')
        
        await db.execute('''
            DELETE FROM forum_posts 
            WHERE investigation_id NOT IN (SELECT id FROM investigations)
        ''')
        
        await db.execute('''
            DELETE FROM email_extractions 
            WHERE investigation_id NOT IN (SELECT id FROM investigations)
        ''')
        
        # Vacuum database
        await db.execute('VACUUM')
        await db.commit()
        
        print("🧹 Database cleanup completed")
