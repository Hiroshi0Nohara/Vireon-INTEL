using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using VireonIntel.Models;
using VireonIntel.Services;
using VireonIntel.Views;

namespace VireonIntel
{
    public partial class MainWindow : Window
    {
        private DatabaseService dbService;
        private TorService torService;
        private CrawlerService crawlerService;
        private AiService aiService;
        private List<CrawlResult> currentResults;
        private bool isInvestigationRunning = false;
        
        public MainWindow()
        {
            InitializeComponent();
            InitializeServices();
            LoadAiModels();
            
            // Set default AI API configuration
            var defaultConfig = new AiConfig
            {
                BaseUrl = "https://openrouter.ai/api/v1",
                ApiKey = Environment.GetEnvironmentVariable("OPENROUTER_API_KEY") ?? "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",
                ModelName = "deepseek/deepseek-r1-0528:free"
            };
            
            aiService.SetConfiguration(defaultConfig);
        }
        
        private void InitializeServices()
        {
            try
            {
                dbService = new DatabaseService();
                torService = new TorService();
                crawlerService = new CrawlerService();
                aiService = new AiService();
                currentResults = new List<CrawlResult>();
                
                // Initialize database
                dbService.Initialize();
                
                // Check Tor status
                UpdateTorStatus();
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to initialize services: {ex.Message}", "Initialization Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private void LoadAiModels()
        {
            AiModelComboBox.Items.Clear();
            AiModelComboBox.Items.Add("DeepSeek R1-0528 (Free)");
            AiModelComboBox.Items.Add("OpenAI GPT-4");
            AiModelComboBox.Items.Add("Anthropic Claude");
            AiModelComboBox.Items.Add("Custom Model");
            AiModelComboBox.SelectedIndex = 0;
        }
        
        private async void StartInvestigation_Click(object sender, RoutedEventArgs e)
        {
            if (string.IsNullOrWhiteSpace(TargetTextBox.Text))
            {
                MessageBox.Show("Please enter a target URL, domain, or keyword.", "Input Required", 
                               MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
            
            if (!torService.IsConnected())
            {
                MessageBox.Show("Tor connection required. Please check Tor status.", "Tor Required", 
                               MessageBoxButton.OK, MessageBoxImage.Warning);
                return;
            }
            
            try
            {
                isInvestigationRunning = true;
                StartButton.IsEnabled = false;
                StopButton.IsEnabled = true;
                StatusText.Text = "Investigation started...";
                
                var target = new OsintTarget
                {
                    Url = TargetTextBox.Text.Trim(),
                    SearchType = SearchTypeComboBox.Text,
                    Timestamp = DateTime.Now
                };
                
                // Clear previous results
                ResultsListBox.Items.Clear();
                currentResults.Clear();
                
                // Start crawling
                await StartCrawling(target);
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to start investigation: {ex.Message}", "Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
                ResetInvestigationState();
            }
        }
        
        private async Task StartCrawling(OsintTarget target)
        {
            try
            {
                StatusText.Text = "Crawling in progress...";
                
                var results = await crawlerService.CrawlTarget(target);
                
                foreach (var result in results)
                {
                    currentResults.Add(result);
                    ResultsListBox.Items.Add(result);
                    
                    // Update statistics
                    UpdateStatistics();
                    
                    // Save to database
                    await dbService.SaveCrawlResult(result);
                }
                
                StatusText.Text = $"Investigation completed. Found {currentResults.Count} results.";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Investigation failed.";
                MessageBox.Show($"Crawling error: {ex.Message}", "Crawling Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
            finally
            {
                ResetInvestigationState();
            }
        }
        
        private void StopInvestigation_Click(object sender, RoutedEventArgs e)
        {
            crawlerService.StopCrawling();
            ResetInvestigationState();
            StatusText.Text = "Investigation stopped by user.";
        }
        
        private void ResetInvestigationState()
        {
            isInvestigationRunning = false;
            StartButton.IsEnabled = true;
            StopButton.IsEnabled = false;
        }
        
        private async void AnalyzeResults_Click(object sender, RoutedEventArgs e)
        {
            if (currentResults.Count == 0)
            {
                MessageBox.Show("No results to analyze. Please run an investigation first.", "No Data", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            
            try
            {
                AiStatusText.Text = "Analyzing...";
                AiProgressBar.IsIndeterminate = true;
                
                var analysis = await aiService.AnalyzeResults(currentResults);
                AiAnalysisTextBox.Text = analysis;
                
                AiStatusText.Text = "Analysis complete";
            }
            catch (Exception ex)
            {
                MessageBox.Show($"AI analysis failed: {ex.Message}", "Analysis Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
                AiStatusText.Text = "Analysis failed";
            }
            finally
            {
                AiProgressBar.IsIndeterminate = false;
            }
        }
        
        private async void GenerateReport_Click(object sender, RoutedEventArgs e)
        {
            if (currentResults.Count == 0)
            {
                MessageBox.Show("No data to generate report. Please run an investigation first.", "No Data", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            
            try
            {
                var reportPath = await aiService.GenerateReport(currentResults, TargetTextBox.Text);
                MessageBox.Show($"Report generated: {reportPath}", "Report Generated", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                
                // Open report location
                Process.Start("explorer.exe", Path.GetDirectoryName(reportPath));
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to generate report: {ex.Message}", "Report Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private void Settings_Click(object sender, RoutedEventArgs e)
        {
            var settingsWindow = new SettingsWindow();
            settingsWindow.Owner = this;
            settingsWindow.ShowDialog();
        }
        
        private void AiConfiguration_Click(object sender, RoutedEventArgs e)
        {
            var settingsWindow = new SettingsWindow();
            settingsWindow.Owner = this;
            settingsWindow.ShowDialog();
        }
        
        private void ResultsListBox_SelectionChanged(object sender, SelectionChangedEventArgs e)
        {
            if (ResultsListBox.SelectedItem is CrawlResult selected)
            {
                ShowResultDetails(selected);
            }
        }
        
        private void ShowResultDetails(CrawlResult result)
        {
            DetailPanel.Children.Clear();
            
            var titleBlock = new TextBlock
            {
                Text = result.Title ?? "No Title",
                Foreground = System.Windows.Media.Brushes.White,
                FontWeight = FontWeights.Bold,
                Margin = new Thickness(5)
            };
            DetailPanel.Children.Add(titleBlock);
            
            var urlBlock = new TextBlock
            {
                Text = $"URL: {result.Url}",
                Foreground = System.Windows.Media.Brushes.LightBlue,
                Margin = new Thickness(5)
            };
            DetailPanel.Children.Add(urlBlock);
            
            var descBlock = new TextBlock
            {
                Text = $"Description: {result.Description ?? "No description"}",
                Foreground = System.Windows.Media.Brushes.LightGray,
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(5)
            };
            DetailPanel.Children.Add(descBlock);
            
            if (result.Emails?.Count > 0)
            {
                var emailsBlock = new TextBlock
                {
                    Text = $"Emails Found: {string.Join(", ", result.Emails)}",
                    Foreground = System.Windows.Media.Brushes.Yellow,
                    TextWrapping = TextWrapping.Wrap,
                    Margin = new Thickness(5)
                };
                DetailPanel.Children.Add(emailsBlock);
            }
            
            var timestampBlock = new TextBlock
            {
                Text = $"Discovered: {result.Timestamp}",
                Foreground = System.Windows.Media.Brushes.Gray,
                FontSize = 10,
                Margin = new Thickness(5)
            };
            DetailPanel.Children.Add(timestampBlock);
        }
        
        private void UpdateStatistics()
        {
            SitesFoundText.Text = $"Sites Found: {currentResults.Count}";
            
            int emailCount = 0;
            int linkCount = 0;
            
            foreach (var result in currentResults)
            {
                if (result.Emails != null) emailCount += result.Emails.Count;
                if (result.Links != null) linkCount += result.Links.Count;
            }
            
            EmailsFoundText.Text = $"Emails Found: {emailCount}";
            LinksFoundText.Text = $"Links Found: {linkCount}";
        }
        
        private async void UpdateTorStatus()
        {
            try
            {
                if (torService.IsConnected())
                {
                    TorStatusText.Text = "Status: Connected";
                    TorStatusText.Foreground = System.Windows.Media.Brushes.Green;
                    
                    var info = await torService.GetConnectionInfo();
                    TorCircuitText.Text = $"Circuit: {info.CircuitId}";
                    TorCountryText.Text = $"Exit: {info.ExitCountry}";
                }
                else
                {
                    TorStatusText.Text = "Status: Disconnected";
                    TorStatusText.Foreground = System.Windows.Media.Brushes.Red;
                    TorCircuitText.Text = "Circuit: None";
                    TorCountryText.Text = "Exit: Unknown";
                }
            }
            catch (Exception ex)
            {
                TorStatusText.Text = "Status: Error";
                TorStatusText.Foreground = System.Windows.Media.Brushes.Red;
                LogTextBox.AppendText($"[{DateTime.Now}] Tor status error: {ex.Message}\n");
            }
        }
        
        // Menu event handlers
        private void NewInvestigation_Click(object sender, RoutedEventArgs e)
        {
            ResultsListBox.Items.Clear();
            currentResults.Clear();
            TargetTextBox.Clear();
            AiAnalysisTextBox.Clear();
            DetailPanel.Children.Clear();
            StatusText.Text = "New investigation started";
        }
        
        private void OpenInvestigation_Click(object sender, RoutedEventArgs e)
        {
            // Implementation for opening saved investigations
            MessageBox.Show("Open investigation feature will be implemented", "Feature Info", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void SaveInvestigation_Click(object sender, RoutedEventArgs e)
        {
            // Implementation for saving investigations
            MessageBox.Show("Save investigation feature will be implemented", "Feature Info", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void ExportReport_Click(object sender, RoutedEventArgs e)
        {
            GenerateReport_Click(sender, e);
        }
        
        private void Exit_Click(object sender, RoutedEventArgs e)
        {
            Close();
        }
        
        private void TorStatus_Click(object sender, RoutedEventArgs e)
        {
            UpdateTorStatus();
            MessageBox.Show($"Tor Status: {(torService.IsConnected() ? "Connected" : "Disconnected")}", 
                           "Tor Status", MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void DatabaseManager_Click(object sender, RoutedEventArgs e)
        {
            MessageBox.Show("Database manager will be implemented", "Feature Info", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void ProxySettings_Click(object sender, RoutedEventArgs e)
        {
            MessageBox.Show("Proxy settings will be implemented", "Feature Info", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void CrawlerSettings_Click(object sender, RoutedEventArgs e)
        {
            MessageBox.Show("Crawler settings will be implemented", "Feature Info", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void GeneralSettings_Click(object sender, RoutedEventArgs e)
        {
            Settings_Click(sender, e);
        }
        
        private void Documentation_Click(object sender, RoutedEventArgs e)
        {
            try
            {
                Process.Start("https://github.com/apurvsinghgautam/robin");
            }
            catch
            {
                MessageBox.Show("Could not open documentation URL", "Error", 
                               MessageBoxButton.OK, MessageBoxImage.Warning);
            }
        }
        
        private void About_Click(object sender, RoutedEventArgs e)
        {
            MessageBox.Show("Vireon-INTEL v1.0\n\nCombined Dark Web OSINT Suite\nBased on Robin by Apurv Singh Gautam\n\nFor educational and legal use only.", 
                           "About Vireon-INTEL", MessageBoxButton.OK, MessageBoxImage.Information);
        }
    }
}
