"""
AI Analyzer - Integrates with various AI providers for intelligence analysis
"""

import aiohttp
import json
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import os

class AiAnalyzer:
    """AI-powered analysis of OSINT investigation results"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('AiAnalyzer')
        
        # AI Configuration
        self.provider = config.get('provider', 'openrouter')
        self.base_url = config.get('base_url', 'https://openrouter.ai/api/v1')
        self.api_key = config.get('api_key', os.getenv('OPENROUTER_API_KEY', 
                                 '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'))
        self.model = config.get('model', 'deepseek/deepseek-r1-0528:free')
        self.max_tokens = config.get('max_tokens', 4000)
        self.temperature = config.get('temperature', 0.7)
        
        # System prompts for different analysis types
        self.system_prompts = {
            'investigation': """You are an expert OSINT analyst specializing in dark web investigations. 
            Analyze the provided data and generate comprehensive intelligence reports with actionable insights. 
            Focus on:
            - Threat assessment and risk levels
            - Pattern identification and anomalies
            - Operational security recommendations
            - Intelligence value assessment
            - Follow-up investigation suggestions
            
            Always maintain professional objectivity and emphasize legal compliance.""",
            
            'threat_analysis': """You are a cybersecurity threat analyst. Analyze the dark web intelligence 
            for potential threats, malicious activities, and security implications. Provide:
            - Threat categorization and severity
            - IOCs (Indicators of Compromise)
            - Attack vector analysis
            - Mitigation recommendations
            - Timeline analysis""",
            
            'market_analysis': """You are an expert in dark web marketplace analysis. Examine the data for:
            - Market trends and pricing patterns
            - Vendor reputation and activity
            - Product categories and availability
            - Payment methods and cryptocurrencies
            - Geographic distribution patterns""",
            
            'forum_analysis': """You are a forum and community analyst. Analyze discussion patterns for:
            - Community sentiment and topics
            - Key actors and influencers
            - Communication patterns
            - Emerging trends and discussions
            - Network relationship mapping"""
        }
    
    async def analyze_investigation_results(self, results: List[Dict[str, Any]], 
                                          analysis_type: str = 'investigation') -> str:
        """Analyze investigation results using AI"""
        try:
            self.logger.info(f"Starting AI analysis of {len(results)} results")
            
            # Prepare analysis prompt
            prompt = self._build_analysis_prompt(results, analysis_type)
            
            # Make AI API call
            analysis = await self._make_ai_request(prompt, analysis_type)
            
            self.logger.info("AI analysis completed successfully")
            return analysis
            
        except Exception as e:
            self.logger.error(f"AI analysis failed: {e}")
            return f"AI analysis failed: {str(e)}"
    
    def _build_analysis_prompt(self, results: List[Dict[str, Any]], analysis_type: str) -> str:
        """Build comprehensive analysis prompt"""
        
        # Basic statistics
        total_sites = len(results)
        active_sites = sum(1 for r in results if r.get('is_active', False))
        total_emails = sum(len(r.get('emails', [])) for r in results)
        total_links = sum(len(r.get('links', [])) for r in results)
        
        # Collect unique domains
        domains = set()
        for result in results:
            try:
                from urllib.parse import urlparse
                domain = urlparse(result['url']).netloc
                domains.add(domain)
            except:
                pass
        
        # Collect all keywords
        all_keywords = []
        for result in results:
            all_keywords.extend(result.get('keywords', []))
        
        keyword_counts = {}
        for keyword in all_keywords:
            keyword_counts[keyword] = keyword_counts.get(keyword, 0) + 1
        
        # Build prompt
        prompt = f"""Please analyze the following dark web OSINT investigation results:

INVESTIGATION SUMMARY:
- Total sites investigated: {total_sites}
- Active sites found: {active_sites}
- Inactive/error sites: {total_sites - active_sites}
- Unique domains: {len(domains)}
- Email addresses found: {total_emails}
- Links discovered: {total_links}

TOP KEYWORDS FOUND:
{self._format_keyword_analysis(keyword_counts)}

DETAILED SITE INFORMATION:
"""
        
        # Add detailed site information (limit to prevent token overflow)
        sites_to_analyze = results[:20]  # Limit to first 20 sites
        
        for i, result in enumerate(sites_to_analyze, 1):
            prompt += f"""
Site {i}: {result['url']}
Title: {result.get('title', 'N/A')}
Status: {'Active' if result.get('is_active') else 'Inactive'}
Response Code: {result.get('response_code', 'N/A')}
Description: {result.get('description', 'N/A')[:200]}...
Emails: {len(result.get('emails', []))} found
Links: {len(result.get('links', []))} found
Keywords: {', '.join(result.get('keywords', [])[:5])}
Source: {result.get('source', 'Unknown')}
---"""
        
        if len(results) > 20:
            prompt += f"\n[Additional {len(results) - 20} sites not shown due to length constraints]"
        
        # Add analysis request based on type
        if analysis_type == 'investigation':
            prompt += """

ANALYSIS REQUIRED:
1. Executive Summary: Provide a high-level overview of the investigation findings
2. Threat Assessment: Identify potential security threats and risks
3. Key Findings: Highlight the most significant discoveries
4. Pattern Analysis: Identify recurring themes, connections, or anomalies
5. Intelligence Value: Assess the value of the gathered intelligence
6. Operational Security: Note any OPSEC concerns or recommendations
7. Follow-up Actions: Suggest specific next steps for the investigation
8. Legal Considerations: Note any legal or compliance considerations

Please provide a professional, detailed analysis suitable for an intelligence report."""
        
        elif analysis_type == 'threat_analysis':
            prompt += """

THREAT ANALYSIS REQUIRED:
1. Threat Categorization: Classify identified threats by type and severity
2. IOCs: Extract potential Indicators of Compromise
3. Attack Vectors: Identify possible attack methods or techniques
4. Target Analysis: Determine potential targets or victims
5. Attribution Clues: Note any attribution indicators
6. Mitigation Strategies: Recommend defensive measures
7. Risk Assessment: Rate overall risk levels and impact potential"""
        
        return prompt
    
    def _format_keyword_analysis(self, keyword_counts: Dict[str, int]) -> str:
        """Format keyword analysis for the prompt"""
        if not keyword_counts:
            return "No significant keywords detected"
        
        # Sort by frequency
        sorted_keywords = sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True)
        
        # Take top 10
        top_keywords = sorted_keywords[:10]
        
        formatted = []
        for keyword, count in top_keywords:
            formatted.append(f"- {keyword}: {count} occurrences")
        
        return "\n".join(formatted)
    
    async def _make_ai_request(self, prompt: str, analysis_type: str) -> str:
        """Make request to AI API"""
        
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        # Add OpenRouter specific headers if using OpenRouter
        if 'openrouter' in self.base_url:
            headers['HTTP-Referer'] = 'https://vireon-intel.local'
            headers['X-Title'] = 'Vireon-INTEL OSINT Analysis'
        
        # Prepare request body
        request_data = {
            'model': self.model,
            'messages': [
                {
                    'role': 'system',
                    'content': self.system_prompts.get(analysis_type, self.system_prompts['investigation'])
                },
                {
                    'role': 'user',
                    'content': prompt
                }
            ],
            'max_tokens': self.max_tokens,
            'temperature': self.temperature,
            'top_p': 1.0
        }
        
        # Add model-specific parameters for DeepSeek
        if 'deepseek' in self.model.lower():
            request_data['stream'] = False
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=request_data,
                    timeout=aiohttp.ClientTimeout(total=120)  # 2 minute timeout for AI analysis
                ) as response:
                    
                    if response.status != 200:
                        error_text = await response.text()
                        raise Exception(f"AI API request failed: {response.status} - {error_text}")
                    
                    response_data = await response.json()
                    
                    # Extract the analysis from response
                    if 'choices' in response_data and len(response_data['choices']) > 0:
                        analysis = response_data['choices'][0]['message']['content']
                        return analysis
                    else:
                        raise Exception("Invalid response format from AI API")
        
        except aiohttp.ClientError as e:
            raise Exception(f"Network error during AI request: {str(e)}")
        except Exception as e:
            raise Exception(f"AI request failed: {str(e)}")
    
    async def refine_search_query(self, original_query: str, context: Dict[str, Any] = None) -> str:
        """Use AI to refine and improve search queries"""
        
        prompt = f"""As an expert OSINT analyst, please refine the following dark web search query to make it more effective:

Original Query: "{original_query}"

Context: {json.dumps(context, indent=2) if context else "No additional context provided"}

Please provide:
1. An improved version of the query with better keywords
2. Alternative search terms that might yield relevant results
3. Specific .onion sites or forums that might be relevant
4. Search strategies for better coverage

Focus on terms commonly used in dark web communities while maintaining ethical guidelines."""
        
        try:
            refined_query = await self._make_ai_request(prompt, 'investigation')
            return refined_query
        except Exception as e:
            self.logger.error(f"Query refinement failed: {e}")
            return f"Query refinement failed: {str(e)}"
    
    async def analyze_content_sentiment(self, content: str) -> Dict[str, Any]:
        """Analyze sentiment and content themes"""
        
        prompt = f"""Analyze the following dark web content for sentiment, themes, and potential threats:

Content: {content[:2000]}...

Provide analysis in the following format:
1. Sentiment: [Positive/Negative/Neutral/Mixed]
2. Main Themes: [List of key themes]
3. Threat Level: [Low/Medium/High/Critical]
4. Content Type: [Forum discussion/Marketplace/Tutorial/News/Other]
5. Key Terms: [Important terms or phrases]
6. Potential Concerns: [Any red flags or concerning elements]"""
        
        try:
            analysis = await self._make_ai_request(prompt, 'threat_analysis')
            
            # Parse the analysis into structured format
            return {
                'analysis': analysis,
                'timestamp': datetime.now().isoformat(),
                'model_used': self.model
            }
        except Exception as e:
            self.logger.error(f"Content sentiment analysis failed: {e}")
            return {
                'analysis': f"Analysis failed: {str(e)}",
                'timestamp': datetime.now().isoformat(),
                'model_used': self.model
            }
    
    async def generate_investigation_report(self, results: List[Dict[str, Any]], 
                                          target: str, investigation_type: str) -> str:
        """Generate a comprehensive investigation report"""
        
        # Perform main analysis
        main_analysis = await self.analyze_investigation_results(results, 'investigation')
        
        # Perform threat analysis
        threat_analysis = await self.analyze_investigation_results(results, 'threat_analysis')
        
        # Generate executive summary
        exec_summary_prompt = f"""Based on the investigation of "{target}", create an executive summary 
        suitable for management or stakeholders. The investigation found {len(results)} results.
        
        Key points to cover:
        - Investigation scope and objectives
        - High-level findings
        - Risk assessment
        - Recommended actions
        - Resource requirements for follow-up
        
        Keep it concise but comprehensive, suitable for non-technical audiences."""
        
        exec_summary = await self._make_ai_request(exec_summary_prompt, 'investigation')
        
        # Combine into comprehensive report
        report = f"""# VIREON-INTEL INVESTIGATION REPORT

## Executive Summary
{exec_summary}

## Detailed Analysis
{main_analysis}

## Threat Assessment
{threat_analysis}

## Technical Details
- Investigation Target: {target}
- Investigation Type: {investigation_type}
- Total Results: {len(results)}
- Analysis Model: {self.model}
- Report Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---
*This report was generated by Vireon-INTEL AI Analysis System*
*For educational and authorized investigative purposes only*
"""
        
        return report
    
    def update_configuration(self, new_config: Dict[str, Any]):
        """Update AI configuration"""
        self.config.update(new_config)
        
        # Update key parameters
        self.provider = self.config.get('provider', self.provider)
        self.base_url = self.config.get('base_url', self.base_url)
        self.api_key = self.config.get('api_key', self.api_key)
        self.model = self.config.get('model', self.model)
        self.max_tokens = self.config.get('max_tokens', self.max_tokens)
        self.temperature = self.config.get('temperature', self.temperature)
        
        self.logger.info(f"AI configuration updated: {self.provider} - {self.model}")
