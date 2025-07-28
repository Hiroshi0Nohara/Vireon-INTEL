using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Threading.Tasks;

namespace VireonIntel.Services
{
    public class TorService
    {
        private Process torProcess;
        private readonly int torPort = 9050;
        private readonly int controlPort = 9051;
        private bool isConnected = false;
        
        public class TorConnectionInfo
        {
            public string CircuitId { get; set; }
            public string ExitCountry { get; set; }
            public string ExitNode { get; set; }
            public string Status { get; set; }
        }
        
        public bool IsConnected()
        {
            return isConnected && IsTorPortOpen();
        }
        
        private bool IsTorPortOpen()
        {
            try
            {
                using (var tcpClient = new System.Net.Sockets.TcpClient())
                {
                    var result = tcpClient.BeginConnect("127.0.0.1", torPort, null, null);
                    var success = result.AsyncWaitHandle.WaitOne(TimeSpan.FromSeconds(3));
                    return success && tcpClient.Connected;
                }
            }
            catch
            {
                return false;
            }
        }
        
        public async Task<bool> StartTor()
        {
            try
            {
                if (IsConnected())
                    return true;
                
                // Try to find Tor executable
                string torPath = FindTorExecutable();
                if (string.IsNullOrEmpty(torPath))
                {
                    throw new FileNotFoundException("Tor executable not found. Please install Tor Browser or standalone Tor.");
                }
                
                // Create Tor configuration
                string configPath = CreateTorConfig();
                
                ProcessStartInfo startInfo = new ProcessStartInfo
                {
                    FileName = torPath,
                    Arguments = $"-f \"{configPath}\"",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };
                
                torProcess = Process.Start(startInfo);
                
                // Wait for Tor to start
                for (int i = 0; i < 30; i++)
                {
                    await Task.Delay(1000);
                    if (IsTorPortOpen())
                    {
                        isConnected = true;
                        return true;
                    }
                }
                
                return false;
            }
            catch (Exception ex)
            {
                throw new Exception($"Failed to start Tor: {ex.Message}");
            }
        }
        
        private string FindTorExecutable()
        {
            // Common Tor Browser locations
            var torPaths = new[]
            {
                @"C:\Users\{0}\Desktop\Tor Browser\Browser\TorBrowser\Tor\tor.exe",
                @"C:\Program Files\Tor Browser\Browser\TorBrowser\Tor\tor.exe",
                @"C:\Program Files (x86)\Tor Browser\Browser\TorBrowser\Tor\tor.exe",
                @"tor.exe", // In PATH
                @"C:\Tor\tor.exe"
            };
            
            string username = Environment.UserName;
            
            foreach (var path in torPaths)
            {
                string fullPath = string.Format(path, username);
                if (File.Exists(fullPath))
                    return fullPath;
            }
            
            // Try to find in PATH
            try
            {
                var process = Process.Start(new ProcessStartInfo
                {
                    FileName = "where",
                    Arguments = "tor.exe",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    CreateNoWindow = true
                });
                
                if (process != null)
                {
                    string output = process.StandardOutput.ReadToEnd();
                    process.WaitForExit();
                    
                    if (process.ExitCode == 0 && !string.IsNullOrWhiteSpace(output))
                    {
                        return output.Trim().Split('\n')[0];
                    }
                }
            }
            catch { }
            
            return null;
        }
        
        private string CreateTorConfig()
        {
            string configDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                                          "VireonIntel", "Config");
            Directory.CreateDirectory(configDir);
            
            string configPath = Path.Combine(configDir, "torrc");
            
            string config = $@"
SocksPort {torPort}
ControlPort {controlPort}
DataDirectory {Path.Combine(configDir, "tor-data")}
Log notice stdout
CircuitBuildTimeout 10
LearnCircuitBuildTimeout 0
MaxCircuitDirtiness 10 minutes
NewCircuitPeriod 30
NumEntryGuards 8
";
            
            File.WriteAllText(configPath, config);
            return configPath;
        }
        
        public void StopTor()
        {
            try
            {
                if (torProcess != null && !torProcess.HasExited)
                {
                    torProcess.Kill();
                    torProcess.WaitForExit(5000);
                }
                isConnected = false;
            }
            catch { }
        }
        
        public async Task<TorConnectionInfo> GetConnectionInfo()
        {
            if (!IsConnected())
                return new TorConnectionInfo { Status = "Disconnected" };
            
            try
            {
                // This is a simplified implementation
                // In a real implementation, you would connect to Tor's control port
                return new TorConnectionInfo
                {
                    CircuitId = "Unknown",
                    ExitCountry = "Unknown",
                    ExitNode = "Unknown",
                    Status = "Connected"
                };
            }
            catch
            {
                return new TorConnectionInfo { Status = "Error" };
            }
        }
        
        public WebProxy GetTorProxy()
        {
            if (!IsConnected())
                throw new InvalidOperationException("Tor is not connected");
                
            return new WebProxy($"127.0.0.1:{torPort}");
        }
        
        public async Task<bool> TestConnection()
        {
            try
            {
                if (!IsConnected())
                    return false;
                
                // Test by making a request through Tor
                var request = WebRequest.Create("https://check.torproject.org/api/ip");
                request.Proxy = GetTorProxy();
                request.Timeout = 10000;
                
                using (var response = await request.GetResponseAsync())
                using (var stream = response.GetResponseStream())
                using (var reader = new StreamReader(stream))
                {
                    string result = await reader.ReadToEndAsync();
                    return result.Contains("\"IsTor\":true");
                }
            }
            catch
            {
                return false;
            }
        }
        
        public async Task NewCircuit()
        {
            try
            {
                // This would send NEWNYM signal to Tor control port
                // Simplified implementation for now
                await Task.Delay(100);
            }
            catch (Exception ex)
            {
                throw new Exception($"Failed to create new circuit: {ex.Message}");
            }
        }
    }
}
