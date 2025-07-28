"""
Database Manager - Handles SQLite database operations for investigation data
"""

import sqlite3
import aiosqlite
import json
import logging
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from pathlib import Path

class DatabaseManager:
    """Manages SQLite database for investigation results and metadata"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('DatabaseManager')
        
        # Database configuration
        db_path = config.get('path', 'Database/vireon.db')
        self.db_path = self._resolve_db_path(db_path)
        self.auto_backup = config.get('auto_backup', True)
        self.backup_interval = config.get('backup_interval_hours', 24)
        self.max_backups = config.get('max_backups', 10)
        
        # Ensure database directory exists
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
    def _resolve_db_path(self, db_path: str) -> str:
        """Resolve database path relative to application directory"""
        if os.path.isabs(db_path):
            return db_path
        
        # Get application data directory
        if os.name == 'nt':  # Windows
            app_data = os.path.join(os.environ['APPDATA'], 'VireonIntel')
        else:
            app_data = os.path.expanduser('~/.vireon_intel')
        
        os.makedirs(app_data, exist_ok=True)
        return os.path.join(app_data, db_path)
    
    async def initialize(self):
        """Initialize database with required tables"""
        self.logger.info(f"Initializing database: {self.db_path}")
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Read and execute schema
                schema_path = os.path.join(os.path.dirname(__file__), '..', 'Database', 'schema.sql')
                if os.path.exists(schema_path):
                    with open(schema_path, 'r') as f:
                        schema = f.read()
                    await db.executescript(schema)
                else:
                    # Create tables inline if schema file not found
                    await self._create_tables(db)
                
                await db.commit()
                
            self.logger.info("Database initialized successfully")
            
            # Create backup if enabled
            if self.auto_backup:
                await self._create_backup()
                
        except Exception as e:
            self.logger.error(f"Failed to initialize database: {e}")
            raise
    
    async def _create_tables(self, db: aiosqlite.Connection):
        """Create database tables"""
        
        # Investigations table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                target TEXT NOT NULL,
                search_type TEXT,
                description TEXT,
                created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                modified_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'active',
                parameters TEXT,  -- JSON
                result_count INTEGER DEFAULT 0
            )
        """)
        
        # Crawl results table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS crawl_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                url TEXT NOT NULL,
                title TEXT,
                description TEXT,
                content TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT TRUE,
                response_code INTEGER,
                response_time TEXT,
                screenshot_path TEXT,
                source TEXT,
                depth INTEGER DEFAULT 0,
                parent_url TEXT,
                metadata TEXT,  -- JSON
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        """)
        
        # Emails table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                result_id INTEGER,
                email TEXT NOT NULL,
                domain TEXT,
                discovered_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                verification_status TEXT,
                FOREIGN KEY (result_id) REFERENCES crawl_results (id),
                UNIQUE(result_id, email)
            )
        """)
        
        # Links table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                result_id INTEGER,
                url TEXT NOT NULL,
                link_text TEXT,
                link_type TEXT,  -- internal, external, onion
                is_verified BOOLEAN DEFAULT FALSE,
                discovered_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (result_id) REFERENCES crawl_results (id)
            )
        """)
        
        # Keywords table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS keywords (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                result_id INTEGER,
                keyword TEXT NOT NULL,
                frequency INTEGER DEFAULT 1,
                context TEXT,
                FOREIGN KEY (result_id) REFERENCES crawl_results (id)
            )
        """)
        
        # AI analysis table
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ai_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                investigation_id INTEGER,
                analysis_type TEXT,
                prompt_hash TEXT,
                model_used TEXT,
                analysis_result TEXT,
                created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (investigation_id) REFERENCES investigations (id)
            )
        """)
        
        # Create indexes for performance
        await db.execute("CREATE INDEX IF NOT EXISTS idx_crawl_results_url ON crawl_results(url)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_crawl_results_timestamp ON crawl_results(timestamp)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_emails_email ON emails(email)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_links_url ON links(url)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_keywords_keyword ON keywords(keyword)")
    
    async def create_investigation(self, name: str, target: str, search_type: str,
                                 description: str = "", parameters: Dict[str, Any] = None) -> int:
        """Create a new investigation record"""
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO investigations (name, target, search_type, description, parameters)
                VALUES (?, ?, ?, ?, ?)
            """, (name, target, search_type, description, 
                  json.dumps(parameters) if parameters else "{}"))
            
            investigation_id = cursor.lastrowid
            await db.commit()
            
            self.logger.info(f"Created investigation {investigation_id}: {name}")
            return investigation_id
    
    async def save_result(self, result: Dict[str, Any], investigation_id: int = None) -> int:
        """Save a crawl result to the database"""
        
        async with aiosqlite.connect(self.db_path) as db:
            try:
                # Insert main result
                cursor = await db.execute("""
                    INSERT INTO crawl_results (
                        investigation_id, url, title, description, content,
                        is_active, response_code, response_time, screenshot_path,
                        source, depth, parent_url, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    investigation_id,
                    result.get('url', ''),
                    result.get('title', ''),
                    result.get('description', ''),
                    result.get('content', ''),
                    result.get('is_active', True),
                    result.get('response_code', 0),
                    result.get('response_time', ''),
                    result.get('screenshot_path', ''),
                    result.get('source', ''),
                    result.get('depth', 0),
                    result.get('parent_url', ''),
                    json.dumps(result.get('metadata', {}))
                ))
                
                result_id = cursor.lastrowid
                
                # Save emails
                emails = result.get('emails', [])
                for email in emails:
                    domain = email.split('@')[1] if '@' in email else ''
                    await db.execute("""
                        INSERT OR IGNORE INTO emails (result_id, email, domain)
                        VALUES (?, ?, ?)
                    """, (result_id, email, domain))
                
                # Save links
                links = result.get('links', [])
                for link in links:
                    link_type = 'onion' if '.onion' in link else 'external'
                    await db.execute("""
                        INSERT INTO links (result_id, url, link_type)
                        VALUES (?, ?, ?)
                    """, (result_id, link, link_type))
                
                # Save keywords
                keywords = result.get('keywords', [])
                for keyword in keywords:
                    await db.execute("""
                        INSERT INTO keywords (result_id, keyword)
                        VALUES (?, ?)
                    """, (result_id, keyword))
                
                await db.commit()
                self.logger.debug(f"Saved result {result_id}: {result.get('url', 'Unknown')}")
                
                return result_id
                
            except Exception as e:
                await db.rollback()
                self.logger.error(f"Failed to save result: {e}")
                raise
    
    async def get_investigation_results(self, investigation_id: int) -> List[Dict[str, Any]]:
        """Get all results for an investigation"""
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            cursor = await db.execute("""
                SELECT * FROM crawl_results 
                WHERE investigation_id = ? 
                ORDER BY timestamp DESC
            """, (investigation_id,))
            
            rows = await cursor.fetchall()
            results = []
            
            for row in rows:
                result = dict(row)
                
                # Get emails
                email_cursor = await db.execute("""
                    SELECT email FROM emails WHERE result_id = ?
                """, (result['id'],))
                emails = [row[0] for row in await email_cursor.fetchall()]
                result['emails'] = emails
                
                # Get links
                link_cursor = await db.execute("""
                    SELECT url, link_type FROM links WHERE result_id = ?
                """, (result['id'],))
                links = [row[0] for row in await link_cursor.fetchall()]
                result['links'] = links
                
                # Get keywords
                keyword_cursor = await db.execute("""
                    SELECT keyword FROM keywords WHERE result_id = ?
                """, (result['id'],))
                keywords = [row[0] for row in await keyword_cursor.fetchall()]
                result['keywords'] = keywords
                
                # Parse metadata JSON
                if result['metadata']:
                    try:
                        result['metadata'] = json.loads(result['metadata'])
                    except:
                        result['metadata'] = {}
                
                results.append(result)
            
            return results
    
    async def get_recent_results(self, limit: int = 100, days: int = 7) -> List[Dict[str, Any]]:
        """Get recent results from all investigations"""
        
        cutoff_date = datetime.now() - timedelta(days=days)
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            cursor = await db.execute("""
                SELECT * FROM crawl_results 
                WHERE timestamp > ? 
                ORDER BY timestamp DESC 
                LIMIT ?
            """, (cutoff_date.isoformat(), limit))
            
            rows = await cursor.fetchall()
            results = []
            
            for row in rows:
                result = dict(row)
                
                # Get associated data (simplified for performance)
                email_cursor = await db.execute("""
                    SELECT COUNT(*) FROM emails WHERE result_id = ?
                """, (result['id'],))
                result['email_count'] = (await email_cursor.fetchone())[0]
                
                link_cursor = await db.execute("""
                    SELECT COUNT(*) FROM links WHERE result_id = ?
                """, (result['id'],))
                result['link_count'] = (await link_cursor.fetchone())[0]
                
                results.append(result)
            
            return results
    
    async def search_results(self, query: str, investigation_id: int = None) -> List[Dict[str, Any]]:
        """Search results by content, title, or URL"""
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            search_query = f"%{query}%"
            
            if investigation_id:
                cursor = await db.execute("""
                    SELECT * FROM crawl_results 
                    WHERE investigation_id = ? AND (
                        url LIKE ? OR title LIKE ? OR description LIKE ? OR content LIKE ?
                    )
                    ORDER BY timestamp DESC
                """, (investigation_id, search_query, search_query, search_query, search_query))
            else:
                cursor = await db.execute("""
                    SELECT * FROM crawl_results 
                    WHERE url LIKE ? OR title LIKE ? OR description LIKE ? OR content LIKE ?
                    ORDER BY timestamp DESC
                """, (search_query, search_query, search_query, search_query))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get database statistics"""
        
        async with aiosqlite.connect(self.db_path) as db:
            stats = {}
            
            # Total investigations
            cursor = await db.execute("SELECT COUNT(*) FROM investigations")
            stats['total_investigations'] = (await cursor.fetchone())[0]
            
            # Total results
            cursor = await db.execute("SELECT COUNT(*) FROM crawl_results")
            stats['total_results'] = (await cursor.fetchone())[0]
            
            # Active results
            cursor = await db.execute("SELECT COUNT(*) FROM crawl_results WHERE is_active = 1")
            stats['active_results'] = (await cursor.fetchone())[0]
            
            # Total emails
            cursor = await db.execute("SELECT COUNT(*) FROM emails")
            stats['total_emails'] = (await cursor.fetchone())[0]
            
            # Total links
            cursor = await db.execute("SELECT COUNT(*) FROM links")
            stats['total_links'] = (await cursor.fetchone())[0]
            
            # Unique domains
            cursor = await db.execute("""
                SELECT COUNT(DISTINCT substr(url, instr(url, '://') + 3, instr(substr(url, instr(url, '://') + 3), '/') - 1))
                FROM crawl_results
            """)
            stats['unique_domains'] = (await cursor.fetchone())[0]
            
            # Recent activity (last 24 hours)
            yesterday = datetime.now() - timedelta(days=1)
            cursor = await db.execute("""
                SELECT COUNT(*) FROM crawl_results WHERE timestamp > ?
            """, (yesterday.isoformat(),))
            stats['recent_results'] = (await cursor.fetchone())[0]
            
            # Database size
            stats['database_size'] = os.path.getsize(self.db_path)
            
            return stats
    
    async def _create_backup(self):
        """Create database backup"""
        try:
            backup_dir = os.path.join(os.path.dirname(self.db_path), 'backups')
            os.makedirs(backup_dir, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_path = os.path.join(backup_dir, f'vireon_backup_{timestamp}.db')
            
            # Copy database file
            import shutil
            shutil.copy2(self.db_path, backup_path)
            
            self.logger.info(f"Database backup created: {backup_path}")
            
            # Clean old backups
            await self._cleanup_old_backups(backup_dir)
            
        except Exception as e:
            self.logger.error(f"Failed to create backup: {e}")
    
    async def _cleanup_old_backups(self, backup_dir: str):
        """Remove old backup files"""
        try:
            backup_files = []
            for file in os.listdir(backup_dir):
                if file.startswith('vireon_backup_') and file.endswith('.db'):
                    file_path = os.path.join(backup_dir, file)
                    backup_files.append((file_path, os.path.getmtime(file_path)))
            
            # Sort by modification time (newest first)
            backup_files.sort(key=lambda x: x[1], reverse=True)
            
            # Remove old backups
            if len(backup_files) > self.max_backups:
                for file_path, _ in backup_files[self.max_backups:]:
                    os.remove(file_path)
                    self.logger.info(f"Removed old backup: {file_path}")
                    
        except Exception as e:
            self.logger.error(f"Failed to cleanup old backups: {e}")
    
    async def close(self):
        """Close database connections"""
        self.logger.info("Database manager shutdown")
