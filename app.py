"""
Flask application factory and routes for Vireon-INTEL web interface
"""

import os
import json
import asyncio
import threading
import inspect
from datetime import datetime
import time as _time

_PROCESS_STARTED_AT = _time.time()
from flask import Flask, render_template, request, jsonify, send_from_directory

from config import Config
# from models import Investigation, AIModel, CrawlResult  # These will be handled by database queries
from core.ai_client import AIClient
from core.tor_manager import TorManager
from core.search.ahmia_search import AhmiaSearch
from core.search.torch_search import TorchSearch
from core.search.multi_engine_search import MultiEngineSearch
from core.crawlers.torbot_crawler import TorBotCrawler
from core.crawlers.onion_crawler import OnionCrawler
from core.crawlers.forum_scraper import ForumScraper
from core.crawlers.enhanced_crawler import EnhancedCrawler
from core.crawlers.crawl4ai_adapter import Crawl4AIAdapter
from core.crawlers.browser_use_agent import BrowserUseAgent
from core.crawlers.dread_scraper import DreadScraper
from core.workers import get_pool
from core.scrapers.universal_scraper import UniversalScraper
from core.analyzers.metadata_extractor import MetadataExtractor
from core.analyzers.email_extractor import EmailExtractor
from core.analyzers.link_verifier import LinkVerifier
from core.analyzers.advanced_analyzers import ComprehensiveAnalyzer
from utils.database import get_db, init_db_sync
from utils.report_generator import ReportGenerator
from utils.screenshot_capture import ScreenshotCapture
from core.activity_logger import get_activity_logger

def create_app():
    """Create and configure Flask application"""
    app = Flask(__name__, 
                static_folder='static',
                template_folder='templates')
    
    app.config.from_object(Config)
    
    # Bootstrap the local database schema (idempotent) so the app is fully
    # self-contained under flask run / gunicorn / waitress / uwsgi.
    init_db_sync()

    # Security headers on every response (sellable-product hardening).
    @app.after_request
    def _security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-XSS-Protection", "1; mode=block")
        resp.headers.setdefault("Server", "Vireon-INTEL")
        return resp

    # Auto-provision on first run: if the onion directory is empty, load the
    # bundled seed list so /api/directory is populated out-of-the-box.
    try:
        from core.data.seed_loader import SeedLoader
        _sl = SeedLoader()
        if _sl.count() == 0:
            print(f"📦 Auto-provisioned onion directory: {_sl.load_bundled_seedlist()}")
    except Exception as _e:  # pragma: no cover - never block startup
        print(f"⚠ Seed auto-provision skipped: {_e}")

    # Initialize components
    ai_client = AIClient()
    tor_manager = TorManager()
    
    # Enhanced search engines
    search_engines = {
        'ahmia': AhmiaSearch(),
        'torch': TorchSearch(),
        'multi_engine': MultiEngineSearch()
    }
    
    # Enhanced crawlers
    crawlers = {
        'torbot': TorBotCrawler(),
        'onion': OnionCrawler(),
        'forum': ForumScraper(),
        'enhanced': EnhancedCrawler(),
        'universal': UniversalScraper(),
        'crawl4ai': Crawl4AIAdapter(),
        'browser_use': BrowserUseAgent(),
        'dread': DreadScraper()
    }
    
    # Enhanced analyzers
    analyzers = {
        'metadata': MetadataExtractor(),
        'email': EmailExtractor(),
        'link_verifier': LinkVerifier(),
        'comprehensive': ComprehensiveAnalyzer()
    }
    
    report_generator = ReportGenerator()
    screenshot_capture = ScreenshotCapture()
    
    # Initialize activity logger
    activity_logger = get_activity_logger()
    activity_logger.start_logging()
    activity_logger.log_activity('SYSTEM', 'Enhanced Vireon-INTEL started', {
        'search_engines': len(search_engines),
        'crawlers': len(crawlers), 
        'analyzers': len(analyzers),
        'enhanced_features': 'All 23 scraper projects integrated',
        'flask_debug': app.debug
    })
    
    # Register enhanced API routes
    from api.enhanced_routes import enhanced_bp
    app.register_blueprint(enhanced_bp)
    
    @app.route('/')
    def index():
        """Main dashboard page"""
        # Get basic statistics for dashboard
        try:
            import sqlite3
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                
                # Get investigation count
                cursor.execute("SELECT COUNT(*) FROM investigations")
                investigation_count = cursor.fetchone()[0]
                
                # Get result count
                cursor.execute("SELECT COUNT(*) FROM crawl_results")
                result_count = cursor.fetchone()[0]
                
                # Get recent investigations
                cursor.execute("""
                    SELECT id, query, status, created_at 
                    FROM investigations 
                    ORDER BY created_at DESC 
                    LIMIT 5
                """)
                recent_investigations = cursor.fetchall()
                
        except Exception as e:
            print(f"Database error: {e}")
            investigation_count = 0
            result_count = 0
            recent_investigations = []
        
        stats = {
            'total_investigations': investigation_count,
            'total_results': result_count,
            'total_tools': len(search_engines) + len(crawlers) + len(analyzers),  # real, factory-built
            'active_connections': 1 if tor_manager.is_connected() else 0
        }
        
        # Add system status for template
        system_status = {
            'application': 'Online',
            'tor_status': 'Connected' if tor_manager.is_connected() else 'Disconnected',
            'database': 'Active',
            'ai_client': 'Ready'
        }
        
        # Add tor_status specifically for template compatibility
        tor_status = {
            'connected': tor_manager.is_connected(),
            'status': 'Connected' if tor_manager.is_connected() else 'Disconnected'
        }
        
        # Add ai_status for template
        ai_status = {
            'status': 'Available',
            'connected': True
        }
        
        # Add database_status for template
        database_status = {
            'status': 'Connected',
            'connected': True
        }
        
        return render_template('dashboard.html', 
                             stats=stats,
                             recent_investigations=recent_investigations,
                             system_status=system_status,
                             tor_status=tor_status,
                             ai_status=ai_status,
                             database_status=database_status)
    
    @app.route('/api/status')
    def status():
        """Get system status"""
        return jsonify({
            'status': 'online',
            'timestamp': datetime.utcnow().isoformat(),
            'tor_status': tor_manager.is_connected(),
            'version': '1.0.0'
        })
    
    @app.route('/api/ai/models', methods=['GET'])
    def get_ai_models():
        """Get available AI models"""
        return jsonify({
            'models': [
                {
                    'id': 'deepseek/deepseek-r1-0528:free',
                    'name': 'DeepSeek R1-0528 (Free)',
                    'provider': 'OpenRouter',
                    'free': True
                },
                {
                    'id': 'openai/gpt-4o',
                    'name': 'GPT-4o',
                    'provider': 'OpenAI',
                    'free': False
                },
                {
                    'id': 'anthropic/claude-3-5-sonnet',
                    'name': 'Claude 3.5 Sonnet',
                    'provider': 'Anthropic',
                    'free': False
                },
                {
                    'id': 'google/gemini-2-flash',
                    'name': 'Gemini 2.0 Flash',
                    'provider': 'Google',
                    'free': False
                }
            ]
        })
    
    def _mask_key(key):
        """Never send a real API key back to the browser."""
        if not key:
            return None
        if len(key) <= 8:
            return "*" * len(key)
        return f"{key[:4]}{'*' * (len(key) - 8)}{key[-4:]}"

    @app.route('/api/ai/config', methods=['GET', 'POST'])
    def ai_config():
        """Get or update AI configuration (provider, model, base_url, api_key)"""
        db = get_db()

        if request.method == 'GET':
            config = db.execute(
                'SELECT * FROM ai_configs WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1'
            ).fetchone()
            if not config:
                config = db.execute(
                    'SELECT * FROM ai_configs ORDER BY created_at DESC LIMIT 1').fetchone()
            if config:
                return jsonify({
                    'provider': config['provider'], 'model_name': config['model_name'],
                    'base_url': config['base_url'], 'api_key': _mask_key(config['api_key']),
                    'has_api_key': bool(config['api_key'])})
            return jsonify({
                'provider': 'openrouter', 'model_name': 'deepseek/deepseek-r1-0528:free',
                'base_url': 'https://openrouter.ai/api/v1', 'api_key': None,
                'has_api_key': False})

        data = request.get_json(silent=True) or {}
        provider = (data.get('provider') or '').strip().lower()
        model_name = (data.get('model_name') or '').strip()
        base_url = (data.get('base_url') or '').strip()
        if not provider or not model_name:
            return jsonify({'error': 'provider and model_name are required'}), 400
        new_key = (data.get('api_key') or '').strip()
        existing = db.execute(
            'SELECT * FROM ai_configs ORDER BY created_at DESC LIMIT 1').fetchone()
        if existing and (not new_key or '*' in new_key):
            new_key = existing['api_key'] or ''
        db.execute('UPDATE ai_configs SET is_active = 0')
        db.execute('''
            INSERT INTO ai_configs (provider, model_name, base_url, api_key, is_active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
        ''', (provider, model_name, base_url, new_key, datetime.utcnow()))
        db.commit()
        return jsonify({'message': 'AI configuration updated successfully',
                        'has_api_key': bool(new_key)})

    @app.route('/api/ai/test', methods=['POST'])
    def ai_test():
        """Test the currently-configured AI provider connection."""
        db = get_db()
        config = db.execute(
            'SELECT * FROM ai_configs WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1'
        ).fetchone()
        if not config:
            return jsonify({'success': False, 'error': 'No AI configuration set'}), 400
        try:
            return jsonify(asyncio.run(ai_client.test_connection(dict(config))))
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 200

    @app.route('/api/investigate', methods=['POST'])
    def start_investigation():
        """Start a new OSINT investigation"""
        data = request.get_json(silent=True) or {}
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({'error': 'Query is required'}), 400
        
        # Create investigation record
        db = get_db()
        cursor = db.execute('''
            INSERT INTO investigations (query, status, created_at)
            VALUES (?, ?, ?)
        ''', (query, 'running', datetime.utcnow()))
        db.commit()
        
        investigation_id = cursor.lastrowid

        # Run the investigation on a background thread with its own event loop.
        # Flask handlers are synchronous, so asyncio.create_task() would fail.
        def _run():
            try:
                asyncio.run(run_investigation(investigation_id, query, data.get('options', {})))
            except Exception as exc:  # pragma: no cover
                db2 = get_db()
                db2.execute("UPDATE investigations SET status='failed', error_message=? WHERE id=?",
                            (str(exc), investigation_id))
                db2.commit()

        threading.Thread(target=_run, daemon=True).start()
        
        return jsonify({
            'investigation_id': investigation_id,
            'message': 'Investigation started successfully'
        })
    
    @app.route('/api/investigations')
    def get_investigations():
        """Get all investigations"""
        db = get_db()
        investigations = db.execute('''
            SELECT * FROM investigations 
            ORDER BY created_at DESC 
            LIMIT 50
        ''').fetchall()
        
        return jsonify([dict(inv) for inv in investigations])
    
    @app.route('/api/investigations/<int:investigation_id>')
    def get_investigation(investigation_id):
        """Get specific investigation details"""
        db = get_db()
        investigation = db.execute('''
            SELECT * FROM investigations WHERE id = ?
        ''', (investigation_id,)).fetchone()
        
        if not investigation:
            return jsonify({'error': 'Investigation not found'}), 404
        
        # Get results
        results = db.execute('''
            SELECT * FROM crawl_results WHERE investigation_id = ?
        ''', (investigation_id,)).fetchall()
        
        return jsonify({
            'investigation': dict(investigation),
            'results': [dict(result) for result in results]
        })
    
    @app.route('/api/investigations/<int:investigation_id>/report')
    def download_report(investigation_id):
        """Download investigation report"""
        report_path = f"reports/investigation_{investigation_id}_report.json"
        
        if os.path.exists(report_path):
            return send_from_directory('reports', f'investigation_{investigation_id}_report.json')
        else:
            return jsonify({'error': 'Report not found'}), 404
    
    @app.route('/api/tools')
    def get_tools():
        """Get available OSINT tools"""
        return jsonify({
            'search_engines': [
                {'id': 'ahmia', 'name': 'Ahmia', 'description': 'Tor hidden service search'},
                {'id': 'torch', 'name': 'TORCH', 'description': 'Tor search engine'}
            ],
            'crawlers': [
                {'id': 'torbot', 'name': 'TorBot', 'description': 'Fast .onion crawler'},
                {'id': 'onion', 'name': 'OnionCrawler', 'description': 'Comprehensive site crawler'},
                {'id': 'forum', 'name': 'ForumScraper', 'description': 'Specialized forum scraper'}
            ],
            'analyzers': [
                {'id': 'metadata', 'name': 'Metadata Extractor', 'description': 'Extract page metadata'},
                {'id': 'email', 'name': 'Email Extractor', 'description': 'Find email addresses'},
                {'id': 'link_verifier', 'name': 'Link Verifier', 'description': 'Verify link status'}
            ]
        })
    
    @app.route('/api/tor/status')
    def tor_status():
        """Get Tor connection status"""
        return jsonify({
            'connected': tor_manager.is_connected(),
            'circuit_id': tor_manager.get_circuit_id() if tor_manager.is_connected() else None,
            'ip_address': tor_manager.get_current_ip() if tor_manager.is_connected() else None
        })
    
    @app.route('/api/tor/new-identity', methods=['POST'])
    def new_tor_identity():
        """Request new Tor identity"""
        activity_logger.log_tor_operation('new_identity_request', 'initiated', {
            'user_ip': request.remote_addr
        })
        success = tor_manager.new_identity()
        activity_logger.log_tor_operation('new_identity_request', 'success' if success else 'failed')
        return jsonify({
            'success': success,
            'message': 'New identity requested' if success else 'Failed to request new identity'
        })
    
    @app.route('/console')
    def console():
        """Activity console page"""
        activity_logger.log_ui_interaction('activity_console', 'page_load', {
            'user_agent': request.headers.get('User-Agent', 'Unknown'),
            'remote_addr': request.remote_addr
        })
        return render_template('console.html')
    
    @app.route('/api/console/logs')
    def get_console_logs():
        """Get recent console activity logs"""
        try:
            limit = request.args.get('limit', 100, type=int)
            category = request.args.get('category', None)
            
            if category:
                logs = activity_logger.get_logs_by_category(category, limit)
            else:
                logs = activity_logger.get_recent_logs(limit)
                
            return jsonify({
                'logs': logs,
                'total_count': len(activity_logger.log_entries),
                'current_time': datetime.now().isoformat()
            })
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/console/logs/export', methods=['POST'])
    def export_console_logs():
        """Export console logs to file"""
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'vireon_logs_{timestamp}.json'
            filepath = os.path.join('logs', filename)
            
            activity_logger.export_logs_json(filepath)
            
            return jsonify({
                'success': True,
                'filename': filename,
                'filepath': filepath
            })
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    async def run_investigation(investigation_id, query, options):
        """Run investigation in background"""
        db = get_db()
        
        try:
            # AI-powered query refinement
            refined_query = await ai_client.refine_query(query)
            
            # Update investigation with refined query
            db.execute('''
                UPDATE investigations 
                SET refined_query = ?, status = ? 
                WHERE id = ?
            ''', (refined_query, 'searching', investigation_id))
            db.commit()
            
            # Search across multiple engines. Implementations differ: async
            # returning a list, or sync returning a dict with a 'results' key.
            all_results = []
            for engine_name, engine in search_engines.items():
                try:
                    if inspect.iscoroutinefunction(engine.search):
                        raw = await engine.search(refined_query, max_results=25)
                    else:
                        raw = engine.search(refined_query, max_results=25)
                    if isinstance(raw, dict):
                        raw = raw.get('results', raw.get('onions', []))
                    if isinstance(raw, list):
                        for item in raw:
                            if isinstance(item, dict) and item.get('url'):
                                item.setdefault('source', engine_name)
                                all_results.append(item)
                except Exception as e:
                    print(f"Search engine {engine_name} failed: {e}")
            
            # Remove duplicates
            unique_results = {}
            for result in all_results:
                unique_results[result['url']] = result
            
            results = list(unique_results.values())
            
            # Update status
            db.execute('''
                UPDATE investigations 
                SET status = ?, results_count = ? 
                WHERE id = ?
            ''', ('analyzing', len(results), investigation_id))
            db.commit()
            
            # Analyze results
            analyzed_results = []
            for result in results[:50]:  # Limit to 50 for performance
                try:
                    # Extract metadata
                    metadata = await analyzers['metadata'].extract(result['url'])
                    
                    # Extract emails
                    emails = await analyzers['email'].extract(result['url'])
                    
                    # Verify link
                    link_status = await analyzers['link_verifier'].verify(result['url'])
                    
                    analyzed_result = {
                        **result,
                        'metadata': metadata,
                        'emails': emails,
                        'link_status': link_status,
                        'analyzed_at': datetime.utcnow().isoformat()
                    }
                    
                    analyzed_results.append(analyzed_result)
                    
                    # Save to database
                    db.execute('''
                        INSERT INTO crawl_results (
                            investigation_id, url, title, description, 
                            metadata, emails, link_status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        investigation_id,
                        result['url'],
                        result.get('title', ''),
                        result.get('description', ''),
                        json.dumps(metadata),
                        json.dumps(emails),
                        link_status,
                        datetime.utcnow()
                    ))
                    
                except Exception as e:
                    print(f"Analysis failed for {result['url']}: {e}")
            
            db.commit()
            
            # Generate AI summary
            try:
                summary = await ai_client.generate_summary(query, analyzed_results)
            except Exception as e:
                summary = f"AI summary generation failed: {str(e)}"
            
            # Generate report
            report_path = report_generator.generate_investigation_report(investigation_id)
            
            # Update investigation as completed
            db.execute('''
                UPDATE investigations 
                SET status = ?, summary = ?, report_path = ?, completed_at = ?
                WHERE id = ?
            ''', ('completed', summary, report_path, datetime.utcnow(), investigation_id))
            db.commit()
            
        except Exception as e:
            # Mark investigation as failed
            db.execute('''
                UPDATE investigations 
                SET status = ?, error_message = ?
                WHERE id = ?
            ''', ('failed', str(e), investigation_id))
            db.commit()
            print(f"Investigation {investigation_id} failed: {e}")
        # NOTE: do NOT close the factory-shared ai_client / search engines
        # here. Concurrent investigations share them; one job finishing must
        # not kill another job's in-flight session. AIClient.get_session()
        # already rebuilds its aiohttp session per event loop.
    
    @app.route('/api/statistics', methods=['GET'])
    def get_statistics():
        """Get system statistics"""
        try:
            import sqlite3
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                
                cursor.execute("SELECT COUNT(*) FROM investigations")
                total_investigations = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM crawl_results")
                total_results = cursor.fetchone()[0]
                
                return jsonify({
                    'total_investigations': total_investigations,
                    'total_results': total_results,
                    'total_tools': len(search_engines) + len(crawlers) + len(analyzers),
                    'active_connections': 1 if tor_manager.is_connected() else 0
                })
        except Exception:
            return jsonify({
                'total_investigations': 0,
                'total_results': 0,
                'total_tools': len(search_engines) + len(crawlers) + len(analyzers),
                'active_connections': 0
            })
    
    def _day_buckets():
        """Real last-7-days counts from the DB (zero fake counters, Blueprint law 4c)."""
        import sqlite3 as _sq
        from datetime import timedelta as _td
        today = datetime.utcnow().date()
        days = [today - _td(days=i) for i in range(6, -1, -1)]
        keys = [d.isoformat() for d in days]
        inv = {k: 0 for k in keys}; res = {k: 0 for k in keys}; done = {k: 0 for k in keys}
        try:
            with _sq.connect(Config.DATABASE_PATH) as conn:
                for created, status in conn.execute(
                        "SELECT substr(created_at,1,10), status FROM investigations"):
                    if created in inv:
                        inv[created] += 1
                        if status == 'completed':
                            done[created] += 1
                for (created,) in conn.execute(
                        "SELECT substr(created_at,1,10) FROM crawl_results"):
                    if created in res:
                        res[created] += 1
        except Exception:
            pass
        return ([d.strftime('%m-%d') for d in days],
                [d.strftime('%a') for d in days],
                [inv[k] for k in keys], [res[k] for k in keys], [done[k] for k in keys])

    @app.route('/api/statistics/trends', methods=['GET'])
    def get_statistics_trends():
        """Get statistics trends (real per-day DB counts, last 7 days)."""
        labels, _names, inv, res, _done = _day_buckets()
        return jsonify({
            'investigations_trend': inv,
            'results_trend': res,
            'labels': labels
        })

    @app.route('/api/investigations/trends', methods=['GET'])
    def get_investigations_trends():
        """Get investigation trends (real per-day counts + completion rate)."""
        _labels, names, inv, _res, done = _day_buckets()
        return jsonify({
            'recent_activity': inv,
            'success_rate': [round(100 * d / i) if i else 0 for d, i in zip(done, inv)],
            'labels': names
        })

    @app.route('/api/alerts/recent', methods=['GET'])
    def get_recent_alerts():
        """Most recent monitor alerts from the DB (real rows only)."""
        import sqlite3 as _sq
        alerts = []
        try:
            with _sq.connect(Config.DATABASE_PATH) as conn:
                conn.row_factory = _sq.Row
                rows = conn.execute(
                    "SELECT id, severity, title, snippet, created_at FROM alerts"
                    " ORDER BY created_at DESC, id DESC LIMIT 10").fetchall()
            alerts = [{'id': r['id'], 'type': r['severity'] or 'info',
                       'message': r['snippet'] or r['title'] or '',
                       'timestamp': r['created_at']} for r in rows]
        except Exception:
            alerts = []
        return jsonify({'alerts': alerts})

    @app.route('/api/analytics/top-domains', methods=['GET'])
    def get_top_domains():
        """Top crawl-result hosts from the DB (real counts)."""
        import sqlite3 as _sq
        from collections import Counter as _Counter
        from urllib.parse import urlparse as _urlparse
        counts = _Counter()
        try:
            with _sq.connect(Config.DATABASE_PATH) as conn:
                for (u,) in conn.execute(
                        "SELECT url FROM crawl_results LIMIT 20000"):
                    host = _urlparse(u or '').hostname
                    if host:
                        counts[host] += 1
        except Exception:
            pass
        return jsonify({'domains': [
            {'domain': h, 'count': c} for h, c in counts.most_common(10)]})

    @app.route('/api/system/health', methods=['GET'])
    def get_system_health():
        """Get detailed health/readiness status across every subsystem."""
        import sqlite3
        try:
            import psutil
            _HAS_PSUTIL = True
        except Exception:
            _HAS_PSUTIL = False
        db_status = "offline"
        counts = {}
        try:
            with sqlite3.connect(Config.DATABASE_PATH) as _db:
                for t in ("investigations", "crawl_results", "onion_sites",
                          "documents", "monitor_keywords", "alerts",
                          "research_history"):
                    try:
                        counts[t] = _db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                    except Exception:
                        counts[t] = 0
                db_status = "online"
        except Exception:
            db_status = "error"

        # Browser / engine availability
        browsers = {}
        try:
            from core.crawlers.browser_use_agent import _try_playwright, _try_puppeteer, _try_selenium
            browsers = {"playwright": bool(_try_playwright()),
                        "puppeteer": bool(_try_puppeteer()),
                        "selenium": bool(_try_selenium())}
        except Exception:
            browsers = {"error": True}

        crawler_engines = list(crawlers.keys())
        ai_ready = False
        try:
            cfg = ai_client.get_active_config()
            ai_ready = bool(cfg.get("api_key"))
        except Exception:
            pass

        mem = 0
        cpu = 0
        if _HAS_PSUTIL:
            try:
                mem = psutil.virtual_memory().percent
                cpu = psutil.cpu_percent(interval=0.1)
            except Exception:
                pass

        return jsonify({
            'status': 'healthy' if db_status == "online" else 'degraded',
            'services': {
                'database': db_status,
                'tor': 'connected' if tor_manager.is_connected() else 'disconnected',
                'ai': 'configured' if ai_ready else 'no-key',
                'monitoring': 'running' if get_scheduler()._thread and get_scheduler()._thread.is_alive() else 'stopped',
            },
            'counts': counts,
            'crawler_engines': crawler_engines,
            'browsers': browsers,
            'uptime': f"{int(_time.time() - _PROCESS_STARTED_AT)//3600}h {(int(_time.time() - _PROCESS_STARTED_AT)%3600)//60}m",
            'memory_usage_pct': mem,
            'cpu_usage_pct': cpu,
        })

    # ------------------------------------------------------------------
    # Local full-text search index + seed directory + IOC + reporting +
    # monitoring + licensing + hidden-service telemetry + crawl4ai
    # ------------------------------------------------------------------
    from core.search.local_index import LocalIndex
    from core.data.seed_loader import SeedLoader
    local_index = LocalIndex()
    seed_loader = SeedLoader()

    @app.route('/api/local/search', methods=['GET'])
    def local_search():
        q = (request.args.get('q') or '').strip()
        limit = request.args.get('limit', 50, type=int)
        if not q:
            return jsonify({'query': '', 'results': [], 'count': 0})
        results = local_index.search(q, limit=min(limit, 200))
        return jsonify({'query': q, 'results': results, 'count': len(results)})

    @app.route('/api/local/stats', methods=['GET'])
    def local_stats():
        return jsonify(local_index.stats())

    @app.route('/api/local/ingest', methods=['POST'])
    def local_ingest():
        data = request.get_json(silent=True) or {}
        if data.get('directory'):
            return jsonify({'success': True, **local_index.import_directory(
                directory=data['directory'], category=data.get('category', 'imported'))})
        docs = data.get('documents', [])
        if not docs:
            return jsonify({'error': 'Provide documents[] or a directory path'}), 400
        return jsonify({'success': True, **local_index.index_many(docs)})

    @app.route('/api/local/remove', methods=['POST'])
    def local_remove():
        url = (request.get_json(silent=True) or {}).get('url', '')
        if not url:
            return jsonify({'error': 'url required'}), 400
        return jsonify({'success': local_index.remove_document(url)})

    @app.route('/api/seed/load', methods=['POST'])
    def seed_load():
        data = request.get_json(silent=True) or {}
        path = data.get('path')
        result = seed_loader.load_file(path, source='user-file') if path \
            else seed_loader.load_bundled_seedlist()
        return jsonify({'success': True, 'total_sites': seed_loader.count(), **result})

    @app.route('/api/directory', methods=['GET'])
    def directory():
        category = request.args.get('category')
        limit = request.args.get('limit', 1000, type=int)
        sites = seed_loader.list_sites(category=category, limit=min(limit, 5000))
        return jsonify({'total': len(sites), 'categories': seed_loader.categories(),
                        'sites': sites})

    @app.route('/api/analyze/iocs', methods=['POST'])
    def analyze_iocs():
        from core.analyzers.ioc_extractor import IOCExtractor
        data = request.get_json(silent=True) or {}
        text = data.get('text', '') or data.get('content', '')
        if not text:
            return jsonify({'error': 'text is required'}), 400
        ex = IOCExtractor()
        iocs = ex.extract(text)
        return jsonify({'success': True, 'iocs': iocs, 'counts': ex.counts(iocs)})

    @app.route('/api/investigations/<int:investigation_id>/report/pdf', methods=['GET'])
    def report_pdf(investigation_id):
        try:
            path = report_generator.generate_pdf_report(investigation_id)
            return send_from_directory(Config.REPORTS_DIR, os.path.basename(path),
                                       as_attachment=True)
        except ValueError as e:
            return jsonify({'error': str(e)}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/investigations/<int:investigation_id>/report/csv', methods=['GET'])
    def report_csv(investigation_id):
        try:
            path = report_generator.export_csv(investigation_id)
            if not path:
                return jsonify({'error': 'No results to export'}), 404
            return send_from_directory(Config.REPORTS_DIR, os.path.basename(path),
                                       as_attachment=True)
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    from core.monitor import get_monitor

    @app.route('/api/monitor/keywords', methods=['GET', 'POST'])
    def monitor_keywords():
        if request.method == 'GET':
            return jsonify({'keywords': get_monitor().list_keywords()})
        data = request.get_json(silent=True) or {}
        action = data.get('action', 'add')
        keyword = (data.get('keyword') or '').strip()
        if not keyword:
            return jsonify({'error': 'keyword is required'}), 400
        if action == 'remove':
            return jsonify({'success': get_monitor().remove_keyword(keyword), 'action': 'remove'})
        return jsonify({'success': get_monitor().add_keyword(keyword, data.get('category', 'general')),
                        'action': 'add'})

    @app.route('/api/monitor/scan', methods=['POST'])
    def monitor_scan():
        return jsonify({'success': True, **get_monitor().run_cycle()})

    @app.route('/api/monitor/alerts', methods=['GET'])
    def monitor_alerts():
        status = request.args.get('status')
        limit = request.args.get('limit', 100, type=int)
        return jsonify({'alerts': get_monitor().list_alerts(status=status, limit=min(limit, 500))})

    @app.route('/api/monitor/alerts/status', methods=['POST'])
    def monitor_alerts_status():
        data = request.get_json(silent=True) or {}
        return jsonify({'success': True,
                        'updated': get_monitor().mark_alerts(data.get('status', 'read'), data.get('ids'))})

    from core.licensing import get_license_manager

    @app.route('/api/license/status', methods=['GET'])
    def license_status():
        return jsonify(get_license_manager().status())

    @app.route('/api/license/activate', methods=['POST'])
    def license_activate():
        data = request.get_json(silent=True) or {}
        key = (data.get('key') or '').strip()
        if not key:
            return jsonify({'success': False, 'message': 'License key required'}), 400
        return jsonify(get_license_manager().activate(key))

    @app.route('/api/license/info', methods=['GET'])
    def license_info():
        from core.licensing import machine_fingerprint, EDITION_KEYS
        return jsonify({'product': 'Vireon-INTEL', 'version': '1.0.2',
                        'editions': EDITION_KEYS, 'machine_fingerprint': machine_fingerprint(),
                        'status': get_license_manager().status()})

    @app.route('/api/hs/probe', methods=['POST'])
    def hs_probe():
        data = request.get_json(silent=True) or {}
        address = (data.get('address') or data.get('url') or '').strip()
        if not address:
            return jsonify({'error': 'address is required'}), 400
        from core.tor.hs_probe import HiddenServiceProbe
        probe = HiddenServiceProbe()
        try:
            result = asyncio.run(probe.probe(address))
        finally:
            asyncio.run(probe.close())
        return jsonify({'success': True, **result})

    @app.route('/api/crawl/crawl4ai', methods=['POST'])
    def crawl_crawl4ai():
        data = request.get_json(silent=True) or {}
        urls = data.get('urls') or ([data.get('url')] if data.get('url') else [])
        if not urls:
            return jsonify({'error': 'Provide urls[] or a url'}), 400
        adapter = crawlers['crawl4ai']
        if not adapter.is_available():
            return jsonify({'success': False, 'available': False,
                            'message': 'crawl4ai not installed and CRAWL4AI_SERVER_URL not set'}), 200
        results = asyncio.run(adapter.batch_crawl(urls, concurrency=data.get('concurrency', 4)))
        return jsonify({'success': True, 'available': True, 'results': results})

    @app.route('/api/openapi.json', methods=['GET'])
    def api_spec():
        """Serve the OpenAPI 3.0 spec for the public API.

        Auto-generates from the app's url_map so it is always accurate and never
        missing (the static api/openapi.json, if present, is used as the base).
        """
        import json as _json
        spec = None
        spec_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 'api', 'openapi.json')
        if os.path.exists(spec_path):
            try:
                spec = _json.load(open(spec_path))
            except Exception:
                spec = None
        if spec is None:
            # Build a minimal-but-accurate spec from the live route map.
            paths = {}
            for r in app.url_map.iter_rules():
                if r.endpoint == 'static':
                    continue
                methods = sorted(m for m in r.methods
                                 if m in ('GET', 'POST', 'PUT', 'DELETE'))
                if not methods:
                    continue
                paths[r.rule] = {m.lower(): {
                    'operationId': f"{m.lower()}_{r.endpoint}",
                    'responses': {'200': {'description': 'OK'}},
                } for m in methods}
            spec = {
                'openapi': '3.0.3',
                'info': {'title': 'Vireon-INTEL API', 'version': '1.0.2'},
                'paths': paths,
            }
        return spec

    @app.route('/api/docs', methods=['GET'])
    def api_docs():
        """Human-readable API endpoint list."""
        rules = sorted([r for r in app.url_map.iter_rules()
                        if r.endpoint != 'static'],
                       key=lambda r: r.rule)
        endpoints = [{
            'method': ','.join(sorted(m for m in r.methods if m in
                                      ('GET', 'POST', 'PUT', 'DELETE'))),
            'path': r.rule,
            'endpoint': r.endpoint,
        } for r in rules]
        return jsonify({'api': 'Vireon-INTEL', 'endpoints': endpoints,
                        'count': len(endpoints)})

    # Start the continuous monitoring scheduler (daemon thread).
    from core.monitor import get_scheduler
    get_scheduler().interval_seconds = int(os.environ.get('MONITOR_INTERVAL_SECONDS', '300'))
    get_scheduler().start()

    # ------------------------------------------------------------------
    # Deep-research engine (Perplexity-for-the-onion-web)
    # ------------------------------------------------------------------
    from core.research.engine import DeepResearch

    @app.route('/api/research', methods=['POST'])
    def research():
        data = request.get_json(silent=True) or {}
        query = (data.get('query') or '').strip()
        if not query:
            return jsonify({'error': 'query is required'}), 400
        dr = DeepResearch(ai_client=ai_client,
                          db_path=Config.DATABASE_PATH,
                          include_live=bool(data.get('include_live', False)))
        mode = data.get('mode', 'balanced')
        top_sources = data.get('top_sources', 6)
        persist = bool(data.get('persist', True))
        max_ctx = data.get('max_context_tokens', 6000)
        result = dr.research(query, mode=mode, top_sources=top_sources,
                             stream=False, persist=persist,
                             max_context_tokens=int(max_ctx))
        # materialize answer (it's a string here since stream=False)
        return jsonify(result)

    @app.route('/api/research/history', methods=['GET'])
    def research_history():
        import sqlite3
        limit = request.args.get('limit', 50, type=int)
        rows = []
        try:
            with sqlite3.connect(Config.DATABASE_PATH) as db:
                db.row_factory = sqlite3.Row
                rows = [dict(r) for r in db.execute(
                    "SELECT id, query, standalone, candidate_count, elapsed_ms, created_at "
                    "FROM research_history ORDER BY created_at DESC LIMIT ?",
                    (min(limit, 200),))]
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        return jsonify({'history': rows})

    @app.route('/api/research/history/<int:history_id>', methods=['GET'])
    def research_history_detail(history_id):
        import sqlite3, json
        try:
            with sqlite3.connect(Config.DATABASE_PATH) as db:
                db.row_factory = sqlite3.Row
                row = db.execute(
                    "SELECT * FROM research_history WHERE id=?", (history_id,)).fetchone()
                if not row:
                    return jsonify({'error': 'not found'}), 404
                d = dict(row)
                d['sources'] = json.loads(d.get('sources') or '[]')
                d['classification'] = json.loads(d.get('classification') or '{}')
                return jsonify(d)
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/research/history/<int:history_id>', methods=['DELETE'])
    def research_history_delete(history_id):
        import sqlite3
        try:
            with sqlite3.connect(Config.DATABASE_PATH) as db:
                cur = db.execute("DELETE FROM research_history WHERE id=?", (history_id,))
                db.commit()
            # also remove from search index if present
            try:
                from core.search.local_index import LocalIndex
                LocalIndex().remove_document(f"research://{history_id}")
            except Exception:
                pass
            return jsonify({'success': cur.rowcount > 0})
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/research/stream', methods=['POST'])
    def research_stream():
        """Stream the synthesized answer as Server-Sent Events (text chunks)."""
        data = request.get_json(silent=True) or {}
        query = (data.get('query') or '').strip()
        if not query:
            return jsonify({'error': 'query is required'}), 400
        dr = DeepResearch(ai_client=ai_client, db_path=Config.DATABASE_PATH,
                          include_live=bool(data.get('include_live', False)))
        mode = data.get('mode', 'balanced')

        from flask import Response, stream_with_context

        def generate():
            # TRUE streaming: ResearchEvents' emitter callback fires
            # synchronously on every lifecycle event; route each one into a
            # queue from a worker thread so the client sees genuine progress
            # as work happens (Blueprint §90-92, zero fake counters) instead
            # of waiting for the whole research run to finish.
            import queue as _queue
            from core.research.events import ResearchEvents
            q = _queue.Queue()
            events = ResearchEvents(
                emitter=lambda ev: q.put("data: " + json.dumps(ev) + "\n\n"))

            def _worker():
                try:
                    result = dr.research(query, mode=mode, stream=True,
                                         events=events)
                    _emit_result(result)
                except Exception as exc:  # surface, never swallow silently
                    q.put("data: " + json.dumps(
                        {"type": "error", "data": {"message": str(exc)}}) + "\n\n")
                finally:
                    q.put(None)

            def _emit_result(result):
                sources = result.get("sources", [])
                src_payload = [{"url": s.get("url"), "title": s.get("title"),
                                "score": s.get("score", 0)} for s in sources]
                q.put("data: " + json.dumps({"type": "sources", "data": src_payload}) + "\n\n")
                ans = result.get("answer", "")
                if isinstance(ans, (list, tuple)):
                    for c in ans:
                        q.put("data: " + json.dumps({"type": "chunk", "data": c}) + "\n\n")
                elif isinstance(ans, str):
                    for c in ans.split(" "):
                        if c:
                            q.put("data: " + json.dumps({"type": "chunk", "data": c + " "}) + "\n\n")
                done_payload = {"sources": [{"url": s.get("url"),
                                             "title": s.get("title")} for s in sources]}
                q.put("data: " + json.dumps({"type": "done", "data": done_payload}) + "\n\n")

            threading.Thread(target=_worker, daemon=True).start()
            while True:
                item = q.get()
                if item is None:
                    break
                yield item
            return

        return Response(stream_with_context(generate()),
                        mimetype='text/event-stream',
                        headers={'Cache-Control': 'no-cache',
                                 'X-Accel-Buffering': 'no'})

    @app.route('/api/research/engines', methods=['GET'])
    def research_engines():
        engines = []
        for name, crawler in crawlers.items():
            try:
                if hasattr(crawler, 'get_available_engines'):
                    engines.extend(crawler.get_available_engines())
                else:
                    engines.append({"id": name, "name": name, "available": True})
            except Exception:
                engines.append({"id": name, "name": name, "available": False})
        from core.research.search_sources import SearchSources
        src = SearchSources()
        return jsonify({'engines': engines,
                        'local_index_available': src.local is not None,
                        'seed_directory_available': src.seed is not None,
                        'worker_pool': get_pool().max_workers})

    @app.route('/api/graph', methods=['GET'])
    def knowledge_graph():
        """Knowledge-graph surfacing (Blueprint §39/40/93).

        Returns the persistent entity/relationship graph accumulated from
        research runs: entity nodes (Person/Organization/Alias/Site/URL/...)
        and evidence-backed edges (hosted_on, appears_in, ...). Supports
        ?entity_id= to fetch a single node's neighborhood, ?type= to filter
        node types, and ?limit= for pagination of the full export.
        """
        try:
            from core.research.entities import KnowledgeGraph
            kg = KnowledgeGraph(Config.DATABASE_PATH)
        except Exception as e:
            return jsonify({'error': str(e)}), 500

        entity_id = request.args.get('entity_id')
        etype = request.args.get('type')
        limit = request.args.get('limit', 500, type=int)

        try:
            if entity_id:
                node = kg.get_entity(entity_id)
                if node is None:
                    return jsonify({'error': 'entity not found'}), 404
                return jsonify({'entity': node,
                                'neighbors': kg.neighbors(entity_id)})
            if etype:
                return jsonify({'type': etype,
                                'nodes': kg.by_type(etype, limit),
                                'summary': kg.graph_summary()})
            return jsonify(kg.export(limit_nodes=limit,
                                     limit_edges=request.args.get('edges', 1000, type=int)))
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    return app
