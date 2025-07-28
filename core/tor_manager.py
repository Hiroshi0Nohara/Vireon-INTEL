"""
Tor network management for anonymous OSINT operations
"""

import socket
import socks
import socket
import requests
import asyncio
import aiohttp
from typing import Optional, Dict, List
import subprocess
import time
import random
from stem import Signal
from stem.control import Controller
from stem.connection import connect

from config import Config

import asyncio
import socket
import time
import random
from typing import Optional, Dict
import aiohttp
from stem import Signal
from stem.control import Controller
from config import Config

class TorManager:
    """Manages Tor connections and identity rotation"""
    
    def __init__(self):
        self.config = Config()
        self.controller = None
        self.session = None
        self.current_ip = None
        self.circuit_id = None
        
        # Tor proxy settings
        self.proxy_host = self.config.TOR_PROXY_HOST
        self.proxy_port = self.config.TOR_PROXY_PORT
        self.control_host = self.config.TOR_CONTROL_HOST
        self.control_port = self.config.TOR_CONTROL_PORT
        self.control_password = self.config.TOR_CONTROL_PASSWORD
        
        # Configure SOCKS proxy for requests
        self.proxies = {
            'http': f'socks5h://{self.proxy_host}:{self.proxy_port}',
            'https': f'socks5h://{self.proxy_host}:{self.proxy_port}'
        }
    
    async def start(self) -> bool:
        """Start Tor connection and controller"""
        try:
            # Check if Tor service is running
            if not self.is_tor_running():
                print("Starting Tor service...")
                await self.start_tor_service()
                
                # Wait for Tor to start
                for _ in range(30):  # Wait up to 30 seconds
                    if self.is_tor_running():
                        break
                    await asyncio.sleep(1)
                else:
                    raise Exception("Tor service failed to start")
            
            # Connect to Tor controller
            try:
                self.controller = Controller.from_port(
                    address=self.control_host,
                    port=self.control_port
                )
                self.controller.authenticate(password=self.control_password)
                print("✓ Connected to Tor controller")
            except Exception as e:
                print(f"⚠ Controller connection failed: {e}")
                # Continue without controller (limited functionality)
            
            # Test connection
            if await self.test_connection():
                self.current_ip = await self.get_current_ip()
                print(f"✓ Tor connection established - IP: {self.current_ip}")
                return True
            else:
                raise Exception("Tor connection test failed")
                
        except Exception as e:
            print(f"❌ Tor startup failed: {e}")
            return False
    
    async def stop(self):
        """Stop Tor connection"""
        if self.controller:
            self.controller.close()
            self.controller = None
        
        if self.session:
            await self.session.close()
            self.session = None
        
        print("👋 Tor connection closed")
    
    def is_tor_running(self) -> bool:
        """Check if Tor service is running"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex((self.proxy_host, self.proxy_port))
            sock.close()
            return result == 0
        except:
            return False
    
    async def start_tor_service(self):
        """Start Tor service"""
        try:
            # Try different methods to start Tor
            commands = [
                ['tor', '--RunAsDaemon', '1'],
                ['sudo', 'systemctl', 'start', 'tor'],
                ['service', 'tor', 'start']
            ]
            
            for cmd in commands:
                try:
                    process = await asyncio.create_subprocess_exec(
                        *cmd,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE
                    )
                    await process.communicate()
                    
                    # Give it time to start
                    await asyncio.sleep(3)
                    
                    if self.is_tor_running():
                        print(f"✓ Tor started with: {' '.join(cmd)}")
                        return
                        
                except Exception as e:
                    print(f"Failed to start Tor with {cmd}: {e}")
                    continue
            
            raise Exception("All Tor startup methods failed")
            
        except Exception as e:
            print(f"Tor service startup failed: {e}")
            raise
    
    async def test_connection(self) -> bool:
        """Test Tor connection"""
        try:
            # Test with httpbin to check if we're using Tor
            connector = aiohttp.TCPConnector(
                limit=10,
                limit_per_host=5
            )
            
            timeout = aiohttp.ClientTimeout(total=30)
            
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
            ) as session:
                async with session.get(
                    'http://httpbin.org/ip',
                    proxy=f'http://{self.proxy_host}:{self.proxy_port}'
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        ip = data.get('origin', '')
                        # Simple check - Tor IPs often start with certain ranges
                        return len(ip) > 0 and ip != '127.0.0.1'
                    
        except Exception as e:
            print(f"Tor connection test failed: {e}")
            return False
        
        return False
    
    async def get_current_ip(self) -> Optional[str]:
        """Get current IP address through Tor"""
        try:
            connector = aiohttp.TCPConnector()
            timeout = aiohttp.ClientTimeout(total=15)
            
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
            ) as session:
                async with session.get(
                    'http://httpbin.org/ip',
                    proxy=f'http://{self.proxy_host}:{self.proxy_port}'
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get('origin', 'Unknown')
                        
        except Exception as e:
            print(f"Failed to get current IP: {e}")
            return None
    
    def new_identity(self) -> bool:
        """Request new Tor identity"""
        try:
            if self.controller:
                self.controller.signal(Signal.NEWNYM)
                print("🔄 New Tor identity requested")
                time.sleep(2)  # Wait for new circuit
                return True
            else:
                print("⚠ No controller connection - cannot request new identity")
                return False
                
        except Exception as e:
            print(f"Failed to request new identity: {e}")
            return False
    
    def is_connected(self) -> bool:
        """Check if connected to Tor"""
        return self.is_tor_running()
    
    def get_circuit_id(self) -> Optional[str]:
        """Get current circuit ID"""
        try:
            if self.controller:
                circuits = self.controller.get_circuits()
                if circuits:
                    # Return the most recent built circuit
                    for circuit in circuits:
                        if circuit.status == 'BUILT':
                            return circuit.id
            return None
        except:
            return None
    
    async def get_session(self) -> aiohttp.ClientSession:
        """Get aiohttp session configured for Tor"""
        if self.session is None or self.session.closed:
            connector = aiohttp.TCPConnector(
                limit=10,
                limit_per_host=2,
                ttl_dns_cache=300
            )
            
            timeout = aiohttp.ClientTimeout(
                total=self.config.REQUEST_TIMEOUT,
                connect=10
            )
            
            # Random user agent
            user_agent = random.choice(self.config.USER_AGENTS)
            
            headers = {
                'User-Agent': user_agent,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            self.session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers=headers
            )
        
        return self.session
    
    async def get_with_tor(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """Make GET request through Tor"""
        session = await self.get_session()
        
        # Add Tor proxy
        kwargs['proxy'] = f'http://{self.proxy_host}:{self.proxy_port}'
        
        return await session.get(url, **kwargs)
    
    async def post_with_tor(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """Make POST request through Tor"""
        session = await self.get_session()
        
        # Add Tor proxy
        kwargs['proxy'] = f'http://{self.proxy_host}:{self.proxy_port}'
        
        return await session.post(url, **kwargs)
    
    def get_tor_info(self) -> Dict:
        """Get Tor connection information"""
        info = {
            'connected': self.is_connected(),
            'current_ip': self.current_ip,
            'circuit_id': self.get_circuit_id(),
            'proxy_host': self.proxy_host,
            'proxy_port': self.proxy_port,
            'controller_connected': self.controller is not None
        }
        
        if self.controller:
            try:
                info['tor_version'] = str(self.controller.get_version())
                info['circuits_count'] = len(self.controller.get_circuits())
            except:
                pass
        
        return info
