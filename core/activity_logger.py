"""
Real-time Activity Logger for Vireon-INTEL
Captures all application activities including UI interactions, searches, and scraping operations
"""

import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
import threading
from queue import Queue
import logging

class ActivityLogger:
    def __init__(self):
        self.activity_queue = Queue()
        self.log_entries = []
        self.max_log_entries = 1000  # Keep last 1000 entries
        self.is_running = False
        self.log_thread = None
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger('VireonActivityLogger')
        
    def start_logging(self):
        """Start the activity logging thread"""
        if not self.is_running:
            self.is_running = True
            self.log_thread = threading.Thread(target=self._log_worker, daemon=True)
            self.log_thread.start()
            self.log_activity('SYSTEM', 'Activity logging started', {
                'timestamp': datetime.now().isoformat(),
                'action': 'logger_start'
            })
    
    def stop_logging(self):
        """Stop the activity logging thread"""
        if self.is_running:
            self.is_running = False
            if self.log_thread:
                self.log_thread.join(timeout=1)
            self.log_activity('SYSTEM', 'Activity logging stopped', {
                'timestamp': datetime.now().isoformat(),
                'action': 'logger_stop'
            })
    
    def log_activity(self, category: str, action: str, details: Optional[Dict[str, Any]] = None):
        """Log an activity with timestamp and details"""
        if details is None:
            details = {}
            
        entry = {
            'timestamp': datetime.now().isoformat(),
            'category': category.upper(),
            'action': action,
            'details': details,
            'minute_mark': datetime.now().strftime('%Y-%m-%d %H:%M')
        }
        
        self.activity_queue.put(entry)
        
        # Also log to console immediately for real-time monitoring
        self.logger.info(f"[{category}] {action} - {json.dumps(details, indent=None)}")
    
    def log_ui_interaction(self, element: str, interaction_type: str, details: Optional[Dict[str, Any]] = None):
        """Log UI interactions like clicks, scrolls, form submissions"""
        if details is None:
            details = {}
            
        details.update({
            'element': element,
            'interaction_type': interaction_type,
            'user_agent': details.get('user_agent', 'Unknown'),
            'page_url': details.get('page_url', 'Unknown')
        })
        
        self.log_activity('UI_INTERACTION', f'{interaction_type.upper()} on {element}', details)
    
    def log_search_operation(self, query: str, search_engine: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Log search operations"""
        if details is None:
            details = {}
            
        details.update({
            'query': query,
            'search_engine': search_engine,
            'status': status,
            'results_count': details.get('results_count', 0)
        })
        
        self.log_activity('SEARCH', f'Search via {search_engine}', details)
    
    def log_scraping_operation(self, url: str, scraper_type: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Log scraping operations"""
        if details is None:
            details = {}
            
        details.update({
            'url': url,
            'scraper_type': scraper_type,
            'status': status,
            'data_extracted': details.get('data_extracted', False),
            'error_message': details.get('error_message', None)
        })
        
        self.log_activity('SCRAPING', f'{scraper_type} scraping {url}', details)
    
    def log_ai_operation(self, operation: str, model: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Log AI operations"""
        if details is None:
            details = {}
            
        details.update({
            'operation': operation,
            'model': model,
            'status': status,
            'tokens_used': details.get('tokens_used', 0),
            'response_time': details.get('response_time', 0)
        })
        
        self.log_activity('AI', f'{operation} using {model}', details)
    
    def log_tor_operation(self, operation: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Log Tor network operations"""
        if details is None:
            details = {}
            
        details.update({
            'operation': operation,
            'status': status,
            'circuit_id': details.get('circuit_id', None),
            'exit_node': details.get('exit_node', None)
        })
        
        self.log_activity('TOR', f'Tor {operation}', details)
    
    def log_database_operation(self, operation: str, table: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Log database operations"""
        if details is None:
            details = {}
            
        details.update({
            'operation': operation,
            'table': table,
            'status': status,
            'rows_affected': details.get('rows_affected', 0)
        })
        
        self.log_activity('DATABASE', f'{operation} on {table}', details)
    
    def _log_worker(self):
        """Background worker to process log entries"""
        while self.is_running:
            try:
                if not self.activity_queue.empty():
                    entry = self.activity_queue.get(timeout=1)
                    self.log_entries.append(entry)
                    
                    # Keep only the most recent entries
                    if len(self.log_entries) > self.max_log_entries:
                        self.log_entries = self.log_entries[-self.max_log_entries:]
                    
                    # Log minute-by-minute summary
                    self._log_minute_summary()
                    
                time.sleep(0.1)  # Small delay to prevent high CPU usage
                
            except Exception as e:
                self.logger.error(f"Error in log worker: {e}")
    
    def _log_minute_summary(self):
        """Log a summary every minute"""
        current_minute = datetime.now().strftime('%Y-%m-%d %H:%M')
        
        # Count activities in the current minute
        minute_activities = [
            entry for entry in self.log_entries
            if entry['minute_mark'] == current_minute
        ]
        
        if minute_activities:
            categories = {}
            for activity in minute_activities:
                category = activity['category']
                categories[category] = categories.get(category, 0) + 1
            
            summary = {
                'minute': current_minute,
                'total_activities': len(minute_activities),
                'categories': categories,
                'latest_activities': [
                    f"{act['category']}: {act['action']}" 
                    for act in minute_activities[-3:]  # Last 3 activities
                ]
            }
            
            self.logger.info(f"=== MINUTE SUMMARY {current_minute} === {json.dumps(summary)}")
    
    def get_recent_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent log entries"""
        return self.log_entries[-limit:] if self.log_entries else []
    
    def get_logs_by_category(self, category: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get logs filtered by category"""
        filtered_logs = [
            entry for entry in self.log_entries
            if entry['category'].upper() == category.upper()
        ]
        return filtered_logs[-limit:] if filtered_logs else []
    
    def export_logs_json(self, filepath: str):
        """Export all logs to JSON file"""
        try:
            with open(filepath, 'w') as f:
                json.dump(self.log_entries, f, indent=2, default=str)
            self.log_activity('SYSTEM', f'Logs exported to {filepath}', {
                'entries_count': len(self.log_entries),
                'filepath': filepath
            })
        except Exception as e:
            self.log_activity('SYSTEM', f'Failed to export logs: {str(e)}', {
                'error': str(e),
                'filepath': filepath
            })

# Global activity logger instance
activity_logger = ActivityLogger()

def get_activity_logger():
    """Get the global activity logger instance"""
    return activity_logger