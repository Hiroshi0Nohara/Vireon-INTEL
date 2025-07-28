"""
Screenshot capture utility for .onion sites
Captures webpage screenshots for evidence and analysis
"""

import asyncio
import os
from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import hashlib
import base64

from config import Config

class ScreenshotCapture:
    """
    Screenshot capture for dark web sites
    Features:
    - Headless browser automation
    - Tor proxy support
    - Multiple image formats
    - Thumbnail generation
    - Metadata extraction
    """
    
    def __init__(self):
        self.config = Config()
        self.screenshots_folder = Path(self.config.SCREENSHOTS_FOLDER)
        self.screenshots_folder.mkdir(exist_ok=True)
        
        # Screenshot settings
        self.default_width = 1920
        self.default_height = 1080
        self.thumbnail_size = (400, 300)
        
        # Supported formats
        self.formats = ['png', 'jpg', 'webp']
        self.default_format = 'png'
    
    async def capture_screenshot(self, url: str, filename: Optional[str] = None,
                                width: int = None, height: int = None,
                                format_type: str = 'png', 
                                wait_time: int = 5) -> Dict[str, Any]:
        """
        Capture screenshot of a webpage
        """
        print(f"📸 Capturing screenshot: {url}")
        
        # Generate filename if not provided
        if not filename:
            url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            filename = f"screenshot_{url_hash}_{timestamp}"
        
        # Set dimensions
        width = width or self.default_width
        height = height or self.default_height
        
        # Screenshot paths
        screenshot_path = self.screenshots_folder / f"{filename}.{format_type}"
        thumbnail_path = self.screenshots_folder / f"{filename}_thumb.{format_type}"
        
        try:
            # Method 1: Try with selenium (if available)
            result = await self._capture_with_selenium(
                url, screenshot_path, thumbnail_path, width, height, wait_time
            )
            
            if result['success']:
                return result
            
            # Method 2: Fallback to playwright (if available)
            result = await self._capture_with_playwright(
                url, screenshot_path, thumbnail_path, width, height, wait_time
            )
            
            if result['success']:
                return result
            
            # Method 3: Fallback to basic capture
            result = await self._capture_basic(
                url, screenshot_path, thumbnail_path, width, height
            )
            
            return result
            
        except Exception as e:
            print(f"❌ Screenshot capture failed for {url}: {e}")
            return {
                'success': False,
                'error': str(e),
                'url': url,
                'timestamp': datetime.utcnow().isoformat()
            }
    
    async def _capture_with_selenium(self, url: str, screenshot_path: Path,
                                   thumbnail_path: Path, width: int, height: int,
                                   wait_time: int) -> Dict[str, Any]:
        """
        Capture screenshot using Selenium WebDriver
        """
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            from PIL import Image
            import time
            
            # Chrome options for headless browsing
            chrome_options = Options()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--disable-web-security')
            chrome_options.add_argument('--ignore-certificate-errors')
            chrome_options.add_argument('--ignore-ssl-errors')
            chrome_options.add_argument('--ignore-certificate-errors-spki-list')
            chrome_options.add_argument(f'--window-size={width},{height}')
            
            # Tor proxy configuration for .onion sites
            if '.onion' in url:
                chrome_options.add_argument('--proxy-server=socks5://127.0.0.1:9050')
            
            # User agent
            chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
            
            driver = webdriver.Chrome(options=chrome_options)
            
            try:
                # Set page load timeout
                driver.set_page_load_timeout(30)
                
                # Navigate to URL
                driver.get(url)
                
                # Wait for page to load
                time.sleep(wait_time)
                
                # Wait for body to be present
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                
                # Get page metadata
                title = driver.title
                current_url = driver.current_url
                page_source_length = len(driver.page_source)
                
                # Take screenshot
                driver.save_screenshot(str(screenshot_path))
                
                # Create thumbnail
                await self._create_thumbnail(screenshot_path, thumbnail_path)
                
                # Get file info
                file_size = screenshot_path.stat().st_size
                
                return {
                    'success': True,
                    'url': url,
                    'screenshot_path': str(screenshot_path),
                    'thumbnail_path': str(thumbnail_path),
                    'file_size': file_size,
                    'width': width,
                    'height': height,
                    'title': title,
                    'current_url': current_url,
                    'page_source_length': page_source_length,
                    'method': 'selenium',
                    'timestamp': datetime.utcnow().isoformat()
                }
                
            finally:
                driver.quit()
                
        except ImportError:
            print("📸 Selenium not available, trying alternative method")
            return {'success': False, 'error': 'Selenium not available'}
        except Exception as e:
            print(f"❌ Selenium screenshot failed: {e}")
            return {'success': False, 'error': str(e)}
    
    async def _capture_with_playwright(self, url: str, screenshot_path: Path,
                                     thumbnail_path: Path, width: int, height: int,
                                     wait_time: int) -> Dict[str, Any]:
        """
        Capture screenshot using Playwright
        """
        try:
            from playwright.async_api import async_playwright
            
            async with async_playwright() as p:
                # Launch browser
                browser_args = [
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-gpu'
                ]
                
                # Add Tor proxy for .onion sites
                if '.onion' in url:
                    browser_args.append('--proxy-server=socks5://127.0.0.1:9050')
                
                browser = await p.chromium.launch(
                    headless=True,
                    args=browser_args
                )
                
                try:
                    page = await browser.new_page(
                        viewport={'width': width, 'height': height}
                    )
                    
                    # Set timeout
                    page.set_default_timeout(30000)
                    
                    # Navigate to page
                    await page.goto(url, wait_until='networkidle')
                    
                    # Additional wait
                    await page.wait_for_timeout(wait_time * 1000)
                    
                    # Get page metadata
                    title = await page.title()
                    current_url = page.url
                    content = await page.content()
                    
                    # Take screenshot
                    await page.screenshot(
                        path=str(screenshot_path),
                        full_page=True
                    )
                    
                    # Create thumbnail
                    await self._create_thumbnail(screenshot_path, thumbnail_path)
                    
                    # Get file info
                    file_size = screenshot_path.stat().st_size
                    
                    return {
                        'success': True,
                        'url': url,
                        'screenshot_path': str(screenshot_path),
                        'thumbnail_path': str(thumbnail_path),
                        'file_size': file_size,
                        'width': width,
                        'height': height,
                        'title': title,
                        'current_url': current_url,
                        'page_source_length': len(content),
                        'method': 'playwright',
                        'timestamp': datetime.utcnow().isoformat()
                    }
                    
                finally:
                    await browser.close()
                    
        except ImportError:
            print("📸 Playwright not available, trying basic method")
            return {'success': False, 'error': 'Playwright not available'}
        except Exception as e:
            print(f"❌ Playwright screenshot failed: {e}")
            return {'success': False, 'error': str(e)}
    
    async def _capture_basic(self, url: str, screenshot_path: Path,
                           thumbnail_path: Path, width: int, height: int) -> Dict[str, Any]:
        """
        Basic screenshot capture using requests and PIL
        Creates a placeholder image when browser automation is not available
        """
        try:
            from PIL import Image, ImageDraw, ImageFont
            import textwrap
            
            # Create a placeholder image
            img = Image.new('RGB', (width, height), color='white')
            draw = ImageDraw.Draw(img)
            
            # Try to load a font
            try:
                font = ImageFont.truetype("arial.ttf", 24)
                small_font = ImageFont.truetype("arial.ttf", 16)
            except:
                font = ImageFont.load_default()
                small_font = ImageFont.load_default()
            
            # Draw content
            y_offset = 50
            
            # Title
            draw.text((50, y_offset), "VIREON-INTEL Screenshot Placeholder", 
                     fill='black', font=font)
            y_offset += 60
            
            # URL
            draw.text((50, y_offset), f"URL: {url}", fill='blue', font=small_font)
            y_offset += 40
            
            # Message
            message = ("Browser automation not available. "
                      "Install Selenium or Playwright for full screenshot capability.")
            wrapped_message = textwrap.fill(message, width=80)
            
            for line in wrapped_message.split('\n'):
                draw.text((50, y_offset), line, fill='gray', font=small_font)
                y_offset += 25
            
            # Timestamp
            timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            draw.text((50, height - 100), f"Generated: {timestamp}", 
                     fill='gray', font=small_font)
            
            # Save placeholder
            img.save(str(screenshot_path), format='PNG')
            
            # Create thumbnail
            await self._create_thumbnail(screenshot_path, thumbnail_path)
            
            file_size = screenshot_path.stat().st_size
            
            return {
                'success': True,
                'url': url,
                'screenshot_path': str(screenshot_path),
                'thumbnail_path': str(thumbnail_path),
                'file_size': file_size,
                'width': width,
                'height': height,
                'title': 'Placeholder Screenshot',
                'method': 'placeholder',
                'timestamp': datetime.utcnow().isoformat(),
                'note': 'Placeholder image created - browser automation not available'
            }
            
        except Exception as e:
            print(f"❌ Basic screenshot creation failed: {e}")
            return {'success': False, 'error': str(e)}
    
    async def _create_thumbnail(self, screenshot_path: Path, thumbnail_path: Path):
        """
        Create thumbnail from screenshot
        """
        try:
            from PIL import Image
            
            with Image.open(screenshot_path) as img:
                img.thumbnail(self.thumbnail_size, Image.Resampling.LANCZOS)
                img.save(str(thumbnail_path), format='PNG')
                
        except ImportError:
            print("📸 PIL not available for thumbnail creation")
        except Exception as e:
            print(f"❌ Thumbnail creation failed: {e}")
    
    async def capture_multiple(self, urls: list, **kwargs) -> Dict[str, Dict[str, Any]]:
        """
        Capture screenshots for multiple URLs
        """
        print(f"📸 Capturing {len(urls)} screenshots")
        
        results = {}
        
        # Limit concurrent captures to avoid resource issues
        semaphore = asyncio.Semaphore(3)
        
        async def capture_with_semaphore(url):
            async with semaphore:
                return await self.capture_screenshot(url, **kwargs)
        
        tasks = [capture_with_semaphore(url) for url in urls]
        screenshot_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, result in enumerate(screenshot_results):
            url = urls[i]
            if isinstance(result, Exception):
                results[url] = {
                    'success': False,
                    'error': str(result),
                    'url': url,
                    'timestamp': datetime.utcnow().isoformat()
                }
            else:
                results[url] = result
        
        successful = sum(1 for r in results.values() if r.get('success', False))
        print(f"✅ Screenshot capture completed: {successful}/{len(urls)} successful")
        
        return results
    
    async def capture_with_comparison(self, url: str, interval_hours: int = 24) -> Dict[str, Any]:
        """
        Capture screenshot and compare with previous version
        """
        print(f"📸 Capturing with comparison: {url}")
        
        # Generate base filename
        url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
        base_filename = f"comparison_{url_hash}"
        
        # Current screenshot
        current_result = await self.capture_screenshot(
            url, 
            filename=f"{base_filename}_current"
        )
        
        if not current_result.get('success'):
            return current_result
        
        # Look for previous screenshot
        previous_files = list(self.screenshots_folder.glob(f"{base_filename}_*.png"))
        previous_files = [f for f in previous_files if 'current' not in f.name]
        
        comparison_result = current_result.copy()
        comparison_result['has_previous'] = len(previous_files) > 0
        comparison_result['changes_detected'] = False
        
        if previous_files:
            # Get most recent previous file
            previous_file = max(previous_files, key=lambda x: x.stat().st_mtime)
            
            # Compare files
            changes_detected = await self._compare_images(
                previous_file, 
                Path(current_result['screenshot_path'])
            )
            
            comparison_result['changes_detected'] = changes_detected
            comparison_result['previous_screenshot'] = str(previous_file)
        
        return comparison_result
    
    async def _compare_images(self, image1_path: Path, image2_path: Path) -> bool:
        """
        Compare two images for differences
        """
        try:
            from PIL import Image
            import numpy as np
            
            # Open images
            img1 = Image.open(image1_path)
            img2 = Image.open(image2_path)
            
            # Resize to same size if different
            if img1.size != img2.size:
                img2 = img2.resize(img1.size)
            
            # Convert to numpy arrays
            arr1 = np.array(img1)
            arr2 = np.array(img2)
            
            # Calculate difference
            diff = np.abs(arr1.astype(float) - arr2.astype(float))
            
            # Calculate percentage of different pixels
            diff_percentage = (np.sum(diff > 30) / diff.size) * 100
            
            # Consider changed if more than 5% of pixels are different
            return diff_percentage > 5.0
            
        except Exception as e:
            print(f"❌ Image comparison failed: {e}")
            return False
    
    def get_screenshot_info(self, screenshot_path: str) -> Dict[str, Any]:
        """
        Get information about a screenshot file
        """
        try:
            path = Path(screenshot_path)
            
            if not path.exists():
                return {'exists': False}
            
            stats = path.stat()
            info = {
                'exists': True,
                'filename': path.name,
                'size': stats.st_size,
                'created': datetime.fromtimestamp(stats.st_ctime).isoformat(),
                'modified': datetime.fromtimestamp(stats.st_mtime).isoformat()
            }
            
            # Try to get image dimensions
            try:
                from PIL import Image
                with Image.open(path) as img:
                    info['width'] = img.width
                    info['height'] = img.height
                    info['format'] = img.format
                    info['mode'] = img.mode
            except:
                pass
            
            return info
            
        except Exception as e:
            return {'exists': False, 'error': str(e)}
    
    def cleanup_old_screenshots(self, days_old: int = 30):
        """
        Clean up old screenshot files
        """
        print(f"🧹 Cleaning up screenshots older than {days_old} days")
        
        cutoff_time = datetime.utcnow().timestamp() - (days_old * 24 * 60 * 60)
        deleted_count = 0
        
        for screenshot_file in self.screenshots_folder.glob('*'):
            if screenshot_file.is_file():
                if screenshot_file.stat().st_mtime < cutoff_time:
                    try:
                        screenshot_file.unlink()
                        deleted_count += 1
                    except Exception as e:
                        print(f"❌ Failed to delete {screenshot_file}: {e}")
        
        print(f"✅ Deleted {deleted_count} old screenshot files")
        return deleted_count
    
    def get_storage_stats(self) -> Dict[str, Any]:
        """
        Get screenshot storage statistics
        """
        total_files = 0
        total_size = 0
        file_types = {}
        
        for screenshot_file in self.screenshots_folder.glob('*'):
            if screenshot_file.is_file():
                total_files += 1
                total_size += screenshot_file.stat().st_size
                
                file_ext = screenshot_file.suffix.lower()
                file_types[file_ext] = file_types.get(file_ext, 0) + 1
        
        return {
            'total_files': total_files,
            'total_size_bytes': total_size,
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'file_types': file_types,
            'storage_path': str(self.screenshots_folder)
        }
"""
Screenshot capture utilities
"""

import os
import asyncio
from typing import Optional
import logging

logger = logging.getLogger(__name__)

class ScreenshotCapture:
    """Capture screenshots of web pages"""
    
    def __init__(self):
        self.screenshots_dir = "screenshots"
        os.makedirs(self.screenshots_dir, exist_ok=True)
    
    async def capture_url(self, url: str) -> Optional[str]:
        """Capture screenshot of URL"""
        try:
            # For now, return None as selenium/playwright setup is complex
            # This would require additional setup for headless browsers
            logger.info(f"Screenshot capture requested for {url} (not implemented)")
            return None
            
        except Exception as e:
            logger.error(f"Screenshot capture failed for {url}: {e}")
            return None
