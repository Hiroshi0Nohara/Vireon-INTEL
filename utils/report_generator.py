"""
Investigation report generation for Vireon-INTEL
Generates comprehensive reports in multiple formats
"""

import json
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path
import hashlib
import csv
import io

from config import Config
from utils.database import DatabaseQueries

class ReportGenerator:
    """
    Comprehensive report generation for OSINT investigations
    Features:
    - Multiple output formats (JSON, HTML, CSV, TXT)
    - Structured data organization
    - Investigation summaries
    - Statistical analysis
    - Export functionality
    """
    
    def __init__(self):
        self.config = Config()
        self.reports_folder = Path(self.config.REPORTS_FOLDER)
        self.reports_folder.mkdir(exist_ok=True)
    
    async def generate_report(self, query: str, results: List[Dict[str, Any]], 
                            summary: str, filename: Optional[str] = None,
                            format_type: str = 'json') -> str:
        """
        Generate comprehensive investigation report
        """
        print(f"📊 Generating {format_type.upper()} report for query: {query}")
        
        # Generate filename if not provided
        if not filename:
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            safe_query = self.sanitize_filename(query)
            filename = f"investigation_{safe_query}_{timestamp}"
        
        # Prepare report data
        report_data = {
            'investigation': {
                'query': query,
                'generated_at': datetime.utcnow().isoformat(),
                'total_results': len(results),
                'summary': summary,
                'report_id': self.generate_report_id(query, results)
            },
            'results': results,
            'statistics': self.generate_statistics(results),
            'analysis': self.generate_analysis(results),
            'metadata': {
                'vireon_intel_version': '1.0.0',
                'report_format': format_type,
                'generated_by': 'Vireon-INTEL OSINT Tool'
            }
        }
        
        # Generate report based on format
        if format_type == 'json':
            report_path = await self.generate_json_report(report_data, filename)
        elif format_type == 'html':
            report_path = await self.generate_html_report(report_data, filename)
        elif format_type == 'csv':
            report_path = await self.generate_csv_report(report_data, filename)
        elif format_type == 'txt':
            report_path = await self.generate_text_report(report_data, filename)
        else:
            raise ValueError(f"Unsupported report format: {format_type}")
        
        print(f"✅ Report generated: {report_path}")
        return report_path
    
    async def generate_json_report(self, report_data: Dict[str, Any], filename: str) -> str:
        """Generate JSON format report"""
        report_path = self.reports_folder / f"{filename}.json"
        
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2, ensure_ascii=False, default=str)
        
        return str(report_path)
    
    async def generate_html_report(self, report_data: Dict[str, Any], filename: str) -> str:
        """Generate HTML format report"""
        report_path = self.reports_folder / f"{filename}.html"
        
        html_content = self.build_html_report(report_data)
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        return str(report_path)
    
    async def generate_csv_report(self, report_data: Dict[str, Any], filename: str) -> str:
        """Generate CSV format report"""
        report_path = self.reports_folder / f"{filename}.csv"
        
        with open(report_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header
            writer.writerow([
                'URL', 'Title', 'Description', 'Status', 'Content_Length',
                'Emails_Count', 'Links_Count', 'Service_Type', 'Crawled_At'
            ])
            
            # Write results
            for result in report_data['results']:
                writer.writerow([
                    result.get('url', ''),
                    result.get('title', ''),
                    result.get('description', ''),
                    result.get('link_status', ''),
                    result.get('content_length', 0),
                    len(result.get('emails', [])),
                    len(result.get('links', [])),
                    result.get('service_type', ''),
                    result.get('crawled_at', '')
                ])
        
        return str(report_path)
    
    async def generate_text_report(self, report_data: Dict[str, Any], filename: str) -> str:
        """Generate plain text report"""
        report_path = self.reports_folder / f"{filename}.txt"
        
        text_content = self.build_text_report(report_data)
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(text_content)
        
        return str(report_path)
    
    def build_html_report(self, report_data: Dict[str, Any]) -> str:
        """Build HTML report content"""
        investigation = report_data['investigation']
        results = report_data['results']
        statistics = report_data['statistics']
        analysis = report_data['analysis']
        
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Vireon-INTEL Investigation Report</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .header {{
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 30px;
            text-align: center;
        }}
        .header h1 {{
            margin: 0;
            font-size: 2.5em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }}
        .header .subtitle {{
            font-size: 1.2em;
            opacity: 0.9;
            margin-top: 10px;
        }}
        .section {{
            background: white;
            margin: 20px 0;
            padding: 25px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .section h2 {{
            color: #1e3c72;
            border-bottom: 3px solid #1e3c72;
            padding-bottom: 10px;
            margin-top: 0;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}
        .stat-box {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
            border-left: 4px solid #1e3c72;
        }}
        .stat-number {{
            font-size: 2em;
            font-weight: bold;
            color: #1e3c72;
        }}
        .stat-label {{
            color: #666;
            font-size: 0.9em;
        }}
        .result-item {{
            border: 1px solid #ddd;
            border-radius: 8px;
            margin: 15px 0;
            padding: 20px;
            background: #fafafa;
        }}
        .result-header {{
            display: flex;
            justify-content: between;
            align-items: center;
            margin-bottom: 15px;
        }}
        .result-title {{
            font-weight: bold;
            font-size: 1.1em;
            color: #1e3c72;
            flex-grow: 1;
        }}
        .result-status {{
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.8em;
            font-weight: bold;
        }}
        .status-active {{
            background: #d4edda;
            color: #155724;
        }}
        .status-inactive {{
            background: #f8d7da;
            color: #721c24;
        }}
        .status-unknown {{
            background: #e2e3e5;
            color: #383d41;
        }}
        .result-url {{
            font-family: monospace;
            background: #e9ecef;
            padding: 8px;
            border-radius: 4px;
            font-size: 0.9em;
            word-break: break-all;
            margin: 10px 0;
        }}
        .result-description {{
            color: #666;
            margin: 10px 0;
        }}
        .metadata {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 10px;
            margin-top: 15px;
            font-size: 0.9em;
        }}
        .metadata-item {{
            background: white;
            padding: 10px;
            border-radius: 4px;
            border: 1px solid #dee2e6;
        }}
        .metadata-label {{
            font-weight: bold;
            color: #495057;
        }}
        .warning {{
            background: #fff3cd;
            border: 1px solid #ffeaa7;
            border-radius: 8px;
            padding: 15px;
            margin: 20px 0;
        }}
        .footer {{
            text-align: center;
            margin-top: 40px;
            padding: 20px;
            color: #666;
            font-size: 0.9em;
        }}
        .email-list {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin: 10px 0;
        }}
        .email-tag {{
            background: #007bff;
            color: white;
            padding: 4px 8px;
            border-radius: 12px;
            font-size: 0.8em;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>🕵️ Vireon-INTEL Investigation Report</h1>
        <div class="subtitle">AI-Powered Dark Web OSINT Analysis</div>
    </div>

    <div class="warning">
        <strong>⚠️ CONFIDENTIAL INVESTIGATION REPORT</strong><br>
        This report contains sensitive information from dark web investigations. 
        Handle with appropriate security measures and legal compliance.
    </div>

    <div class="section">
        <h2>📋 Investigation Overview</h2>
        <p><strong>Query:</strong> {investigation['query']}</p>
        <p><strong>Generated:</strong> {investigation['generated_at']}</p>
        <p><strong>Report ID:</strong> {investigation['report_id']}</p>
        
        <div class="stats-grid">
            <div class="stat-box">
                <div class="stat-number">{statistics['total_results']}</div>
                <div class="stat-label">Total Results</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{statistics['active_sites']}</div>
                <div class="stat-label">Active Sites</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{statistics['total_emails']}</div>
                <div class="stat-label">Emails Found</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{statistics['unique_domains']}</div>
                <div class="stat-label">Unique Domains</div>
            </div>
        </div>
    </div>

    <div class="section">
        <h2>🤖 AI Analysis Summary</h2>
        <div style="background: #f8f9fa; padding: 20px; border-radius: 8px; border-left: 4px solid #17a2b8;">
            {investigation['summary'].replace(chr(10), '<br>')}
        </div>
    </div>

    <div class="section">
        <h2>📊 Statistical Analysis</h2>
        <div class="stats-grid">
"""
        
        # Add service type distribution
        if 'service_types' in statistics:
            for service_type, count in statistics['service_types'].items():
                html += f"""
            <div class="stat-box">
                <div class="stat-number">{count}</div>
                <div class="stat-label">{service_type.replace('_', ' ').title()}</div>
            </div>
"""
        
        html += """
        </div>
    </div>

    <div class="section">
        <h2>🌐 Investigation Results</h2>
"""
        
        # Add results
        for i, result in enumerate(results[:50]):  # Limit to first 50 for HTML
            status_class = f"status-{result.get('link_status', 'unknown')}"
            emails = result.get('emails', [])
            
            html += f"""
        <div class="result-item">
            <div class="result-header">
                <div class="result-title">{result.get('title', 'No Title')}</div>
                <span class="result-status {status_class}">{result.get('link_status', 'unknown').upper()}</span>
            </div>
            <div class="result-url">{result.get('url', '')}</div>
            <div class="result-description">{result.get('description', 'No description available')[:200]}...</div>
"""
            
            if emails:
                html += '<div class="email-list">'
                for email in emails[:10]:  # Limit emails shown
                    html += f'<span class="email-tag">{email}</span>'
                html += '</div>'
            
            html += f"""
            <div class="metadata">
                <div class="metadata-item">
                    <div class="metadata-label">Service Type</div>
                    <div>{result.get('service_type', 'Unknown')}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Content Length</div>
                    <div>{result.get('content_length', 0)} chars</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Links Found</div>
                    <div>{len(result.get('links', []))}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Crawled</div>
                    <div>{result.get('crawled_at', '')[:16]}</div>
                </div>
            </div>
        </div>
"""
        
        html += f"""
    </div>

    <div class="footer">
        <p>Generated by Vireon-INTEL v1.0.0 | {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC</p>
        <p><strong>Disclaimer:</strong> This tool is for educational and lawful investigative purposes only.</p>
    </div>
</body>
</html>
"""
        return html
    
    def build_text_report(self, report_data: Dict[str, Any]) -> str:
        """Build plain text report content"""
        investigation = report_data['investigation']
        results = report_data['results']
        statistics = report_data['statistics']
        
        text = f"""
{'='*80}
VIREON-INTEL INVESTIGATION REPORT
AI-Powered Dark Web OSINT Analysis
{'='*80}

INVESTIGATION OVERVIEW
{'─'*50}
Query: {investigation['query']}
Generated: {investigation['generated_at']}
Report ID: {investigation['report_id']}
Total Results: {investigation['total_results']}

AI ANALYSIS SUMMARY
{'─'*50}
{investigation['summary']}

STATISTICAL SUMMARY
{'─'*50}
Total Results: {statistics['total_results']}
Active Sites: {statistics['active_sites']}
Inactive Sites: {statistics['inactive_sites']}
Total Emails: {statistics['total_emails']}
Unique Domains: {statistics['unique_domains']}

SERVICE TYPE DISTRIBUTION
{'─'*50}
"""
        
        if 'service_types' in statistics:
            for service_type, count in statistics['service_types'].items():
                text += f"{service_type.replace('_', ' ').title()}: {count}\n"
        
        text += f"\n\nDETAILED RESULTS\n{'─'*50}\n"
        
        for i, result in enumerate(results):
            text += f"""
Result #{i+1}
URL: {result.get('url', '')}
Title: {result.get('title', 'No Title')}
Status: {result.get('link_status', 'unknown').upper()}
Service Type: {result.get('service_type', 'Unknown')}
Description: {result.get('description', 'No description')[:200]}...

Emails Found ({len(result.get('emails', []))})
{', '.join(result.get('emails', [])[:10])}

Content Length: {result.get('content_length', 0)} characters
Links Found: {len(result.get('links', []))}
Crawled: {result.get('crawled_at', '')}

{'-'*60}
"""
        
        text += f"""

REPORT METADATA
{'─'*50}
Generated by: Vireon-INTEL v1.0.0
Format: Plain Text
Timestamp: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC

DISCLAIMER
{'─'*50}
This tool is for educational and lawful investigative purposes only.
Users must comply with all relevant laws and institutional policies.

{'='*80}
END OF REPORT
{'='*80}
"""
        return text
    
    def generate_statistics(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate statistical analysis of results"""
        if not results:
            return {
                'total_results': 0,
                'active_sites': 0,
                'inactive_sites': 0,
                'error_sites': 0,
                'total_emails': 0,
                'unique_domains': 0,
                'service_types': {}
            }
        
        stats = {
            'total_results': len(results),
            'active_sites': 0,
            'inactive_sites': 0,
            'error_sites': 0,
            'total_emails': 0,
            'unique_domains': 0,
            'service_types': {},
            'average_content_length': 0,
            'total_links_found': 0
        }
        
        all_emails = set()
        all_domains = set()
        content_lengths = []
        total_links = 0
        
        for result in results:
            # Status counting
            status = result.get('link_status', 'unknown')
            if status == 'active':
                stats['active_sites'] += 1
            elif status == 'inactive':
                stats['inactive_sites'] += 1
            else:
                stats['error_sites'] += 1
            
            # Email counting
            emails = result.get('emails', [])
            all_emails.update(emails)
            
            # Domain extraction
            url = result.get('url', '')
            if url:
                try:
                    from urllib.parse import urlparse
                    domain = urlparse(url).netloc
                    if domain:
                        all_domains.add(domain)
                except:
                    pass
            
            # Service type counting
            service_type = result.get('service_type', 'unknown')
            stats['service_types'][service_type] = stats['service_types'].get(service_type, 0) + 1
            
            # Content analysis
            content_length = result.get('content_length', 0)
            if content_length > 0:
                content_lengths.append(content_length)
            
            # Links counting
            links = result.get('links', [])
            total_links += len(links)
        
        stats['total_emails'] = len(all_emails)
        stats['unique_domains'] = len(all_domains)
        stats['average_content_length'] = sum(content_lengths) // len(content_lengths) if content_lengths else 0
        stats['total_links_found'] = total_links
        
        return stats
    
    def generate_analysis(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate detailed analysis of results"""
        analysis = {
            'top_domains': [],
            'most_common_emails': [],
            'service_analysis': {},
            'security_insights': [],
            'recommendations': []
        }
        
        if not results:
            return analysis
        
        # Domain analysis
        domain_counts = {}
        email_counts = {}
        
        for result in results:
            # Count domains
            url = result.get('url', '')
            if url:
                try:
                    from urllib.parse import urlparse
                    domain = urlparse(url).netloc
                    if domain:
                        domain_counts[domain] = domain_counts.get(domain, 0) + 1
                except:
                    pass
            
            # Count emails
            emails = result.get('emails', [])
            for email in emails:
                email_counts[email] = email_counts.get(email, 0) + 1
        
        # Top domains
        analysis['top_domains'] = sorted(
            domain_counts.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:10]
        
        # Most common emails
        analysis['most_common_emails'] = sorted(
            email_counts.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:20]
        
        # Generate recommendations
        active_sites = sum(1 for r in results if r.get('link_status') == 'active')
        total_sites = len(results)
        
        if active_sites / total_sites < 0.3:
            analysis['recommendations'].append(
                "Low active site ratio detected. Consider expanding search terms or checking Tor connectivity."
            )
        
        if len(set(r.get('service_type', 'unknown') for r in results)) == 1:
            analysis['recommendations'].append(
                "Limited service type diversity. Consider broader search terms for comprehensive investigation."
            )
        
        return analysis
    
    def generate_report_id(self, query: str, results: List[Dict[str, Any]]) -> str:
        """Generate unique report ID"""
        content = f"{query}_{len(results)}_{datetime.utcnow().isoformat()}"
        return hashlib.md5(content.encode()).hexdigest()[:16].upper()
    
    def sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for safe file creation"""
        # Remove or replace invalid characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, '_')
        
        # Limit length and remove extra spaces
        filename = '_'.join(filename.split())[:50]
        
        return filename
    
    async def generate_investigation_report(self, investigation_id: int, 
                                          format_type: str = 'json') -> str:
        """Generate report for a specific investigation from database"""
        print(f"📊 Generating report for investigation {investigation_id}")
        
        # Get investigation data from database
        investigation_data = await DatabaseQueries.get_investigation_results(investigation_id)
        
        if not investigation_data:
            raise ValueError(f"Investigation {investigation_id} not found")
        
        investigation = investigation_data['investigation']
        crawl_results = investigation_data['crawl_results']
        
        # Convert database results to report format
        results = []
        for result in crawl_results:
            result_dict = dict(result)
            
            # Parse JSON fields
            try:
                result_dict['metadata'] = json.loads(result_dict.get('metadata', '{}'))
                result_dict['emails'] = json.loads(result_dict.get('emails', '[]'))
                result_dict['links'] = json.loads(result_dict.get('links', '[]'))
            except:
                pass
            
            results.append(result_dict)
        
        # Generate report
        filename = f"investigation_{investigation_id}"
        report_path = await self.generate_report(
            query=investigation['query'],
            results=results,
            summary=investigation.get('summary', 'No summary available'),
            filename=filename,
            format_type=format_type
        )
        
        return report_path
    
    async def export_all_data(self, format_type: str = 'json') -> str:
        """Export all investigation data"""
        print("📊 Exporting all investigation data")
        
        # Get database statistics
        stats = await DatabaseQueries.get_statistics()
        
        # Get recent investigations
        db_results = await DatabaseQueries.search_results('', limit=1000)
        
        export_data = {
            'export_info': {
                'generated_at': datetime.utcnow().isoformat(),
                'total_investigations': stats.get('total_investigations', 0),
                'total_results': len(db_results),
                'format': format_type
            },
            'statistics': stats,
            'results': db_results
        }
        
        # Generate export file
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        filename = f"vireon_intel_export_{timestamp}"
        
        if format_type == 'json':
            export_path = self.reports_folder / f"{filename}.json"
            with open(export_path, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False, default=str)
        
        elif format_type == 'csv':
            export_path = self.reports_folder / f"{filename}.csv"
            with open(export_path, 'w', newline='', encoding='utf-8') as csvfile:
                if db_results:
                    writer = csv.DictWriter(csvfile, fieldnames=db_results[0].keys())
                    writer.writeheader()
                    writer.writerows(db_results)
        
        print(f"✅ Data export completed: {export_path}")
        return str(export_path)
    
    def get_report_list(self) -> List[Dict[str, Any]]:
        """Get list of generated reports"""
        reports = []
        
        for report_file in self.reports_folder.glob('*'):
            if report_file.is_file():
                stats = report_file.stat()
                reports.append({
                    'filename': report_file.name,
                    'path': str(report_file),
                    'size': stats.st_size,
                    'created': datetime.fromtimestamp(stats.st_ctime).isoformat(),
                    'modified': datetime.fromtimestamp(stats.st_mtime).isoformat()
                })
        
        # Sort by creation time (newest first)
        reports.sort(key=lambda x: x['created'], reverse=True)
        
        return reports
"""
Report generation utilities
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Any
import logging

logger = logging.getLogger(__name__)

class ReportGenerator:
    """Generate investigation reports"""
    
    def __init__(self):
        self.reports_dir = "reports"
        os.makedirs(self.reports_dir, exist_ok=True)
    
    async def generate_report(self, query: str, results: List[Dict], summary: str, filename: str) -> str:
        """Generate JSON report"""
        report_data = {
            'query': query,
            'summary': summary,
            'timestamp': datetime.utcnow().isoformat(),
            'results_count': len(results),
            'results': results
        }
        
        report_path = os.path.join(self.reports_dir, f"{filename}.json")
        
        try:
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(report_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Report generated: {report_path}")
            return report_path
            
        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            return ""
