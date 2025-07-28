using System;
using System.Collections.Generic;

namespace VireonIntel.Models
{
    public class CrawlResult
    {
        public int Id { get; set; }
        public string Url { get; set; }
        public string Title { get; set; }
        public string Description { get; set; }
        public string Content { get; set; }
        public List<string> Emails { get; set; }
        public List<string> Links { get; set; }
        public List<string> Keywords { get; set; }
        public DateTime Timestamp { get; set; }
        public bool IsActive { get; set; }
        public int ResponseCode { get; set; }
        public string ResponseTime { get; set; }
        public string ScreenshotPath { get; set; }
        public Dictionary<string, string> Metadata { get; set; }
        public string Source { get; set; } // Which scraper found this
        public int Depth { get; set; }
        public string ParentUrl { get; set; }
        
        public CrawlResult()
        {
            Emails = new List<string>();
            Links = new List<string>();
            Keywords = new List<string>();
            Metadata = new Dictionary<string, string>();
            Timestamp = DateTime.Now;
            IsActive = true;
        }
    }
}
