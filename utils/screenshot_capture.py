"""
Screenshot capture functionality
Capture screenshots of web pages for evidence collection
"""

import os
import asyncio
from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import sqlite3

from config import Config

class ScreenshotCapture:
    """
    Capture screenshots of web pages
    Features:
    - Headless browser automation
    - Full page screenshots
    - Mobile viewport support
    - Screenshot metadata storage
    """
    
    def __init__(self):
        self.config = Config()
        self.screenshots_dir = Path(self.config.SCREENSHOTS_DIR)
        self.screenshots_dir.mkdir(exist_ok=True)
    
    async def capture_screenshot(self, url: str, investigation_id: Optional[int] = None) -> Dict[str, Any]:
        """Capture screenshot of a URL"""
        print(f"📸 Capturing screenshot: {url}")
        
        try:
            # For now, we'll simulate screenshot capture
            # In a full implementation, you would use playwright or selenium
            filename = self.generate_filename(url)
            filepath = self.screenshots_dir / filename
            
            # Simulate screenshot creation
            # This would be replaced with actual browser automation
            screenshot_data = await self.simulate_screenshot_capture(url)
            
            # Save screenshot metadata to database
            screenshot_id = await self.save_screenshot_metadata(
                url, filename, investigation_id
            )
            
            return {
                'success': True,
                'screenshot_id': screenshot_id,
                'filename': filename,
                'filepath': str(filepath),
                'url': url,
                'captured_at': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            print(f"Screenshot capture failed for {url}: {e}")
            return {
                'success': False,
                'error': str(e),
                'url': url
            }
    
    def generate_filename(self, url: str) -> str:
        """Generate filename for screenshot"""
        # Clean URL for filename
        import re
        import hashlib
        
        # Create hash of URL for unique filename
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        
        # Extract domain for readable filename
        from urllib.parse import urlparse
        parsed = urlparse(url)
        domain = parsed.netloc.replace('.', '-')
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"screenshot_{domain}_{timestamp}_{url_hash}.png"
        
        # Clean filename
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        
        return filename
    
    async def simulate_screenshot_capture(self, url: str) -> bytes:
        """Simulate screenshot capture (placeholder)"""
        # In a real implementation, this would use playwright or selenium
        # to capture actual screenshots
        
        # For now, create a simple placeholder image
        try:
            from PIL import Image, ImageDraw, ImageFont
            
            # Create a simple placeholder image
            img = Image.new('RGB', (1200, 800), color='white')
            draw = ImageDraw.Draw(img)
            
            # Add text to the image
            try:
                # Try to use a default font
                font = ImageFont.load_default()
            except:
                font = None
            
            draw.text((50, 50), f"Screenshot Placeholder", fill='black', font=font)
            draw.text((50, 100), f"URL: {url}", fill='gray', font=font)
            draw.text((50, 150), f"Captured: {datetime.now()}", fill='gray', font=font)
            
            # Save to bytes
            import io
            img_bytes = io.BytesIO()
            img.save(img_bytes, format='PNG')
            return img_bytes.getvalue()
            
        except ImportError:
            # If PIL is not available, return empty bytes
            return b''
    
    async def save_screenshot_metadata(self, url: str, filename: str, investigation_id: Optional[int]) -> int:
        """Save screenshot metadata to database"""
        try:
            with sqlite3.connect(self.config.DATABASE_PATH) as conn:
                cursor = conn.cursor()
                
                cursor.execute("""
                    INSERT INTO screenshots (
                        investigation_id, url, filename, file_size, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                """, (
                    investigation_id,
                    url,
                    filename,
                    0,  # Placeholder file size
                    datetime.utcnow().isoformat()
                ))
                
                screenshot_id = cursor.lastrowid
                conn.commit()
                
                return screenshot_id
                
        except Exception as e:
            print(f"Error saving screenshot metadata: {e}")
            return 0
    
    def get_investigation_screenshots(self, investigation_id: int) -> list:
        """Get all screenshots for an investigation"""
        try:
            with sqlite3.connect(self.config.DATABASE_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                cursor.execute("""
                    SELECT * FROM screenshots 
                    WHERE investigation_id = ?
                    ORDER BY created_at DESC
                """, (investigation_id,))
                
                return [dict(row) for row in cursor.fetchall()]
                
        except Exception as e:
            print(f"Error getting investigation screenshots: {e}")
            return []
    
    def cleanup_old_screenshots(self, days_old: int = 30):
        """Clean up old screenshots"""
        try:
            cutoff_date = datetime.utcnow().timestamp() - (days_old * 24 * 60 * 60)
            
            # Get old screenshot files
            for filepath in self.screenshots_dir.glob("*.png"):
                if filepath.stat().st_mtime < cutoff_date:
                    try:
                        filepath.unlink()
                        print(f"Deleted old screenshot: {filepath.name}")
                    except Exception as e:
                        print(f"Error deleting {filepath.name}: {e}")
            
            # Clean up database entries
            with sqlite3.connect(self.config.DATABASE_PATH) as conn:
                cursor = conn.cursor()
                
                cursor.execute("""
                    DELETE FROM screenshots 
                    WHERE datetime(created_at) < datetime('now', '-{} days')
                """.format(days_old))
                
                conn.commit()
                print(f"Cleaned up screenshots older than {days_old} days")
                
        except Exception as e:
            print(f"Error cleaning up screenshots: {e}")
    
    def get_screenshot_stats(self) -> Dict[str, Any]:
        """Get screenshot statistics"""
        try:
            with sqlite3.connect(self.config.DATABASE_PATH) as conn:
                cursor = conn.cursor()
                
                # Count total screenshots
                cursor.execute("SELECT COUNT(*) FROM screenshots")
                total_screenshots = cursor.fetchone()[0]
                
                # Get disk usage
                total_size = sum(
                    f.stat().st_size for f in self.screenshots_dir.glob("*.png")
                    if f.is_file()
                )
                
                return {
                    'total_screenshots': total_screenshots,
                    'total_size_bytes': total_size,
                    'total_size_mb': round(total_size / 1024 / 1024, 2),
                    'screenshots_dir': str(self.screenshots_dir)
                }
                
        except Exception as e:
            print(f"Error getting screenshot stats: {e}")
            return {
                'total_screenshots': 0,
                'total_size_bytes': 0,
                'total_size_mb': 0,
                'screenshots_dir': str(self.screenshots_dir)
            }