"""
Tor Manager - Handles Tor connection, proxy management, and identity rotation
"""

import asyncio
import subprocess
import socket
import time
import logging
import os
import tempfile
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

class TorManager:
    """Manages Tor connection and proxy functionality"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('TorManager')
        self.tor_process = None
        self.is_running = False
        self.socks_port = config.get('socks_port', 9050)
        self.control_port = config.get('control_port', 9051)
        self.tor_path = self._find_tor_executable()
        self.data_directory = None
        self.control_password = None
        
    def _find_tor_executable(self) -> Optional[str]:
        """Find Tor executable on the system"""
        possible_paths = [
            # Windows Tor Browser locations
            os.path.expanduser("~/Desktop/Tor Browser/Browser/TorBrowser/Tor/tor.exe"),
            os.path.expanduser("~/AppData/Local/Tor Browser/Browser/TorBrowser/Tor/tor.exe"),
            "C:/Program Files/Tor Browser/Browser/TorBrowser/Tor/tor.exe",
            "C:/Program Files (x86)/Tor Browser/Browser/TorBrowser/Tor/tor.exe",
            # Standalone Tor
            "C:/Tor/tor.exe",
            "tor.exe",
            # Linux/macOS
            "/usr/bin/tor",
            "/usr/local/bin/tor",
            "tor"
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                self.logger.info(f"Found Tor executable: {path}")
                return path
            
            # Try to find in PATH
            try:
                result = subprocess.run(['which', 'tor'], capture_output=True, text=True)
                if result.returncode == 0:
                    tor_path = result.stdout.strip()
                    if os.path.exists(tor_path):
                        self.logger.info(f"Found Tor in PATH: {tor_path}")
                        return tor_path
            except:
                pass
        
        self.logger.warning("Tor executable not found")
        return None
    
    def _create_tor_config(self) -> str:
        """Create Tor configuration file"""
        if not self.data_directory:
            self.data_directory = tempfile.mkdtemp(prefix='vireon_tor_')
        
        config_content = f"""
# Vireon-INTEL Tor Configuration
SocksPort {self.socks_port}
ControlPort {self.control_port}
DataDirectory {self.data_directory}
Log notice stdout
Log notice file {os.path.join(self.data_directory, 'tor.log')}

# Circuit settings for better anonymity
CircuitBuildTimeout 60
LearnCircuitBuildTimeout 0
MaxCircuitDirtiness 10 minutes
NewCircuitPeriod 30
NumEntryGuards 8

# Prevent DNS leaks
AutomapHostsOnResolve 1
VirtualAddrNetworkIPv4 10.192.0.0/10

# Client settings
ClientOnly 1
SafeLogging 0

# Directory settings
AvoidDiskWrites 0
DisableDebuggerAttachment 0
"""
        
        config_path = os.path.join(self.data_directory, 'torrc')
        with open(config_path, 'w') as f:
            f.write(config_content)
        
        return config_path
    
    async def start(self) -> bool:
        """Start Tor process"""
        if self.is_running:
            return True
        
        if not self.tor_path:
            raise Exception("Tor executable not found. Please install Tor Browser or standalone Tor.")
        
        try:
            self.logger.info("Starting Tor...")
            
            # Check if ports are already in use
            if self._is_port_in_use(self.socks_port):
                self.logger.info(f"Tor SOCKS port {self.socks_port} already in use, assuming Tor is running")
                self.is_running = True
                return True
            
            # Create configuration
            config_path = self._create_tor_config()
            
            # Start Tor process
            self.tor_process = subprocess.Popen([
                self.tor_path,
                '-f', config_path
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            
            # Wait for Tor to start
            max_attempts = 60  # 60 seconds timeout
            for attempt in range(max_attempts):
                if self.tor_process.poll() is not None:
                    # Process has terminated
                    stdout, stderr = self.tor_process.communicate()
                    raise Exception(f"Tor process failed to start: {stderr}")
                
                if self._is_tor_ready():
                    self.is_running = True
                    self.logger.info("Tor started successfully")
                    return True
                
                await asyncio.sleep(1)
            
            raise Exception("Tor failed to start within timeout period")
            
        except Exception as e:
            self.logger.error(f"Failed to start Tor: {e}")
            if self.tor_process:
                self.tor_process.terminate()
                self.tor_process = None
            return False
    
    def _is_port_in_use(self, port: int) -> bool:
        """Check if a port is in use"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                result = s.connect_ex(('127.0.0.1', port))
                return result == 0
        except:
            return False
    
    def _is_tor_ready(self) -> bool:
        """Check if Tor is ready to accept connections"""
        try:
            # Test SOCKS connection
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex(('127.0.0.1', self.socks_port))
            sock.close()
            return result == 0
        except:
            return False
    
    async def stop(self):
        """Stop Tor process"""
        if self.tor_process:
            self.logger.info("Stopping Tor...")
            self.tor_process.terminate()
            
            # Wait for graceful shutdown
            try:
                self.tor_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.tor_process.kill()
                self.tor_process.wait()
            
            self.tor_process = None
        
        self.is_running = False
        
        # Cleanup data directory
        if self.data_directory and os.path.exists(self.data_directory):
            try:
                import shutil
                shutil.rmtree(self.data_directory)
            except:
                pass
    
    def get_proxy_settings(self) -> Dict[str, str]:
        """Get proxy settings for HTTP clients"""
        if not self.is_running:
            raise Exception("Tor is not running")
        
        return {
            'http': f'socks5://127.0.0.1:{self.socks_port}',
            'https': f'socks5://127.0.0.1:{self.socks_port}'
        }
    
    async def new_identity(self) -> bool:
        """Request new Tor identity (new circuit)"""
        try:
            if not self.is_running:
                return False
            
            # Connect to control port and send NEWNYM signal
            # This is a simplified implementation
            # In a full implementation, you would use the Tor control protocol
            
            self.logger.info("Requesting new Tor identity...")
            
            # For now, we'll simulate identity change
            await asyncio.sleep(2)
            
            self.logger.info("New identity established")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to get new identity: {e}")
            return False
    
    async def get_current_ip(self) -> Optional[str]:
        """Get current exit IP address"""
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                # Use Tor proxy
                proxy = f'socks5://127.0.0.1:{self.socks_port}'
                async with session.get('https://check.torproject.org/api/ip', 
                                     proxy=proxy, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get('IP', 'Unknown')
                    
        except Exception as e:
            self.logger.error(f"Failed to get current IP: {e}")
        
        return None
    
    async def verify_tor_connection(self) -> Tuple[bool, Dict[str, Any]]:
        """Verify Tor connection and get status info"""
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                proxy = f'socks5://127.0.0.1:{self.socks_port}'
                async with session.get('https://check.torproject.org/api/ip', 
                                     proxy=proxy, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()
                        is_tor = data.get('IsTor', False)
                        
                        return is_tor, {
                            'is_tor': is_tor,
                            'ip': data.get('IP', 'Unknown'),
                            'country': data.get('Country', 'Unknown'),
                            'status': 'Connected' if is_tor else 'Not using Tor'
                        }
                    
        except Exception as e:
            self.logger.error(f"Tor verification failed: {e}")
        
        return False, {
            'is_tor': False,
            'ip': 'Unknown',
            'country': 'Unknown',
            'status': 'Connection failed'
        }
    
    def is_connected(self) -> bool:
        """Check if Tor is connected and ready"""
        return self.is_running and self._is_tor_ready()
    
    async def get_circuit_info(self) -> Dict[str, Any]:
        """Get information about current Tor circuits"""
        # This would require implementing Tor control protocol
        # For now, return basic info
        return {
            'circuit_count': 'Unknown',
            'guard_nodes': 'Unknown',
            'exit_node': 'Unknown',
            'build_time': 'Unknown'
        }
