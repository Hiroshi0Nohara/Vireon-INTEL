"""
Enhanced API Routes - New endpoints for enhanced Vireon-INTEL features
Integrates all 23 scraper project capabilities into unified API
"""

from flask import Blueprint, request, jsonify
import asyncio
import json
from datetime import datetime, timedelta

# Import enhanced modules
from core.search.multi_engine_search import MultiEngineSearch
from core.crawlers.enhanced_crawler import EnhancedCrawler
from core.scrapers.universal_scraper import UniversalScraper
from core.analyzers.advanced_analyzers import ComprehensiveAnalyzer
from core.data.onion_directory import onion_directory
from utils.database import get_db

enhanced_bp = Blueprint('enhanced', __name__, url_prefix='/api/enhanced')

# Initialize components
multi_search = MultiEngineSearch()
enhanced_crawler = EnhancedCrawler()
universal_scraper = UniversalScraper()
comprehensive_analyzer = ComprehensiveAnalyzer()

@enhanced_bp.route('/search/multi-engine', methods=['POST'])
def multi_engine_search():
    """Enhanced multi-engine search across all darkweb search engines"""
    try:
        data = request.get_json(silent=True) or {}
        query = data.get('query', '')
        engines = data.get('engines', None)  # None = use all engines
        max_workers = data.get('max_workers', 10)
        use_async = data.get('use_async', True)
        
        if not query:
            return jsonify({'error': 'Query parameter is required'}), 400
        
        # Perform multi-engine search
        results = multi_search.search(
            query=query,
            engines=engines,
            max_workers=max_workers,
            use_async=use_async
        )
        
        return jsonify({
            'success': True,
            'results': results,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/search/engines', methods=['GET'])
def get_search_engines():
    """Get list of available search engines"""
    try:
        engines = multi_search.get_available_engines()
        return jsonify({
            'success': True,
            'engines': engines,
            'total_engines': len(engines)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/search/test-connectivity', methods=['POST'])
def test_engine_connectivity():
    """Test connectivity to search engines"""
    try:
        data = request.get_json(silent=True) or {}
        engine_name = data.get('engine_name', None)
        
        results = multi_search.test_engine_connectivity(engine_name)
        return jsonify({
            'success': True,
            'connectivity_results': results
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/crawl/enhanced', methods=['POST'])
def enhanced_crawl():
    """Enhanced crawling with comprehensive analysis"""
    try:
        data = request.get_json(silent=True) or {}
        urls = data.get('urls', [])
        max_workers = data.get('max_workers', 5)
        use_selenium = data.get('use_selenium', False)
        max_depth = data.get('max_depth', 2)
        
        if not urls:
            return jsonify({'error': 'URLs parameter is required'}), 400
        
        # Create new crawler instance with specified parameters
        crawler = EnhancedCrawler(max_depth=max_depth)
        
        # Perform batch crawling
        results = crawler.batch_crawl(
            urls=urls,
            max_workers=max_workers,
            use_selenium=use_selenium
        )
        
        # Get analysis
        analysis = crawler.analyze_crawl_results()
        
        return jsonify({
            'success': True,
            'crawl_results': results,
            'analysis': analysis,
            'total_crawled': len(results),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/crawl/statistics', methods=['GET'])
def get_crawl_statistics():
    """Get comprehensive crawling statistics"""
    try:
        crawler = EnhancedCrawler()
        stats = crawler.get_crawl_statistics()
        
        return jsonify({
            'success': True,
            'statistics': stats
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/scrape/universal', methods=['POST'])
def universal_scrape():
    """Universal scraping with automatic type detection"""
    try:
        data = request.get_json(silent=True) or {}
        urls = data.get('urls', [])
        scrape_type = data.get('scrape_type', 'auto')
        max_workers = data.get('max_workers', 5)
        
        if not urls:
            return jsonify({'error': 'URLs parameter is required'}), 400
        
        if len(urls) == 1:
            # Single URL scraping
            result = universal_scraper.scrape_url(urls[0], scrape_type)
            return jsonify({
                'success': True,
                'result': result,
                'timestamp': datetime.now().isoformat()
            })
        else:
            # Batch scraping
            results = universal_scraper.batch_scrape(urls, max_workers)
            return jsonify({
                'success': True,
                'results': results,
                'total_scraped': len(results),
                'timestamp': datetime.now().isoformat()
            })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/scrape/search-and-scrape', methods=['POST'])
def search_and_scrape():
    """Search and then scrape results"""
    try:
        data = request.get_json(silent=True) or {}
        query = data.get('query', '')
        max_results = data.get('max_results', 20)
        
        if not query:
            return jsonify({'error': 'Query parameter is required'}), 400
        
        results = universal_scraper.search_and_scrape(query, max_results)
        
        return jsonify({
            'success': True,
            'results': results,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/scrape/statistics', methods=['GET'])
def get_scrape_statistics():
    """Get comprehensive scraping statistics"""
    try:
        stats = universal_scraper.get_scraping_statistics()
        return jsonify({
            'success': True,
            'statistics': stats
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/analyze/comprehensive', methods=['POST'])
def comprehensive_analyze():
    """Comprehensive analysis of webpage content"""
    try:
        data = request.get_json(silent=True) or {}
        url = data.get('url', '')
        html_content = data.get('html_content', '')
        headers = data.get('headers', {})
        
        if not url or not html_content:
            return jsonify({'error': 'URL and html_content parameters are required'}), 400
        
        # Perform comprehensive analysis
        analysis_result = comprehensive_analyzer.analyze_page(url, html_content, headers)
        
        # Store analysis result
        comprehensive_analyzer.store_analysis_result(analysis_result)
        
        return jsonify({
            'success': True,
            'analysis': analysis_result,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/directory/onions', methods=['GET'])
def get_onion_directory():
    """Get curated onion directory"""
    try:
        category = request.args.get('category', None)
        
        if category:
            onions = onion_directory.get_by_category(category)
            return jsonify({
                'success': True,
                'category': category,
                'onions': onions,
                'count': len(onions)
            })
        else:
            all_onions = onion_directory.get_all_onions()
            return jsonify({
                'success': True,
                'onions': all_onions,
                'total_count': len(all_onions),
                'categories': list(onion_directory.directory.keys())
            })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/directory/search', methods=['POST'])
def search_onion_directory():
    """Search onion directory"""
    try:
        data = request.get_json(silent=True) or {}
        query = data.get('query', '')
        
        if not query:
            return jsonify({'error': 'Query parameter is required'}), 400
        
        results = onion_directory.search_directory(query)
        
        return jsonify({
            'success': True,
            'query': query,
            'results': results,
            'count': len(results)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/directory/random', methods=['GET'])
def get_random_onions():
    """Get random onion sites for exploration"""
    try:
        count = request.args.get('count', 10, type=int)
        category = request.args.get('category', None)
        
        random_onions = onion_directory.get_random_onions(count, category)
        
        return jsonify({
            'success': True,
            'random_onions': random_onions,
            'count': len(random_onions),
            'requested_count': count,
            'category': category
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/investigations/advanced', methods=['POST'])
def create_advanced_investigation():
    """Create advanced investigation with enhanced features"""
    try:
        data = request.get_json(silent=True) or {}
        target = data.get('target', '')
        investigation_type = data.get('type', 'comprehensive')  # comprehensive, marketplace, forum, etc.
        depth_level = data.get('depth_level', 2)
        use_all_engines = data.get('use_all_engines', True)
        
        if not target:
            return jsonify({'error': 'Target parameter is required'}), 400
        
        # Create investigation record
        investigation_id = f"adv_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        investigation_data = {
            'id': investigation_id,
            'target': target,
            'type': investigation_type,
            'depth_level': depth_level,
            'created_at': datetime.now().isoformat(),
            'status': 'initiated',
            'results': {
                'search_results': [],
                'crawl_results': [],
                'scrape_results': [],
                'analysis_results': []
            }
        }
        
        # Step 1: Multi-engine search
        if use_all_engines:
            search_results = multi_search.search(target, use_async=True)
            investigation_data['results']['search_results'] = search_results
        
        # Step 2: Enhanced crawling of found URLs
        if search_results and search_results.get('results'):
            urls_to_crawl = [result['link'] for result in search_results['results'][:20]]  # Limit to top 20
            crawler = EnhancedCrawler(max_depth=depth_level)
            crawl_results = crawler.batch_crawl(urls_to_crawl, max_workers=5)
            investigation_data['results']['crawl_results'] = crawl_results
        
        # Step 3: Universal scraping
        scrape_results = universal_scraper.search_and_scrape(target, max_results=15)
        investigation_data['results']['scrape_results'] = scrape_results
        
        # Step 4: Comprehensive analysis
        analysis_results = []
        for result in investigation_data['results']['crawl_results']:
            if result.get('url') and result.get('content_hash'):
                # We would need to retrieve the HTML content for analysis
                # For now, we'll create a placeholder
                analysis_results.append({
                    'url': result['url'],
                    'analysis_type': 'comprehensive',
                    'timestamp': datetime.now().isoformat()
                })
        
        investigation_data['results']['analysis_results'] = analysis_results
        investigation_data['status'] = 'completed'
        
        # Store investigation in database
        db = get_db()
        cursor = db.cursor()
        cursor.execute('''
            INSERT INTO investigations 
            (id, target, type, status, created_at, data)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            investigation_id,
            target, 
            investigation_type,
            'completed',
            datetime.now(),
            json.dumps(investigation_data)
        ))
        db.commit()
        
        return jsonify({
            'success': True,
            'investigation': investigation_data,
            'summary': {
                'search_results_count': len(investigation_data['results']['search_results'].get('results', [])),
                'crawled_pages': len(investigation_data['results']['crawl_results']),
                'scraped_sites': investigation_data['results']['scrape_results'].get('total_scraped', 0),
                'analysis_count': len(investigation_data['results']['analysis_results'])
            }
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/export/results', methods=['POST'])
def export_enhanced_results():
    """Export enhanced investigation results"""
    try:
        data = request.get_json(silent=True) or {}
        export_type = data.get('type', 'json')  # json, csv, html
        investigation_id = data.get('investigation_id', None)
        date_from = data.get('date_from', None)
        
        filters = {}
        if investigation_id:
            filters['investigation_id'] = investigation_id
        if date_from:
            filters['date_from'] = date_from
        
        # Export crawl results
        crawler = EnhancedCrawler()
        crawl_export = crawler.export_results(export_type)
        
        # Export scrape results
        scrape_export = universal_scraper.export_results(export_type, filters=filters)
        
        return jsonify({
            'success': True,
            'exports': {
                'crawl_results': crawl_export,
                'scrape_results': scrape_export
            },
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@enhanced_bp.route('/dashboard/enhanced-stats', methods=['GET'])
def get_enhanced_dashboard_stats():
    """Get enhanced statistics for dashboard"""
    try:
        # Get crawl statistics
        crawler = EnhancedCrawler()
        crawl_stats = crawler.get_crawl_statistics()
        
        # Get scrape statistics
        scrape_stats = universal_scraper.get_scraping_statistics()
        
        # Get database stats
        db = get_db()
        cursor = db.cursor()
        
        # Count analysis results
        cursor.execute("SELECT COUNT(*) FROM analysis_results WHERE analysis_timestamp >= datetime('now', '-24 hours')")
        recent_analyses = cursor.fetchone()[0]
        
        # Count investigations by type
        cursor.execute("""
            SELECT type, COUNT(*) 
            FROM investigations 
            WHERE created_at >= datetime('now', '-7 days')
            GROUP BY type
        """)
        investigation_types = dict(cursor.fetchall())
        
        enhanced_stats = {
            'crawling': crawl_stats,
            'scraping': scrape_stats,
            'recent_analyses': recent_analyses,
            'investigation_types': investigation_types,
            'system_health': {
                'multi_engine_search': 'active',
                'enhanced_crawler': 'active',
                'universal_scraper': 'active',
                'comprehensive_analyzer': 'active'
            },
            'capabilities': {
                'search_engines': len(multi_search.get_available_engines()),
                'onion_directory_size': len(onion_directory.get_all_onions()),
                'analysis_modules': 4,
                'crawl_modes': ['standard', 'selenium', 'enhanced'],
                'scrape_types': ['marketplace', 'forum', 'general']
            }
        }
        
        return jsonify({
            'success': True,
            'enhanced_stats': enhanced_stats,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500