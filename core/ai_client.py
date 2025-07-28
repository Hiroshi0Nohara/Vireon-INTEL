"""
AI client for query refinement and analysis
Supports multiple providers: OpenRouter, OpenAI, Anthropic, Google
"""

import os
import json
import asyncio
import aiohttp
from typing import Dict, List, Any, Optional
from datetime import datetime

from config import Config
from utils.database import get_db

class AIClient:
    """AI client for OSINT analysis and query refinement"""
    
    def __init__(self):
        self.config = Config()
        self.session = None
        
        # Default providers configuration
        self.providers = {
            'openrouter': {
                'base_url': 'https://openrouter.ai/api/v1',
                'api_key': self.config.OPENROUTER_API_KEY,
                'models': {
                    'deepseek/deepseek-r1-0528:free': 'DeepSeek R1-0528 (Free)',
                    'deepseek/deepseek-r1:free': 'DeepSeek R1 (Free)',
                    'openai/gpt-4o': 'GPT-4o',
                    'anthropic/claude-3-5-sonnet': 'Claude 3.5 Sonnet'
                }
            },
            'openai': {
                'base_url': 'https://api.openai.com/v1',
                'api_key': self.config.OPENAI_API_KEY,
                'models': {
                    'gpt-4o': 'GPT-4o',
                    'gpt-4': 'GPT-4',
                    'gpt-3.5-turbo': 'GPT-3.5 Turbo'
                }
            },
            'anthropic': {
                'base_url': 'https://api.anthropic.com/v1',
                'api_key': self.config.ANTHROPIC_API_KEY,
                'models': {
                    'claude-3-5-sonnet-20241022': 'Claude 3.5 Sonnet',
                    'claude-3-haiku-20240307': 'Claude 3 Haiku'
                }
            }
        }
    
    async def get_session(self):
        """Get or create aiohttp session"""
        if self.session is None:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=60)
            )
        return self.session
    
    async def close(self):
        """Close aiohttp session"""
        if self.session:
            await self.session.close()
            self.session = None
    
    def get_active_config(self) -> Dict[str, str]:
        """Get active AI configuration from database"""
        db = get_db()
        config = db.execute(
            'SELECT * FROM ai_configs ORDER BY created_at DESC LIMIT 1'
        ).fetchone()
        
        if config:
            return {
                'provider': config['provider'],
                'model_name': config['model_name'],
                'base_url': config['base_url'],
                'api_key': config['api_key']
            }
        else:
            # Return default configuration
            return {
                'provider': 'openrouter',
                'model_name': 'deepseek/deepseek-r1-0528:free',
                'base_url': 'https://openrouter.ai/api/v1',
                'api_key': self.config.OPENROUTER_API_KEY
            }
    
    async def refine_query(self, original_query: str, model: Optional[str] = None) -> str:
        """
        Use AI to refine and optimize the search query for dark web OSINT
        """
        config = self.get_active_config()
        model = model or config['model_name']
        
        system_prompt = """You are an expert OSINT (Open Source Intelligence) analyst specializing in dark web investigations. 

Your task is to refine search queries to make them more effective for dark web search engines like Ahmia and TORCH. 

Guidelines:
1. Use specific technical terms related to cybersecurity, hacking, and underground activities
2. Include relevant synonyms and alternative spellings
3. Consider terms that would appear on .onion sites, forums, and marketplaces
4. Remove generic words that won't help narrow down results
5. Add relevant context terms that investigators would find useful
6. Keep the refined query under 50 words
7. Focus on actionable intelligence terms

Return only the refined query, nothing else."""

        user_prompt = f"""Original query: "{original_query}"

Refine this query for effective dark web OSINT investigation. Make it more specific and targeted for finding relevant .onion sites and underground forums."""

        try:
            response = await self.make_api_request(
                config=config,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            refined_query = response.strip().strip('"').strip("'")
            return refined_query if refined_query else original_query
            
        except Exception as e:
            print(f"Query refinement failed: {e}")
            return original_query
    
    async def generate_summary(self, original_query: str, results: List[Dict], model: Optional[str] = None) -> str:
        """
        Generate an AI-powered investigation summary
        """
        config = self.get_active_config()
        model = model or config['model_name']
        
        system_prompt = """You are an expert OSINT analyst specializing in dark web intelligence. 

Create a comprehensive investigation summary based on the search results provided. Your summary should:

1. **Executive Summary**: Brief overview of findings
2. **Key Discoveries**: Most important sites, services, or information found
3. **Risk Assessment**: Potential threats or concerning content identified
4. **Technical Details**: Site metadata, technologies used, contact information found
5. **Recommendations**: Next steps for further investigation
6. **IOCs (Indicators of Compromise)**: Any suspicious domains, emails, or other indicators

Format the response in clear sections with bullet points where appropriate. Focus on actionable intelligence."""

        # Prepare results summary for AI
        results_summary = []
        for i, result in enumerate(results[:20]):  # Limit to first 20 results
            result_text = f"""
Result {i+1}:
- URL: {result.get('url', 'N/A')}
- Title: {result.get('title', 'N/A')}
- Description: {result.get('description', 'N/A')}
- Status: {result.get('link_status', 'unknown')}
- Emails found: {len(result.get('emails', []))}
- Metadata: {json.dumps(result.get('metadata', {}), indent=2) if result.get('metadata') else 'None'}
"""
            results_summary.append(result_text)
        
        user_prompt = f"""Original Query: "{original_query}"

Investigation Results ({len(results)} total sites analyzed):

{''.join(results_summary)}

Provide a comprehensive OSINT investigation summary of these findings."""

        try:
            response = await self.make_api_request(
                config=config,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            return response
            
        except Exception as e:
            print(f"Summary generation failed: {e}")
            return f"Summary generation failed: {str(e)}\n\nRaw results: {len(results)} sites analyzed for query: {original_query}"
    
    async def analyze_content(self, content: str, url: str, model: Optional[str] = None) -> Dict[str, Any]:
        """
        Analyze webpage content for suspicious activities, threats, etc.
        """
        config = self.get_active_config()
        model = model or config['model_name']
        
        system_prompt = """You are a cybersecurity expert analyzing dark web content for threats and suspicious activities.

Analyze the provided webpage content and return a JSON response with the following structure:
{
    "threat_level": "low|medium|high|critical",
    "categories": ["category1", "category2"],
    "suspicious_indicators": ["indicator1", "indicator2"],
    "extracted_entities": {
        "emails": ["email1", "email2"],
        "crypto_addresses": ["addr1", "addr2"],
        "urls": ["url1", "url2"],
        "phone_numbers": ["phone1", "phone2"]
    },
    "content_classification": "marketplace|forum|blog|service|scam|legitimate",
    "key_findings": ["finding1", "finding2"],
    "recommendations": ["action1", "action2"]
}

Categories can include: cybercrime, fraud, malware, drugs, weapons, stolen_data, hacking_tools, tutorials, marketplace, forum, etc."""

        user_prompt = f"""URL: {url}

Content to analyze:
{content[:5000]}  # Limit content to avoid token limits

Provide detailed analysis in the specified JSON format."""

        try:
            response = await self.make_api_request(
                config=config,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            # Try to parse JSON response
            try:
                analysis = json.loads(response)
                return analysis
            except json.JSONDecodeError:
                # If JSON parsing fails, return basic analysis
                return {
                    "threat_level": "unknown",
                    "categories": ["unknown"],
                    "suspicious_indicators": [],
                    "extracted_entities": {},
                    "content_classification": "unknown",
                    "key_findings": [response[:200] + "..."],
                    "recommendations": ["Manual review required"]
                }
            
        except Exception as e:
            print(f"Content analysis failed: {e}")
            return {
                "threat_level": "unknown",
                "categories": ["error"],
                "suspicious_indicators": [],
                "extracted_entities": {},
                "content_classification": "error",
                "key_findings": [f"Analysis failed: {str(e)}"],
                "recommendations": ["Retry analysis or manual review"]
            }
    
    async def make_api_request(self, config: Dict, model: str, messages: List[Dict]) -> str:
        """
        Make API request to configured AI provider
        """
        session = await self.get_session()
        
        headers = {
            'Content-Type': 'application/json'
        }
        
        # Provider-specific configuration
        if config['provider'] == 'openrouter':
            headers['Authorization'] = f"Bearer {config['api_key']}"
            headers['HTTP-Referer'] = "https://vireon-intel.local"
            headers['X-Title'] = "Vireon-INTEL"
            
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 4000
            }
            
            endpoint = f"{config['base_url']}/chat/completions"
            
        elif config['provider'] == 'openai':
            headers['Authorization'] = f"Bearer {config['api_key']}"
            
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 4000
            }
            
            endpoint = f"{config['base_url']}/chat/completions"
            
        elif config['provider'] == 'anthropic':
            headers['x-api-key'] = config['api_key']
            headers['anthropic-version'] = '2023-06-01'
            
            payload = {
                "model": model,
                "messages": messages,
                "max_tokens": 4000
            }
            
            endpoint = f"{config['base_url']}/messages"
            
        else:
            raise ValueError(f"Unsupported provider: {config['provider']}")
        
        async with session.post(endpoint, headers=headers, json=payload) as response:
            if response.status == 200:
                data = await response.json()
                
                if config['provider'] == 'anthropic':
                    return data['content'][0]['text']
                else:
                    return data['choices'][0]['message']['content']
            else:
                error_text = await response.text()
                raise Exception(f"API request failed: {response.status} - {error_text}")
"""
AI client for LLM integration
"""

import os
import asyncio
from typing import Dict, List, Any, Optional
import logging

try:
    import litellm
except ImportError:
    litellm = None

logger = logging.getLogger(__name__)

class AIClient:
    """AI client for various LLM providers"""
    
    def __init__(self):
        self.api_key = os.getenv('OPENROUTER_API_KEY', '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')
        self.base_url = "https://openrouter.ai/api/v1"
        self.default_model = "deepseek/deepseek-r1-0528:free"
    
    async def refine_query(self, query: str, model: str = None) -> str:
        """Refine search query using AI"""
        if not model:
            model = self.default_model
            
        try:
            if litellm:
                response = await asyncio.to_thread(
                    litellm.completion,
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are an OSINT expert. Refine the given search query to be more effective for dark web and OSINT investigations. Return only the refined query."
                        },
                        {
                            "role": "user",
                            "content": f"Refine this search query for OSINT investigation: {query}"
                        }
                    ],
                    api_key=self.api_key,
                    base_url=self.base_url
                )
                return response.choices[0].message.content.strip()
            else:
                logger.warning("LiteLLM not available, returning original query")
                return query
        except Exception as e:
            logger.error(f"AI query refinement failed: {e}")
            return query
    
    async def generate_summary(self, query: str, results: List[Dict], model: str = None) -> str:
        """Generate AI-powered summary of investigation results"""
        if not model:
            model = self.default_model
            
        try:
            if litellm:
                results_text = "\n".join([
                    f"- {result.get('title', 'No title')}: {result.get('description', 'No description')[:200]}"
                    for result in results[:10]  # Limit to first 10 results
                ])
                
                response = await asyncio.to_thread(
                    litellm.completion,
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are an OSINT analyst. Provide a comprehensive summary of investigation results."
                        },
                        {
                            "role": "user",
                            "content": f"Query: {query}\n\nResults found:\n{results_text}\n\nProvide a detailed summary of these findings:"
                        }
                    ],
                    api_key=self.api_key,
                    base_url=self.base_url
                )
                return response.choices[0].message.content.strip()
            else:
                return f"Investigation completed for '{query}'. Found {len(results)} results across various dark web sources."
        except Exception as e:
            logger.error(f"AI summary generation failed: {e}")
            return f"Investigation completed for '{query}'. Found {len(results)} results."
