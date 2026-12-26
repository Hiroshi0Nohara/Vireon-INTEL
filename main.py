#!/usr/bin/env python3
"""
Vireon-INTEL: AI-Powered Dark Web OSINT Tool Suite
Main entry point for the application

Based on Robin by Apurv Singh Gautam with 30+ tool integrations
Educational and lawful investigative purposes only
"""

import os
import sys
import asyncio
import argparse
import logging
from pathlib import Path

# Add current directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

try:
    from app import create_app
    from config import Config
    from utils.database import init_database
except ImportError as e:
    print(f"Import error: {e}")
    print("Some modules may not be available. Creating minimal structure...")
    
    def create_app():
        from flask import Flask
        app = Flask(__name__)
        
        @app.route('/')
        def home():
            return "Vireon-INTEL: AI-Powered Dark Web OSINT Tool Suite"
        
        return app
    
    class Config:
        pass
    
    async def init_database():
        pass

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('vireon_intel.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

def print_banner():
    """Print application banner"""
    banner = """
╦  ╦╦╦═╗╔═╗╔═╗╔╗╔   ╦╔╗╔╔╦╗╔═╗╦  
╚╗╔╝║╠╦╝║╣ ║ ║║║║───║║║║ ║ ║╣ ║  
 ╚╝ ╩╩╚═╚═╝╚═╝╝╚╝   ╩╝╚╝ ╩ ╚═╝╩═╝

AI-Powered Dark Web OSINT Tool Suite
Based on Robin + 30+ Integrated Tools
Version 1.0.0

⚠️  EDUCATIONAL USE ONLY ⚠️
This tool is for lawful investigative purposes only.
Users must comply with all relevant laws and policies.
    """
    print(banner)

def check_tor_installation():
    """Check if Tor is installed and accessible"""
    import subprocess
    try:
        result = subprocess.run(['tor', '--version'], 
                              capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            logger.info("✓ Tor installation verified")
            return True
        else:
            logger.warning("⚠ Tor not found in PATH")
            return False
    except (subprocess.TimeoutExpired, FileNotFoundError):
        logger.warning("⚠ Tor not found. Please install Tor for full functionality")
        return False

def setup_directories():
    """Create necessary directories"""
    directories = [
        'data',
        'reports',
        'screenshots',
        'logs',
        'temp'
    ]

    for directory in directories:
        Path(directory).mkdir(exist_ok=True)
        logger.info(f"✓ Directory created: {directory}")

async def main():
    """Main application entry point"""
    parser = argparse.ArgumentParser(
        description='Vireon-INTEL: AI-Powered Dark Web OSINT Tool Suite'
    )
    parser.add_argument(
        '--port', '-p', 
        type=int, 
        default=5000,
        help='Port to run the web interface (default: 5000)'
    )
    parser.add_argument(
        '--host', 
        default='0.0.0.0',
        help='Host to bind to (default: 0.0.0.0)'
    )
    parser.add_argument(
        '--debug', 
        action='store_true',
        help='Enable debug mode'
    )
    parser.add_argument(
        '--cli', 
        action='store_true',
        help='Run in CLI mode (Robin-style)'
    )
    parser.add_argument(
        '--query', '-q',
        type=str,
        help='Search query for CLI mode'
    )
    parser.add_argument(
        '--model', '-m',
        type=str,
        default='deepseek/deepseek-r1-0528:free',
        help='AI model to use (default: deepseek/deepseek-r1-0528:free)'
    )
    parser.add_argument(
        '--threads', '-t',
        type=int,
        default=5,
        help='Number of concurrent threads (default: 5)'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        help='Output filename for reports'
    )
    parser.add_argument(
        '--research',
        action='store_true',
        help='Run the deep-research engine (Perplexity-style cited answer) instead of a basic investigation'
    )
    parser.add_argument(
        '--max-context',
        type=int,
        default=6000,
        help='Max context tokens for the research engine (default: 6000)'
    )

    args = parser.parse_args()

    # Print banner
    print_banner()

    # Setup
    setup_directories()
    check_tor_installation()

    # Initialize database
    await init_database()

    if args.cli:
        # CLI Mode (Robin-style)
        if not args.query:
            print("Error: --query is required in CLI mode")
            sys.exit(1)

        logger.info(f"🔍 Starting CLI investigation: {args.query}")
        logger.info(f"🤖 Using AI model: {args.model}")
        logger.info(f"🧵 Using {args.threads} threads")

        # Deep-research mode: run the full Perplexity-style pipeline.
        if args.research:
            try:
                from core.ai_client import AIClient
                from core.research.engine import DeepResearch
                ai_client = AIClient()
                dr = DeepResearch(ai_client=ai_client, include_live=False)
                logger.info("🧠 Running deep-research engine (classify -> gather -> budget -> cite)...")
                result = dr.research(args.query, mode="balanced",
                                     max_context_tokens=args.max_context)
                print("\n" + "=" * 60)
                print("ANSWER")
                print("=" * 60)
                ans = result["answer"]
                print(ans if isinstance(ans, str) else "".join(ans))
                print("\n" + "=" * 60)
                print(f"SOURCES ({len(result.get('sources', []))})")
                print("=" * 60)
                for i, s in enumerate(result.get("sources", []), start=1):
                    print(f"{i}. {s.get('title')} — {s.get('url')}")
                logger.info(f"✅ Deep research complete ({result.get('candidate_count', 0)} candidates, "
                            f"{len(result.get('sources', []))} cited sources)")
                return
            except Exception as e:
                logger.error(f"Deep research failed: {e}")
                sys.exit(1)

        # Perform search and analysis
        try:
            # Try to import required modules
            try:
                from core.ai_client import AIClient
                from core.search.ahmia_search import AhmiaSearch
                from core.analyzers.metadata_extractor import MetadataExtractor
                from utils.report_generator import ReportGenerator
                
                # Initialize components
                ai_client = AIClient()
                search_engine = AhmiaSearch()
                metadata_extractor = MetadataExtractor()
                report_generator = ReportGenerator()
                
                # AI-powered query refinement
                refined_query = await ai_client.refine_query(args.query, args.model)
                logger.info(f"🧠 Refined query: {refined_query}")

                # Search dark web
                search_results = await search_engine.search(refined_query, max_results=50)
                logger.info(f"🔎 Found {len(search_results)} initial results")

                # Extract metadata and analyze
                analyzed_results = []
                for result in search_results:
                    metadata = await metadata_extractor.extract(result['url'])
                    analyzed_results.append({
                        'url': result['url'],
                        'title': result.get('title', ''),
                        'description': result.get('description', ''),
                        'metadata': metadata
                    })

                # Generate AI-powered summary
                summary = await ai_client.generate_summary(args.query, analyzed_results, args.model)

                # Persist, then render through the real sync ReportGenerator API
                # (the old code awaited a non-existent generate_report()).
                import json as _json
                import shutil
                from utils.database import get_db
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO investigations (query, refined_query, status,"
                    " results_count, summary, created_at)"
                    " VALUES (?, ?, 'completed', ?, ?, CURRENT_TIMESTAMP)",
                    (args.query, refined_query, len(analyzed_results), summary))
                investigation_id = cursor.lastrowid
                for r in analyzed_results:
                    db.execute(
                        "INSERT INTO crawl_results (investigation_id, url, title,"
                        " description, metadata, created_at)"
                        " VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                        (investigation_id, r['url'], r.get('title', ''),
                         r.get('description', ''), _json.dumps(r.get('metadata', {}))))
                db.commit()
                db.close()
                report_path = report_generator.generate_investigation_report(investigation_id)
                if args.output:
                    out_name = args.output if args.output.endswith('.html') else args.output + '.html'
                    Path('reports').mkdir(exist_ok=True)
                    shutil.copy(report_path, Path('reports') / out_name)
                    report_path = str(Path('reports') / out_name)

                logger.info(f"📊 Investigation complete! Report saved to: {report_path}")
                
            except ImportError as e:
                logger.warning(f"⚠ Some modules not available: {e}")
                logger.info("🔍 Running basic search mode...")
                
                # Basic search without advanced features
                logger.info(f"🔎 Searching for: {args.query}")
                
                # Create basic report
                output_file = args.output or f"basic_search_{args.query.replace(' ', '_')}"
                with open(f"reports/{output_file}.txt", "w") as f:
                    f.write(f"Basic Search Report\n")
                    f.write(f"Query: {args.query}\n")
                    f.write(f"Model: {args.model}\n")
                    f.write(f"Threads: {args.threads}\n")
                    f.write(f"Note: Advanced features require additional modules to be installed.\n")
                
                logger.info(f"📊 Basic report saved to: reports/{output_file}.txt")

        except Exception as e:
            logger.error(f"❌ Investigation failed: {str(e)}")
            sys.exit(1)

    else:
        # Web Interface Mode
        logger.info(f"🌐 Starting Vireon-INTEL web interface...")
        logger.info(f"🔗 Access at: http://{args.host}:{args.port}")

        # Create and run Flask app
        app = create_app()
        
        # Ensure host is properly set for Replit
        host = args.host if args.host != '0.0.0.0' else '0.0.0.0'
        port = args.port
        
        logger.info(f"🚀 Starting Flask app on {host}:{port}")
        
        try:
            app.run(
                host=host,
                port=port,
                debug=args.debug,
                threaded=True,
                use_reloader=False  # Disable reloader for production
            )
        except Exception as e:
            logger.error(f"Failed to start Flask app: {e}")
            sys.exit(1)

def cli():
        """Synchronous console-script entry point (pyproject/setup.py).

        `main()` is async, so registering it directly as a console script
        returned a coroutine that was never awaited. This wrapper is what
        `vireon-intel` / `vireon` commands actually call."""
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            sys.exit(0)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("👋 Vireon-INTEL shutdown requested by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"💥 Fatal error: {str(e)}")
        sys.exit(1)