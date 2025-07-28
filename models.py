"""
Data models for Vireon-INTEL
"""

from datetime import datetime
from dataclasses import dataclass
from typing import List, Dict, Optional, Any
import json

@dataclass
class Investigation:
    """Investigation model"""
    id: Optional[int] = None
    query: str = ""
    refined_query: Optional[str] = None
    status: str = "pending"  # pending, running, completed, failed
    results_count: int = 0
    summary: Optional[str] = None
    report_path: Optional[str] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'query': self.query,
            'refined_query': self.refined_query,
            'status': self.status,
            'results_count': self.results_count,
            'summary': self.summary,
            'report_path': self.report_path,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }

@dataclass
class CrawlResult:
    """Crawl result model"""
    id: Optional[int] = None
    investigation_id: int = 0
    url: str = ""
    title: str = ""
    description: str = ""
    content: str = ""
    metadata: Optional[Dict[str, Any]] = None
    emails: Optional[List[str]] = None
    links: Optional[List[str]] = None
    link_status: str = "unknown"  # active, inactive, error, unknown
    screenshot_path: Optional[str] = None
    created_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'investigation_id': self.investigation_id,
            'url': self.url,
            'title': self.title,
            'description': self.description,
            'content': self.content,
            'metadata': self.metadata,
            'emails': self.emails,
            'links': self.links,
            'link_status': self.link_status,
            'screenshot_path': self.screenshot_path,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

@dataclass
class AIModel:
    """AI model configuration"""
    id: Optional[int] = None
    provider: str = ""  # openrouter, openai, anthropic, google, local
    model_name: str = ""
    base_url: str = ""
    api_key: str = ""
    is_active: bool = True
    created_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (excluding API key)"""
        return {
            'id': self.id,
            'provider': self.provider,
            'model_name': self.model_name,
            'base_url': self.base_url,
            'api_key': '***' if self.api_key else None,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

@dataclass
class SearchResult:
    """Search result from dark web search engines"""
    url: str = ""
    title: str = ""
    description: str = ""
    search_engine: str = ""
    rank: int = 0
    found_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'url': self.url,
            'title': self.title,
            'description': self.description,
            'search_engine': self.search_engine,
            'rank': self.rank,
            'found_at': self.found_at.isoformat() if self.found_at else None
        }

@dataclass
class ForumPost:
    """Forum post model for forum scraping"""
    id: Optional[int] = None
    forum_url: str = ""
    thread_title: str = ""
    post_title: str = ""
    author: str = ""
    content: str = ""
    post_date: Optional[datetime] = None
    post_url: str = ""
    thread_url: str = ""
    replies_count: int = 0
    views_count: int = 0
    created_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'forum_url': self.forum_url,
            'thread_title': self.thread_title,
            'post_title': self.post_title,
            'author': self.author,
            'content': self.content,
            'post_date': self.post_date.isoformat() if self.post_date else None,
            'post_url': self.post_url,
            'thread_url': self.thread_url,
            'replies_count': self.replies_count,
            'views_count': self.views_count,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

@dataclass
class TorCircuit:
    """Tor circuit information"""
    circuit_id: str = ""
    status: str = ""
    path: List[str] = None
    build_flags: List[str] = None
    purpose: str = ""
    created_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.path is None:
            self.path = []
        if self.build_flags is None:
            self.build_flags = []
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'circuit_id': self.circuit_id,
            'status': self.status,
            'path': self.path,
            'build_flags': self.build_flags,
            'purpose': self.purpose,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

@dataclass
class KeywordAlert:
    """Keyword monitoring alert"""
    id: Optional[int] = None
    keyword: str = ""
    url: str = ""
    title: str = ""
    content_snippet: str = ""
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    alert_count: int = 0
    is_active: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'keyword': self.keyword,
            'url': self.url,
            'title': self.title,
            'content_snippet': self.content_snippet,
            'first_seen': self.first_seen.isoformat() if self.first_seen else None,
            'last_seen': self.last_seen.isoformat() if self.last_seen else None,
            'alert_count': self.alert_count,
            'is_active': self.is_active
        }
"""
Database models for Vireon-INTEL
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict, List

@dataclass
class Investigation:
    id: Optional[int] = None
    query: str = ""
    refined_query: Optional[str] = None
    status: str = "pending"
    results_count: int = 0
    summary: Optional[str] = None
    report_path: Optional[str] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

@dataclass
class AIModel:
    id: str
    name: str
    provider: str
    free: bool = False

@dataclass
class CrawlResult:
    id: Optional[int] = None
    investigation_id: int = 0
    url: str = ""
    title: str = ""
    description: str = ""
    content: str = ""
    metadata: Optional[Dict] = None
    emails: Optional[List[str]] = None
    links: Optional[List[str]] = None
    link_status: str = "unknown"
    screenshot_path: Optional[str] = None
    content_hash: Optional[str] = None
    created_at: Optional[datetime] = None
