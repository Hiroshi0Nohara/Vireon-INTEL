"""
Report generation for investigations
Generate comprehensive HTML and PDF reports from investigation data
"""

import os
import json
from typing import Dict, Any, List
from datetime import datetime
from pathlib import Path
import sqlite3

from config import Config

class ReportGenerator:
    """
    Generate comprehensive investigation reports
    Features:
    - HTML report generation
    - PDF export capability
    - Investigation summary
    - Data visualization
    """
    
    def __init__(self):
        self.config = Config()
        self.reports_dir = Path(self.config.REPORTS_DIR)
        self.reports_dir.mkdir(exist_ok=True)
    
    def generate_investigation_report(self, investigation_id: int) -> str:
        """Generate a comprehensive investigation report"""
        print(f"📋 Generating report for investigation {investigation_id}")
        
        # Get investigation data
        investigation_data = self.get_investigation_data(investigation_id)
        if not investigation_data:
            raise ValueError(f"Investigation {investigation_id} not found")
        
        # Generate report content
        report_content = self.create_html_report(investigation_data)
        
        # Save report to file
        filename = f"investigation_{investigation_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        report_path = self.reports_dir / filename
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(report_content)
        
        print(f"✅ Report generated: {report_path}")
        return str(report_path)
    
    def get_investigation_data(self, investigation_id: int) -> Dict[str, Any]:
        """Get investigation data from database"""
        try:
            with sqlite3.connect(self.config.DATABASE_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                # Get investigation details
                cursor.execute("""
                    SELECT * FROM investigations WHERE id = ?
                """, (investigation_id,))
                investigation = cursor.fetchone()
                
                if not investigation:
                    return {}
                
                # Get crawl results
                cursor.execute("""
                    SELECT * FROM crawl_results WHERE investigation_id = ?
                    ORDER BY created_at DESC
                """, (investigation_id,))
                crawl_results = cursor.fetchall()
                
                # Get forum posts
                cursor.execute("""
                    SELECT * FROM forum_posts WHERE investigation_id = ?
                    ORDER BY created_at DESC
                """, (investigation_id,))
                forum_posts = cursor.fetchall()
                
                # Get email extractions
                cursor.execute("""
                    SELECT * FROM email_extractions WHERE investigation_id = ?
                """, (investigation_id,))
                email_extractions = cursor.fetchall()
                
                # Get screenshots
                cursor.execute("""
                    SELECT * FROM screenshots WHERE investigation_id = ?
                """, (investigation_id,))
                screenshots = cursor.fetchall()
                
                return {
                    'investigation': dict(investigation),
                    'crawl_results': [dict(row) for row in crawl_results],
                    'forum_posts': [dict(row) for row in forum_posts],
                    'email_extractions': [dict(row) for row in email_extractions],
                    'screenshots': [dict(row) for row in screenshots]
                }
                
        except Exception as e:
            print(f"Error getting investigation data: {e}")
            return {}
    
    def create_html_report(self, data: Dict[str, Any]) -> str:
        """Create HTML report from investigation data"""
        investigation = data['investigation']
        crawl_results = data.get('crawl_results', [])
        forum_posts = data.get('forum_posts', [])
        email_extractions = data.get('email_extractions', [])
        screenshots = data.get('screenshots', [])
        
        # Generate report HTML
        html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Investigation Report #{investigation['id']}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            line-height: 1.6;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .header {{
            border-bottom: 3px solid #007acc;
            padding-bottom: 20px;
            margin-bottom: 30px;
        }}
        .header h1 {{
            color: #007acc;
            margin: 0;
        }}
        .meta-info {{
            background: #f8f9fa;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 20px;
        }}
        .section {{
            margin-bottom: 30px;
        }}
        .section h2 {{
            color: #333;
            border-bottom: 2px solid #007acc;
            padding-bottom: 5px;
        }}
        .result-item {{
            background: #f8f9fa;
            padding: 15px;
            margin-bottom: 10px;
            border-radius: 5px;
            border-left: 4px solid #007acc;
        }}
        .url {{
            font-family: monospace;
            background: #e9ecef;
            padding: 2px 6px;
            border-radius: 3px;
            word-break: break-all;
        }}
        .stats {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 20px;
        }}
        .stat-card {{
            background: #007acc;
            color: white;
            padding: 15px;
            border-radius: 5px;
            text-align: center;
        }}
        .stat-number {{
            font-size: 2em;
            font-weight: bold;
        }}
        .email-list {{
            background: #fff3cd;
            padding: 10px;
            border-radius: 5px;
            border-left: 4px solid #ffc107;
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #dee2e6;
            text-align: center;
            color: #6c757d;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Investigation Report #{investigation['id']}</h1>
            <p><strong>Query:</strong> {investigation['query']}</p>
        </div>
        
        <div class="meta-info">
            <div class="stats">
                <div class="stat-card">
                    <div class="stat-number">{len(crawl_results)}</div>
                    <div>Sites Crawled</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{len(forum_posts)}</div>
                    <div>Forum Posts</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{len(email_extractions)}</div>
                    <div>Emails Found</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{len(screenshots)}</div>
                    <div>Screenshots</div>
                </div>
            </div>
            
            <p><strong>Status:</strong> {investigation['status'].title()}</p>
            <p><strong>Created:</strong> {investigation['created_at']}</p>
            {f"<p><strong>Completed:</strong> {investigation['completed_at']}</p>" if investigation.get('completed_at') else ""}
        </div>
        
        {self.generate_executive_summary_section(crawl_results, email_extractions)}
        {self.generate_ioc_section(crawl_results, forum_posts, email_extractions)}
        {self.generate_crawl_results_section(crawl_results)}
        {self.generate_forum_posts_section(forum_posts)}
        {self.generate_email_section(email_extractions)}
        {self.generate_screenshots_section(screenshots)}
        
        <div class="footer">
            <p>Report generated by Vireon-INTEL on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p>⚠️ This tool is for educational and lawful investigative purposes only.</p>
        </div>
    </div>
</body>
</html>
        """
        
        return html_content
    
    def generate_crawl_results_section(self, crawl_results: List[Dict]) -> str:
        """Generate crawl results section"""
        if not crawl_results:
            return ""
        
        section = '<div class="section"><h2>🕸️ Crawl Results</h2>'
        
        for result in crawl_results[:20]:  # Limit to first 20 results
            try:  # NULL/malformed metadata must never crash report rendering
                metadata = json.loads(result.get('metadata') or '{}')
            except Exception:
                metadata = {}
            section += f"""
            <div class="result-item">
                <h4>{result.get('title', 'No Title')}</h4>
                <p><strong>URL:</strong> <span class="url">{result.get('url', '')}</span></p>
                <p><strong>Source:</strong> {result.get('source', 'Unknown')}</p>
                {f"<p><strong>Description:</strong> {result.get('description', '')}</p>" if result.get('description') else ""}
                <p><strong>Found:</strong> {result.get('created_at', '')}</p>
            </div>
            """
        
        section += '</div>'
        return section
    
    def generate_forum_posts_section(self, forum_posts: List[Dict]) -> str:
        """Generate forum posts section"""
        if not forum_posts:
            return ""
        
        section = '<div class="section"><h2>💬 Forum Posts</h2>'
        
        for post in forum_posts[:10]:  # Limit to first 10 posts
            section += f"""
            <div class="result-item">
                <h4>{post.get('title', 'No Title')}</h4>
                <p><strong>Author:</strong> {post.get('author', 'Unknown')}</p>
                <p><strong>Forum:</strong> <span class="url">{post.get('forum_url', '')}</span></p>
                <p><strong>Content:</strong> {post.get('content', '')[:500]}...</p>
                <p><strong>Posted:</strong> {post.get('timestamp', '')}</p>
            </div>
            """
        
        section += '</div>'
        return section
    
    def generate_email_section(self, email_extractions: List[Dict]) -> str:
        """Generate email extractions section"""
        if not email_extractions:
            return ""
        
        # Collect unique emails
        unique_emails = set()
        for extraction in email_extractions:
            if extraction.get('email'):
                unique_emails.add(extraction['email'])
        
        section = '<div class="section"><h2>📧 Email Addresses</h2>'
        section += '<div class="email-list">'
        section += '<p><strong>Unique emails found:</strong></p><ul>'
        
        for email in sorted(unique_emails):
            section += f'<li>{email}</li>'
        
        section += '</ul></div></div>'
        return section
    
    def generate_screenshots_section(self, screenshots: List[Dict]) -> str:
        """Generate screenshots section"""
        if not screenshots:
            return ""
        
        section = '<div class="section"><h2>📸 Screenshots</h2>'
        
        for screenshot in screenshots:
            section += f"""
            <div class="result-item">
                <p><strong>URL:</strong> <span class="url">{screenshot.get('url', '')}</span></p>
                <p><strong>File:</strong> {screenshot.get('filename', '')}</p>
                <p><strong>Captured:</strong> {screenshot.get('created_at', '')}</p>
            </div>
            """
        
        section += '</div>'
        return section
    def generate_executive_summary_section(self, crawl_results, email_extractions):
        live = sum(1 for r in crawl_results if r.get('link_status') in ('active','live','up'))
        s = '<div class="section"><h2>📋 Executive Summary</h2><div class="meta-info">'
        s += f"<p><strong>Findings:</strong> {len(crawl_results)} site(s) collected "
        s += f"({live} verified live at time of crawl).</p>"
        if email_extractions:
            uniq = {e['email'] for e in email_extractions if e.get('email')}
            s += f"<p><strong>Contacts:</strong> {len(uniq)} unique email address(es) surfaced.</p>"
        s += ("<p><strong>Methodology:</strong> Query refinement via configured AI, multi-engine "
              "dark-web search over Tor, content crawling and indicator extraction.</p></div></div>")
        return s

    def generate_ioc_section(self, crawl_results, forum_posts, email_extractions):
        try:
            from core.analyzers.ioc_extractor import IOCExtractor
            ex = IOCExtractor()
            comb = ex._empty()
            for r in crawl_results:
                for field in ('title','description','content'):
                    if r.get(field):
                        part = ex.extract(r[field])
                        for k in ('emails','bitcoin','ethereum','monero','onion','url',
                                  'ipv4','ipv6','phone','telegram','wickr'):
                            comb[k] = list(set(comb[k]+part[k]))
                md = r.get('metadata','')
                if isinstance(md, str):
                    try:
                        md = json.loads(md)
                    except Exception:
                        md = {}
                if isinstance(md, dict) and isinstance(md.get('emails'), list):
                    comb['emails'] = list(set(comb['emails']+md['emails']))
            for e in email_extractions:
                if e.get('email'):
                    comb['emails'] = list(set(comb['emails']+[e['email']]))
            for p in forum_posts:
                if p.get('content'):
                    part = ex.extract(p['content'])
                    for k in ('emails','bitcoin','ethereum','monero','onion','url','ipv4','phone'):
                        comb[k] = list(set(comb[k]+part[k]))
            if not any(comb.values()):
                return ""
            s = '<div class="section"><h2>🧩 Indicators of Compromise</h2>'
            ordered = [('emails','📧 Emails'),('bitcoin','₿ Bitcoin'),('ethereum','⬡ Ethereum'),
                       ('monero','◈ Monero'),('onion','🧅 .onion Links'),('url','🔗 URLs'),
                       ('ipv4','🖧 IPv4'),('ipv6','🖧 IPv6'),('phone','📞 Phones'),
                       ('telegram','💬 Telegram'),('wickr','💬 Wickr')]
            for key,label in ordered:
                items = comb.get(key, [])
                if items:
                    s += f'<p><strong>{label}</strong></p><ul>'
                    for it in sorted(items)[:50]:
                        s += f'<li style="word-break:break-all;">{it}</li>'
                    s += '</ul>'
            s += '</div>'
            return s
        except Exception as e:
            print(f"IOC section generation failed: {e}")
            return ""

    def export_csv(self, investigation_id, path=None):
        import csv
        data = self.get_investigation_data(investigation_id)
        cr = data.get('crawl_results', [])
        if not cr:
            return ""
        path = path or str(self.reports_dir / f"investigation_{investigation_id}_results.csv")
        with open(path,'w',newline='',encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['url','title','description','link_status','created_at'])
            w.writeheader()
            for r in cr:
                w.writerow({k: r.get(k,'') for k in w.fieldnames})
        return path

    def generate_pdf_report(self, investigation_id):
        data = self.get_investigation_data(investigation_id)
        if not data:
            raise ValueError(f"Investigation {investigation_id} not found")
        inv = data['investigation']; cr = data.get('crawl_results', []); ee = data.get('email_extractions', [])
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.units import inch
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        except ImportError:
            print("reportlab not installed; falling back to HTML")
            return self.generate_investigation_report(investigation_id)
        fn = f"investigation_{investigation_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        rp = str(self.reports_dir / fn)
        st = getSampleStyleSheet()
        title = ParagraphStyle('T', parent=st['Title'], fontSize=18, spaceAfter=14, textColor=colors.HexColor('#0b3d66'))
        h2 = ParagraphStyle('H2', parent=st['Heading2'], textColor=colors.HexColor('#0b3d66'))
        body = ParagraphStyle('B', parent=st['BodyText'], fontSize=9, leading=13, wordWrap='CJK')
        mono = ParagraphStyle('M', parent=st['Code'], fontSize=8)
        def esc(t): return str(t or '').replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
        story = [Paragraph("Vireon-INTEL Investigation Report", title),
                 Paragraph(f"Query: <b>{esc(inv.get('query'))}</b>", body),
                 Paragraph(f"Status: {esc(inv.get('status'))} | Created: {esc(inv.get('created_at'))}", body),
                 Spacer(1,12),
                 Paragraph("Executive Summary", h2),
                 Paragraph(f"{len(cr)} site(s) collected. {len(ee)} email indicator(s) surfaced.", body),
                 Spacer(1,12), Paragraph("Indicators of Compromise", h2)]
        try:
            from core.analyzers.ioc_extractor import IOCExtractor
            ex = IOCExtractor(); counts = {'emails':[],'bitcoin':[],'ethereum':[],'monero':[],'onion':[],'url':[]}
            for r in cr:
                for f in ('title','description','content'):
                    if r.get(f):
                        part = ex.extract(r[f])
                        for k in counts:
                            counts[k] = list(set(counts[k]+part[k]))
            for e in ee:
                if e.get('email'):
                    counts['emails'].append(e['email'])
            rows = [["Indicator Type","Count"]]
            for k,items in counts.items():
                if items:
                    rows.append([k.title(), len(set(items))])
            if len(rows) > 1:
                tbl = Table(rows, colWidths=[2.5*inch, 1.0*inch])
                tbl.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#0b3d66')),
                                         ('TEXTCOLOR',(0,0),(-1,0),colors.white),
                                         ('GRID',(0,0),(-1,-1),0.5,colors.grey),
                                         ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
                                         ('FONTSIZE',(0,0),(-1,-1),8)]))
                story.append(tbl)
        except Exception as exc:
            story.append(Paragraph(f"(IOC extraction unavailable: {exc})", body))
        story.append(Spacer(1,16)); story.append(Paragraph("Collected Sites", h2))
        for r in cr[:50]:
            story.append(Paragraph(f"<b>{esc(r.get('title') or r.get('url'))}</b>", body))
            story.append(Paragraph(esc(r.get('url')), mono))
            if r.get('description'):
                story.append(Paragraph(esc(r['description'])[:500], body))
            story.append(Spacer(1,6))
        story.append(Spacer(1,16))
        story.append(Paragraph("Report generated by Vireon-INTEL. For authorized investigative purposes only.", body))
        doc = SimpleDocTemplate(rp, pagesize=letter, leftMargin=0.9*inch, rightMargin=0.9*inch,
                                topMargin=0.9*inch, bottomMargin=0.9*inch)
        doc.build(story)
        print(f"✅ PDF report generated: {rp}")
        return rp
