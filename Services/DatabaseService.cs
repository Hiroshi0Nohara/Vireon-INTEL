using System;
using System.Collections.Generic;
using System.Data.SQLite;
using System.IO;
using System.Threading.Tasks;
using VireonIntel.Models;
using Newtonsoft.Json;

namespace VireonIntel.Services
{
    public class DatabaseService
    {
        private string connectionString;
        private string dbPath;
        
        public DatabaseService()
        {
            string appDataPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                                            "VireonIntel", "Database");
            dbPath = Path.Combine(appDataPath, "vireon.db");
            connectionString = $"Data Source={dbPath};Version=3;";
        }
        
        public void Initialize()
        {
            try
            {
                if (!File.Exists(dbPath))
                {
                    SQLiteConnection.CreateFile(dbPath);
                }
                
                using (var connection = new SQLiteConnection(connectionString))
                {
                    connection.Open();
                    CreateTables(connection);
                }
            }
            catch (Exception ex)
            {
                throw new Exception($"Database initialization failed: {ex.Message}");
            }
        }
        
        private void CreateTables(SQLiteConnection connection)
        {
            string createTargetsTable = @"
                CREATE TABLE IF NOT EXISTS targets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    search_type TEXT,
                    timestamp DATETIME,
                    keywords TEXT,
                    max_depth INTEGER,
                    max_pages INTEGER,
                    extract_emails BOOLEAN,
                    take_screenshots BOOLEAN,
                    custom_headers TEXT
                )";
            
            string createResultsTable = @"
                CREATE TABLE IF NOT EXISTS crawl_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    title TEXT,
                    description TEXT,
                    content TEXT,
                    emails TEXT,
                    links TEXT,
                    keywords TEXT,
                    timestamp DATETIME,
                    is_active BOOLEAN,
                    response_code INTEGER,
                    response_time TEXT,
                    screenshot_path TEXT,
                    metadata TEXT,
                    source TEXT,
                    depth INTEGER,
                    parent_url TEXT
                )";
            
            string createInvestigationsTable = @"
                CREATE TABLE IF NOT EXISTS investigations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    created_date DATETIME,
                    modified_date DATETIME,
                    status TEXT,
                    target_count INTEGER,
                    result_count INTEGER
                )";
            
            using (var command = new SQLiteCommand(createTargetsTable, connection))
                command.ExecuteNonQuery();
                
            using (var command = new SQLiteCommand(createResultsTable, connection))
                command.ExecuteNonQuery();
                
            using (var command = new SQLiteCommand(createInvestigationsTable, connection))
                command.ExecuteNonQuery();
        }
        
        public async Task<int> SaveTarget(OsintTarget target)
        {
            using (var connection = new SQLiteConnection(connectionString))
            {
                await connection.OpenAsync();
                
                string sql = @"
                    INSERT INTO targets (url, search_type, timestamp, keywords, max_depth, max_pages, 
                                       extract_emails, take_screenshots, custom_headers)
                    VALUES (@url, @search_type, @timestamp, @keywords, @max_depth, @max_pages,
                           @extract_emails, @take_screenshots, @custom_headers);
                    SELECT last_insert_rowid();";
                
                using (var command = new SQLiteCommand(sql, connection))
                {
                    command.Parameters.AddWithValue("@url", target.Url);
                    command.Parameters.AddWithValue("@search_type", target.SearchType);
                    command.Parameters.AddWithValue("@timestamp", target.Timestamp);
                    command.Parameters.AddWithValue("@keywords", target.Keywords ?? "");
                    command.Parameters.AddWithValue("@max_depth", target.MaxDepth);
                    command.Parameters.AddWithValue("@max_pages", target.MaxPages);
                    command.Parameters.AddWithValue("@extract_emails", target.ExtractEmails);
                    command.Parameters.AddWithValue("@take_screenshots", target.TakeScreenshots);
                    command.Parameters.AddWithValue("@custom_headers", JsonConvert.SerializeObject(target.CustomHeaders));
                    
                    var result = await command.ExecuteScalarAsync();
                    return Convert.ToInt32(result);
                }
            }
        }
        
        public async Task SaveCrawlResult(CrawlResult result)
        {
            using (var connection = new SQLiteConnection(connectionString))
            {
                await connection.OpenAsync();
                
                string sql = @"
                    INSERT INTO crawl_results (url, title, description, content, emails, links, keywords,
                                             timestamp, is_active, response_code, response_time, screenshot_path,
                                             metadata, source, depth, parent_url)
                    VALUES (@url, @title, @description, @content, @emails, @links, @keywords,
                           @timestamp, @is_active, @response_code, @response_time, @screenshot_path,
                           @metadata, @source, @depth, @parent_url)";
                
                using (var command = new SQLiteCommand(sql, connection))
                {
                    command.Parameters.AddWithValue("@url", result.Url);
                    command.Parameters.AddWithValue("@title", result.Title ?? "");
                    command.Parameters.AddWithValue("@description", result.Description ?? "");
                    command.Parameters.AddWithValue("@content", result.Content ?? "");
                    command.Parameters.AddWithValue("@emails", JsonConvert.SerializeObject(result.Emails));
                    command.Parameters.AddWithValue("@links", JsonConvert.SerializeObject(result.Links));
                    command.Parameters.AddWithValue("@keywords", JsonConvert.SerializeObject(result.Keywords));
                    command.Parameters.AddWithValue("@timestamp", result.Timestamp);
                    command.Parameters.AddWithValue("@is_active", result.IsActive);
                    command.Parameters.AddWithValue("@response_code", result.ResponseCode);
                    command.Parameters.AddWithValue("@response_time", result.ResponseTime ?? "");
                    command.Parameters.AddWithValue("@screenshot_path", result.ScreenshotPath ?? "");
                    command.Parameters.AddWithValue("@metadata", JsonConvert.SerializeObject(result.Metadata));
                    command.Parameters.AddWithValue("@source", result.Source ?? "");
                    command.Parameters.AddWithValue("@depth", result.Depth);
                    command.Parameters.AddWithValue("@parent_url", result.ParentUrl ?? "");
                    
                    await command.ExecuteNonQueryAsync();
                }
            }
        }
        
        public async Task<List<CrawlResult>> GetCrawlResults(string targetUrl = null, DateTime? fromDate = null)
        {
            var results = new List<CrawlResult>();
            
            using (var connection = new SQLiteConnection(connectionString))
            {
                await connection.OpenAsync();
                
                string sql = "SELECT * FROM crawl_results WHERE 1=1";
                var parameters = new List<SQLiteParameter>();
                
                if (!string.IsNullOrEmpty(targetUrl))
                {
                    sql += " AND (url LIKE @url OR parent_url LIKE @url)";
                    parameters.Add(new SQLiteParameter("@url", $"%{targetUrl}%"));
                }
                
                if (fromDate.HasValue)
                {
                    sql += " AND timestamp >= @from_date";
                    parameters.Add(new SQLiteParameter("@from_date", fromDate.Value));
                }
                
                sql += " ORDER BY timestamp DESC";
                
                using (var command = new SQLiteCommand(sql, connection))
                {
                    command.Parameters.AddRange(parameters.ToArray());
                    
                    using (var reader = await command.ExecuteReaderAsync())
                    {
                        while (await reader.ReadAsync())
                        {
                            var result = new CrawlResult
                            {
                                Id = reader.GetInt32("id"),
                                Url = reader.GetString("url"),
                                Title = reader.IsDBNull("title") ? null : reader.GetString("title"),
                                Description = reader.IsDBNull("description") ? null : reader.GetString("description"),
                                Content = reader.IsDBNull("content") ? null : reader.GetString("content"),
                                Timestamp = reader.GetDateTime("timestamp"),
                                IsActive = reader.GetBoolean("is_active"),
                                ResponseCode = reader.GetInt32("response_code"),
                                ResponseTime = reader.IsDBNull("response_time") ? null : reader.GetString("response_time"),
                                ScreenshotPath = reader.IsDBNull("screenshot_path") ? null : reader.GetString("screenshot_path"),
                                Source = reader.IsDBNull("source") ? null : reader.GetString("source"),
                                Depth = reader.GetInt32("depth"),
                                ParentUrl = reader.IsDBNull("parent_url") ? null : reader.GetString("parent_url")
                            };
                            
                            // Deserialize JSON fields
                            try
                            {
                                if (!reader.IsDBNull("emails"))
                                    result.Emails = JsonConvert.DeserializeObject<List<string>>(reader.GetString("emails"));
                                if (!reader.IsDBNull("links"))
                                    result.Links = JsonConvert.DeserializeObject<List<string>>(reader.GetString("links"));
                                if (!reader.IsDBNull("keywords"))
                                    result.Keywords = JsonConvert.DeserializeObject<List<string>>(reader.GetString("keywords"));
                                if (!reader.IsDBNull("metadata"))
                                    result.Metadata = JsonConvert.DeserializeObject<Dictionary<string, string>>(reader.GetString("metadata"));
                            }
                            catch
                            {
                                // Ignore JSON deserialization errors
                            }
                            
                            results.Add(result);
                        }
                    }
                }
            }
            
            return results;
        }
        
        public async Task<int> GetResultCount()
        {
            using (var connection = new SQLiteConnection(connectionString))
            {
                await connection.OpenAsync();
                
                using (var command = new SQLiteCommand("SELECT COUNT(*) FROM crawl_results", connection))
                {
                    var result = await command.ExecuteScalarAsync();
                    return Convert.ToInt32(result);
                }
            }
        }
        
        public async Task ClearOldResults(DateTime olderThan)
        {
            using (var connection = new SQLiteConnection(connectionString))
            {
                await connection.OpenAsync();
                
                using (var command = new SQLiteCommand("DELETE FROM crawl_results WHERE timestamp < @date", connection))
                {
                    command.Parameters.AddWithValue("@date", olderThan);
                    await command.ExecuteNonQueryAsync();
                }
            }
        }
    }
}
