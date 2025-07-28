using System;
using System.Collections.Generic;

namespace VireonIntel.Models
{
    public class AiConfig
    {
        public string Provider { get; set; } = "OpenRouter";
        public string BaseUrl { get; set; } = "https://openrouter.ai/api/v1";
        public string ApiKey { get; set; }
        public string ModelName { get; set; } = "deepseek/deepseek-r1-0528:free";
        public int MaxTokens { get; set; } = 4000;
        public double Temperature { get; set; } = 0.7;
        public double TopP { get; set; } = 1.0;
        public string SystemPrompt { get; set; } = "You are an expert OSINT analyst specializing in dark web investigations.";
        public Dictionary<string, string> CustomHeaders { get; set; }
        public bool EnableReasoningTokens { get; set; } = true;
        
        public AiConfig()
        {
            CustomHeaders = new Dictionary<string, string>();
        }
    }
    
    public class AiModel
    {
        public string Name { get; set; }
        public string Id { get; set; }
        public string Provider { get; set; }
        public bool IsFree { get; set; }
        public string Description { get; set; }
        public int ContextLength { get; set; }
        
        public override string ToString()
        {
            return $"{Name} ({Provider}){(IsFree ? " - Free" : "")}";
        }
    }
}
