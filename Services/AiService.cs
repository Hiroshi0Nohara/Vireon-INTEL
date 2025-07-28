using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;
using VireonIntel.Models;
using Newtonsoft.Json;

namespace VireonIntel.Services
{
    public class AiService
    {
        private AiConfig config;
        private HttpClient httpClient;
        
        public AiService()
        {
            httpClient = new HttpClient();
            // Default configuration
            config = new AiConfig();
        }
        
        public void SetConfiguration(AiConfig newConfig)
        {
            config = newConfig;
            
            // Update HTTP client headers
            httpClient.DefaultRequestHeaders.Clear();
            httpClient.DefaultRequestHeaders.Add("Authorization", $"Bearer {config.ApiKey}");
            
            if (config.CustomHeaders != null)
            {
                foreach (var header in config.CustomHeaders)
                {
                    httpClient.DefaultRequestHeaders.Add(header.Key, header.Value);
                }
            }
        }
        
        public async Task<string> AnalyzeResults(List<CrawlResult> results)
        {
            try
            {
                if (results == null || results.Count == 0)
                    return "No data to analyze.";
                
                // Prepare analysis prompt
                var prompt = BuildAnalysisPrompt(results);
                
                // Make API call
                var response = await MakeApiCall(prompt);
                
                return response;
            }
            catch (Exception ex)
            {
                return $"AI analysis failed: {ex.Message}";
            }
        }
        
        private string BuildAnalysisPrompt(List<CrawlResult> results)
        {
            var sb = new StringBuilder();
            
            sb.AppendLine("Please analyze the following dark web OSINT investigation results:");
            sb.AppendLine($"Total sites found: {results.Count}");
            sb.AppendLine();
            
            int emailCount = 0;
            int linkCount = 0;
            var uniqueDomains = new HashSet<string>();
            
            foreach (var result in results)
            {
                if (result.Emails != null) emailCount += result.Emails.Count;
                if (result.Links != null) linkCount += result.Links.Count;
                
                try
                {
                    var uri = new Uri(result.Url);
                    uniqueDomains.Add(uri.Host);
                }
                catch { }
                
                sb.AppendLine($"Site: {result.Url}");
                sb.AppendLine($"Title: {result.Title ?? "N/A"}");
                sb.AppendLine($"Description: {result.Description ?? "N/A"}");
                sb.AppendLine($"Status: {(result.IsActive ? "Active" : "Inactive")}");
                sb.AppendLine($"Response Code: {result.ResponseCode}");
                
                if (result.Emails?.Count > 0)
                {
                    sb.AppendLine($"Emails: {string.Join(", ", result.Emails)}");
                }
                
                sb.AppendLine("---");
            }
            
            sb.AppendLine();
            sb.AppendLine("Please provide:");
            sb.AppendLine("1. Summary of findings");
            sb.AppendLine("2. Risk assessment");
            sb.AppendLine("3. Recommended follow-up actions");
            sb.AppendLine("4. Notable patterns or anomalies");
            sb.AppendLine("5. Threat intelligence insights");
            
            return sb.ToString();
        }
        
        private async Task<string> MakeApiCall(string prompt)
        {
            var requestBody = new
            {
                model = config.ModelName,
                messages = new[]
                {
                    new { role = "system", content = config.SystemPrompt },
                    new { role = "user", content = prompt }
                },
                max_tokens = config.MaxTokens,
                temperature = config.Temperature,
                top_p = config.TopP
            };
            
            var json = JsonConvert.SerializeObject(requestBody);
            var content = new StringContent(json, Encoding.UTF8, "application/json");
            
            var response = await httpClient.PostAsync($"{config.BaseUrl}/chat/completions", content);
            
            if (!response.IsSuccessStatusCode)
            {
                var errorContent = await response.Content.ReadAsStringAsync();
                throw new Exception($"API call failed: {response.StatusCode} - {errorContent}");
            }
            
            var responseJson = await response.Content.ReadAsStringAsync();
            var responseObj = JsonConvert.DeserializeObject<dynamic>(responseJson);
            
            return responseObj.choices[0].message.content.ToString();
        }
        
        public async Task<string> GenerateReport(List<CrawlResult> results, string targetName)
        {
            try
            {
                var analysis = await AnalyzeResults(results);
                
                // Generate comprehensive report
                var reportContent = BuildReport(results, targetName, analysis);
                
                // Save report to file
                string reportsDir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    "VireonIntel", "Reports"
                );
                
                Directory.CreateDirectory(reportsDir);
                
                string fileName = $"Investigation_Report_{DateTime.Now:yyyyMMdd_HHmmss}.html";
                string filePath = Path.Combine(reportsDir, fileName);
                
                await File.WriteAllTextAsync(filePath, reportContent);
                
                return filePath;
            }
            catch (Exception ex)
            {
                throw new Exception($"Report generation failed: {ex.Message}");
            }
        }
        
        private string BuildReport(List<CrawlResult> results, string targetName, string analysis)
        {
            var sb = new StringBuilder();
            
            sb.AppendLine("<!DOCTYPE html>");
            sb.AppendLine("<html><head>");
            sb.AppendLine("<title>Vireon-INTEL Investigation Report</title>");
            sb.AppendLine("<style>");
            sb.AppendLine("body { font-family: Arial, sans-serif; margin: 20px; background-color: #1e1e1e; color: white; }");
            sb.AppendLine("h1, h2, h3 { color: #569cd6; }");
            sb.AppendLine("table { border-collapse: collapse; width: 100%; margin: 20px 0; }");
            sb.AppendLine("th, td { border: 1px solid #404040; padding: 8px; text-align: left; }");
            sb.AppendLine("th { background-color: #2d2d30; }");
            sb.AppendLine("tr:nth-child(even) { background-color: #252526; }");
            sb.AppendLine(".warning { color: #ff6b6b; }");
            sb.AppendLine(".success { color: #51cf66; }");
            sb.AppendLine(".info { color: #74c0fc; }");
            sb.AppendLine("</style>");
            sb.AppendLine("</head><body>");
            
            // Header
            sb.AppendLine("<h1>Vireon-INTEL Investigation Report</h1>");
            sb.AppendLine($"<p><strong>Target:</strong> {targetName}</p>");
            sb.AppendLine($"<p><strong>Generated:</strong> {DateTime.Now:yyyy-MM-dd HH:mm:ss}</p>");
            sb.AppendLine($"<p><strong>Total Results:</strong> {results.Count}</p>");
            
            // Executive Summary
            sb.AppendLine("<h2>Executive Summary</h2>");
            sb.AppendLine($"<p>Investigation conducted on target '{targetName}' yielded {results.Count} results.</p>");
            
            // AI Analysis
            sb.AppendLine("<h2>AI Analysis</h2>");
            sb.AppendLine("<div style='background-color: #2d2d30; padding: 15px; border-radius: 5px;'>");
            sb.AppendLine(analysis.Replace("\n", "<br/>"));
            sb.AppendLine("</div>");
            
            // Detailed Results
            sb.AppendLine("<h2>Detailed Results</h2>");
            sb.AppendLine("<table>");
            sb.AppendLine("<tr><th>URL</th><th>Title</th><th>Status</th><th>Emails</th><th>Links</th><th>Timestamp</th></tr>");
            
            foreach (var result in results)
            {
                string statusClass = result.IsActive ? "success" : "warning";
                string status = result.IsActive ? "Active" : "Inactive";
                
                sb.AppendLine("<tr>");
                sb.AppendLine($"<td><a href='{result.Url}' target='_blank'>{result.Url}</a></td>");
                sb.AppendLine($"<td>{result.Title ?? "N/A"}</td>");
                sb.AppendLine($"<td class='{statusClass}'>{status}</td>");
                sb.AppendLine($"<td>{result.Emails?.Count ?? 0}</td>");
                sb.AppendLine($"<td>{result.Links?.Count ?? 0}</td>");
                sb.AppendLine($"<td>{result.Timestamp:yyyy-MM-dd HH:mm}</td>");
                sb.AppendLine("</tr>");
            }
            
            sb.AppendLine("</table>");
            
            // Footer
            sb.AppendLine("<hr/>");
            sb.AppendLine("<p><em>Generated by Vireon-INTEL - Dark Web OSINT Suite</em></p>");
            sb.AppendLine("<p class='warning'><strong>DISCLAIMER:</strong> This report is for educational and authorized investigative purposes only.</p>");
            
            sb.AppendLine("</body></html>");
            
            return sb.ToString();
        }
        
        public async Task<string> RefineQuery(string originalQuery)
        {
            try
            {
                var prompt = $@"
As an expert OSINT analyst, please refine the following dark web search query to make it more effective:

Original query: {originalQuery}

Please provide:
1. Refined query with better keywords
2. Alternative search terms
3. Specific .onion sites that might be relevant
4. Search strategies for better results

Focus on terms that are commonly used in dark web forums and marketplaces.
";
                
                var response = await MakeApiCall(prompt);
                return response;
            }
            catch (Exception ex)
            {
                return $"Query refinement failed: {ex.Message}";
            }
        }
        
        public List<AiModel> GetAvailableModels()
        {
            return new List<AiModel>
            {
                new AiModel 
                { 
                    Name = "DeepSeek R1-0528", 
                    Id = "deepseek/deepseek-r1-0528:free", 
                    Provider = "OpenRouter", 
                    IsFree = true,
                    Description = "Latest DeepSeek reasoning model with full chain-of-thought",
                    ContextLength = 164000
                },
                new AiModel 
                { 
                    Name = "GPT-4o", 
                    Id = "openai/gpt-4o", 
                    Provider = "OpenAI", 
                    IsFree = false,
                    Description = "OpenAI's most capable model",
                    ContextLength = 128000
                },
                new AiModel 
                { 
                    Name = "Claude 3.5 Sonnet", 
                    Id = "anthropic/claude-3.5-sonnet", 
                    Provider = "Anthropic", 
                    IsFree = false,
                    Description = "Anthropic's most capable model",
                    ContextLength = 200000
                }
            };
        }
    }
}
