using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using VireonIntel.Models;
using System.Diagnostics;
using System.IO;
using System.Net.Http;

namespace VireonIntel.Services
{
    public class CrawlerService
    {
        private readonly TorService torService;
        private CancellationTokenSource cancellationTokenSource;
        private bool isRunning = false;
        
        public CrawlerService()
        {
            torService = new TorService();
        }
        
        public async Task<List<CrawlResult>> CrawlTarget(OsintTarget target)
        {
            var results = new List<CrawlResult>();
            cancellationTokenSource = new CancellationTokenSource();
            isRunning = true;
            
            try
            {
                // Ensure Tor is connected
                if (!torService.IsConnected())
                {
                    await torService.StartTor();
                }
                
                // Start Python crawler engine
                results = await StartPythonCrawler(target);
                
                return results;
            }
            catch (OperationCanceledException)
            {
                // Operation was cancelled
                return results;
            }
            finally
            {
                isRunning = false;
            }
        }
        
        private async Task<List<CrawlResult>> StartPythonCrawler(OsintTarget target)
        {
            var results = new List<CrawlResult>();
            
            try
            {
                // Prepare arguments for Python script
                var arguments = new List<string>
                {
                    "Core/VireonEngine.py",
                    "--target", target.Url,
                    "--search-type", target.SearchType,
                    "--max-depth", target.MaxDepth.ToString(),
                    "--max-pages", target.MaxPages.ToString()
                };
                
                if (target.ExtractEmails)
                    arguments.Add("--extract-emails");
                
                if (target.TakeScreenshots)
                    arguments.Add("--take-screenshots");
                
                if (!string.IsNullOrEmpty(target.Keywords))
                {
                    arguments.Add("--keywords");
                    arguments.Add(target.Keywords);
                }
                
                ProcessStartInfo startInfo = new ProcessStartInfo
                {
                    FileName = "python",
                    Arguments = string.Join(" ", arguments),
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };
                
                using (var process = Process.Start(startInfo))
                {
                    // Read output line by line
                    string line;
                    while ((line = await process.StandardOutput.ReadLineAsync()) != null)
                    {
                        if (cancellationTokenSource.Token.IsCancellationRequested)
                        {
                            process.Kill();
                            break;
                        }
                        
                        // Parse JSON output from Python script
                        var result = ParseCrawlResult(line);
                        if (result != null)
                        {
                            results.Add(result);
                        }
                    }
                    
                    await process.WaitForExitAsync();
                }
            }
            catch (Exception ex)
            {
                throw new Exception($"Python crawler failed: {ex.Message}");
            }
            
            return results;
        }
        
        private CrawlResult ParseCrawlResult(string jsonLine)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(jsonLine) || !jsonLine.StartsWith("{"))
                    return null;
                
                // Parse JSON from Python output
                var result = Newtonsoft.Json.JsonConvert.DeserializeObject<CrawlResult>(jsonLine);
                return result;
            }
            catch
            {
                return null;
            }
        }
        
        public void StopCrawling()
        {
            if (isRunning && cancellationTokenSource != null)
            {
                cancellationTokenSource.Cancel();
            }
        }
        
        public bool IsRunning()
        {
            return isRunning;
        }
        
        // Alternative HTTP-based crawler (fallback if Python fails)
        public async Task<List<CrawlResult>> HttpCrawlTarget(OsintTarget target)
        {
            var results = new List<CrawlResult>();
            
            try
            {
                using (var handler = new HttpClientHandler()
                {
                    Proxy = torService.GetTorProxy(),
                    UseProxy = true
                })
                using (var client = new HttpClient(handler))
                {
                    client.Timeout = TimeSpan.FromSeconds(30);
                    client.DefaultRequestHeaders.Add("User-Agent", 
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36");
                    
                    var response = await client.GetAsync(target.Url);
                    var content = await response.Content.ReadAsStringAsync();
                    
                    var result = new CrawlResult
                    {
                        Url = target.Url,
                        Content = content,
                        ResponseCode = (int)response.StatusCode,
                        Timestamp = DateTime.Now,
                        Source = "HttpCrawler"
                    };
                    
                    // Extract basic information
                    ExtractBasicInfo(result, content);
                    
                    results.Add(result);
                }
            }
            catch (Exception ex)
            {
                // Create error result
                var errorResult = new CrawlResult
                {
                    Url = target.Url,
                    Title = "Error",
                    Description = ex.Message,
                    ResponseCode = 0,
                    Timestamp = DateTime.Now,
                    Source = "HttpCrawler",
                    IsActive = false
                };
                
                results.Add(errorResult);
            }
            
            return results;
        }
        
        private void ExtractBasicInfo(CrawlResult result, string html)
        {
            try
            {
                // Extract title
                var titleMatch = System.Text.RegularExpressions.Regex.Match(html, @"<title[^>]*>([^<]+)</title>", 
                    System.Text.RegularExpressions.RegexOptions.IgnoreCase);
                if (titleMatch.Success)
                {
                    result.Title = System.Net.WebUtility.HtmlDecode(titleMatch.Groups[1].Value.Trim());
                }
                
                // Extract meta description
                var descMatch = System.Text.RegularExpressions.Regex.Match(html, 
                    @"<meta[^>]*name=[""']description[""'][^>]*content=[""']([^""']+)[""'][^>]*>", 
                    System.Text.RegularExpressions.RegexOptions.IgnoreCase);
                if (descMatch.Success)
                {
                    result.Description = System.Net.WebUtility.HtmlDecode(descMatch.Groups[1].Value.Trim());
                }
                
                // Extract emails if enabled
                var emailMatches = System.Text.RegularExpressions.Regex.Matches(html, 
                    @"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b");
                foreach (System.Text.RegularExpressions.Match match in emailMatches)
                {
                    if (!result.Emails.Contains(match.Value))
                    {
                        result.Emails.Add(match.Value);
                    }
                }
                
                // Extract links
                var linkMatches = System.Text.RegularExpressions.Regex.Matches(html, 
                    @"href=[""']([^""']+)[""']", 
                    System.Text.RegularExpressions.RegexOptions.IgnoreCase);
                foreach (System.Text.RegularExpressions.Match match in linkMatches)
                {
                    string link = match.Groups[1].Value;
                    if (link.Contains(".onion") && !result.Links.Contains(link))
                    {
                        result.Links.Add(link);
                    }
                }
            }
            catch
            {
                // Ignore parsing errors
            }
        }
    }
}
