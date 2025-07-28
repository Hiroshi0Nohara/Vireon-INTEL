using System;
using System.Collections.Generic;

namespace VireonIntel.Models
{
    public class OsintTarget
    {
        public int Id { get; set; }
        public string Url { get; set; }
        public string SearchType { get; set; }
        public DateTime Timestamp { get; set; }
        public string Keywords { get; set; }
        public int MaxDepth { get; set; } = 3;
        public int MaxPages { get; set; } = 1000;
        public bool ExtractEmails { get; set; } = true;
        public bool TakeScreenshots { get; set; } = false;
        public bool FollowRedirects { get; set; } = true;
        public Dictionary<string, string> CustomHeaders { get; set; }
        
        public OsintTarget()
        {
            CustomHeaders = new Dictionary<string, string>();
            Timestamp = DateTime.Now;
        }
    }
}
