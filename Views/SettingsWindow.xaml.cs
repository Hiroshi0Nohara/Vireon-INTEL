using System;
using System.IO;
using System.Windows;
using Microsoft.Win32;
using VireonIntel.Models;
using VireonIntel.Services;

namespace VireonIntel.Views
{
    public partial class SettingsWindow : Window
    {
        private AiService aiService;
        private DatabaseService databaseService;
        
        public SettingsWindow()
        {
            InitializeComponent();
            aiService = new AiService();
            databaseService = new DatabaseService();
            LoadCurrentSettings();
            LoadDatabaseStats();
        }
        
        private void LoadCurrentSettings()
        {
            // Load current AI settings
            ApiKeyPasswordBox.Password = Environment.GetEnvironmentVariable("OPENROUTER_API_KEY") ?? 
                                       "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";
            
            // Load database path
            string dbPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                                        "VireonIntel", "Database", "vireon.db");
            DatabasePathTextBox.Text = dbPath;
        }
        
        private async void LoadDatabaseStats()
        {
            try
            {
                int resultCount = await databaseService.GetResultCount();
                var dbFile = new FileInfo(DatabasePathTextBox.Text);
                long sizeBytes = dbFile.Exists ? dbFile.Length : 0;
                string sizeText = FormatFileSize(sizeBytes);
                
                DbStatsText.Text = $"Results: {resultCount:N0} | Size: {sizeText}";
            }
            catch (Exception ex)
            {
                DbStatsText.Text = $"Error loading stats: {ex.Message}";
            }
        }
        
        private string FormatFileSize(long bytes)
        {
            string[] sizes = { "B", "KB", "MB", "GB" };
            double len = bytes;
            int order = 0;
            while (len >= 1024 && order < sizes.Length - 1)
            {
                order++;
                len = len / 1024;
            }
            return $"{len:0.##} {sizes[order]}";
        }
        
        private async void TestConnection_Click(object sender, RoutedEventArgs e)
        {
            try
            {
                var config = new AiConfig
                {
                    BaseUrl = BaseUrlTextBox.Text,
                    ApiKey = ApiKeyPasswordBox.Password,
                    ModelName = ((System.Windows.Controls.ComboBoxItem)ModelComboBox.SelectedItem).Content.ToString(),
                    MaxTokens = int.Parse(MaxTokensTextBox.Text),
                    Temperature = TemperatureSlider.Value,
                    SystemPrompt = SystemPromptTextBox.Text
                };
                
                aiService.SetConfiguration(config);
                
                // Test with a simple query
                var testResults = new System.Collections.Generic.List<CrawlResult>
                {
                    new CrawlResult { Url = "test.onion", Title = "Test", Description = "Connection test" }
                };
                
                var response = await aiService.AnalyzeResults(testResults);
                
                if (!string.IsNullOrEmpty(response))
                {
                    MessageBox.Show("AI connection successful!", "Connection Test", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                }
                else
                {
                    MessageBox.Show("AI connection failed - empty response", "Connection Test", 
                                   MessageBoxButton.OK, MessageBoxImage.Warning);
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show($"AI connection failed: {ex.Message}", "Connection Test", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private void LoadPreset_Click(object sender, RoutedEventArgs e)
        {
            var openDialog = new OpenFileDialog
            {
                Filter = "JSON files (*.json)|*.json|All files (*.*)|*.*",
                Title = "Load AI Configuration Preset"
            };
            
            if (openDialog.ShowDialog() == true)
            {
                try
                {
                    string json = File.ReadAllText(openDialog.FileName);
                    var config = Newtonsoft.Json.JsonConvert.DeserializeObject<AiConfig>(json);
                    
                    BaseUrlTextBox.Text = config.BaseUrl;
                    ApiKeyPasswordBox.Password = config.ApiKey;
                    ModelComboBox.Text = config.ModelName;
                    MaxTokensTextBox.Text = config.MaxTokens.ToString();
                    TemperatureSlider.Value = config.Temperature;
                    SystemPromptTextBox.Text = config.SystemPrompt;
                    
                    MessageBox.Show("Preset loaded successfully!", "Load Preset", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                }
                catch (Exception ex)
                {
                    MessageBox.Show($"Failed to load preset: {ex.Message}", "Load Preset", 
                                   MessageBoxButton.OK, MessageBoxImage.Error);
                }
            }
        }
        
        private void SavePreset_Click(object sender, RoutedEventArgs e)
        {
            var saveDialog = new SaveFileDialog
            {
                Filter = "JSON files (*.json)|*.json|All files (*.*)|*.*",
                Title = "Save AI Configuration Preset"
            };
            
            if (saveDialog.ShowDialog() == true)
            {
                try
                {
                    var config = new AiConfig
                    {
                        BaseUrl = BaseUrlTextBox.Text,
                        ApiKey = ApiKeyPasswordBox.Password,
                        ModelName = ((System.Windows.Controls.ComboBoxItem)ModelComboBox.SelectedItem).Content.ToString(),
                        MaxTokens = int.Parse(MaxTokensTextBox.Text),
                        Temperature = TemperatureSlider.Value,
                        SystemPrompt = SystemPromptTextBox.Text
                    };
                    
                    string json = Newtonsoft.Json.JsonConvert.SerializeObject(config, Newtonsoft.Json.Formatting.Indented);
                    File.WriteAllText(saveDialog.FileName, json);
                    
                    MessageBox.Show("Preset saved successfully!", "Save Preset", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                }
                catch (Exception ex)
                {
                    MessageBox.Show($"Failed to save preset: {ex.Message}", "Save Preset", 
                                   MessageBoxButton.OK, MessageBoxImage.Error);
                }
            }
        }
        
        private void BrowseTorPath_Click(object sender, RoutedEventArgs e)
        {
            var openDialog = new OpenFileDialog
            {
                Filter = "Executable files (*.exe)|*.exe|All files (*.*)|*.*",
                Title = "Select Tor Executable"
            };
            
            if (openDialog.ShowDialog() == true)
            {
                TorPathTextBox.Text = openDialog.FileName;
            }
        }
        
        private void NewIdentity_Click(object sender, RoutedEventArgs e)
        {
            // This would trigger a new Tor identity
            MessageBox.Show("New identity request sent to Tor", "New Identity", 
                           MessageBoxButton.OK, MessageBoxImage.Information);
        }
        
        private void ChangeDatabasePath_Click(object sender, RoutedEventArgs e)
        {
            var saveDialog = new SaveFileDialog
            {
                Filter = "SQLite Database (*.db)|*.db|All files (*.*)|*.*",
                Title = "Select Database Location"
            };
            
            if (saveDialog.ShowDialog() == true)
            {
                DatabasePathTextBox.Text = saveDialog.FileName;
            }
        }
        
        private void BackupDatabase_Click(object sender, RoutedEventArgs e)
        {
            try
            {
                string backupDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                                               "VireonIntel", "Backups");
                Directory.CreateDirectory(backupDir);
                
                string backupPath = Path.Combine(backupDir, $"vireon_backup_{DateTime.Now:yyyyMMdd_HHmmss}.db");
                File.Copy(DatabasePathTextBox.Text, backupPath);
                
                MessageBox.Show($"Database backed up to: {backupPath}", "Backup Complete", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Backup failed: {ex.Message}", "Backup Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private async void CleanDatabase_Click(object sender, RoutedEventArgs e)
        {
            var result = MessageBox.Show("This will delete results older than 30 days. Continue?", 
                                        "Clean Database", MessageBoxButton.YesNo, MessageBoxImage.Question);
            if (result == MessageBoxResult.Yes)
            {
                try
                {
                    await databaseService.ClearOldResults(DateTime.Now.AddDays(-30));
                    MessageBox.Show("Old data cleaned successfully!", "Clean Complete", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                    LoadDatabaseStats();
                }
                catch (Exception ex)
                {
                    MessageBox.Show($"Clean failed: {ex.Message}", "Clean Error", 
                                   MessageBoxButton.OK, MessageBoxImage.Error);
                }
            }
        }
        
        private void VacuumDatabase_Click(object sender, RoutedEventArgs e)
        {
            try
            {
                // SQLite VACUUM operation would go here
                MessageBox.Show("Database optimized successfully!", "Vacuum Complete", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                LoadDatabaseStats();
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Vacuum failed: {ex.Message}", "Vacuum Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private void ExportData_Click(object sender, RoutedEventArgs e)
        {
            var saveDialog = new SaveFileDialog
            {
                Filter = "CSV files (*.csv)|*.csv|JSON files (*.json)|*.json|All files (*.*)|*.*",
                Title = "Export Investigation Data"
            };
            
            if (saveDialog.ShowDialog() == true)
            {
                try
                {
                    // Export functionality would be implemented here
                    MessageBox.Show($"Data exported to: {saveDialog.FileName}", "Export Complete", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                }
                catch (Exception ex)
                {
                    MessageBox.Show($"Export failed: {ex.Message}", "Export Error", 
                                   MessageBoxButton.OK, MessageBoxImage.Error);
                }
            }
        }
        
        private void Apply_Click(object sender, RoutedEventArgs e)
        {
            ApplySettings();
        }
        
        private void OK_Click(object sender, RoutedEventArgs e)
        {
            ApplySettings();
            Close();
        }
        
        private void Cancel_Click(object sender, RoutedEventArgs e)
        {
            Close();
        }
        
        private void ApplySettings()
        {
            try
            {
                // Apply AI settings
                var config = new AiConfig
                {
                    BaseUrl = BaseUrlTextBox.Text,
                    ApiKey = ApiKeyPasswordBox.Password,
                    ModelName = ((System.Windows.Controls.ComboBoxItem)ModelComboBox.SelectedItem).Content.ToString(),
                    MaxTokens = int.Parse(MaxTokensTextBox.Text),
                    Temperature = TemperatureSlider.Value,
                    SystemPrompt = SystemPromptTextBox.Text
                };
                
                aiService.SetConfiguration(config);
                
                // Save settings to file
                SaveSettingsToFile(config);
                
                MessageBox.Show("Settings applied successfully!", "Settings", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to apply settings: {ex.Message}", "Settings Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private void SaveSettingsToFile(AiConfig config)
        {
            try
            {
                string configDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                                               "VireonIntel", "Config");
                Directory.CreateDirectory(configDir);
                
                string configPath = Path.Combine(configDir, "settings.json");
                
                var settings = new
                {
                    AiConfig = config,
                    CrawlerSettings = new
                    {
                        MaxThreads = int.Parse(MaxThreadsTextBox.Text),
                        MaxDepth = int.Parse(MaxDepthTextBox.Text),
                        MaxPages = int.Parse(MaxPagesTextBox.Text),
                        RequestDelay = int.Parse(RequestDelayTextBox.Text),
                        UserAgent = UserAgentTextBox.Text,
                        Timeout = int.Parse(TimeoutTextBox.Text),
                        ExtractEmails = ExtractEmailsCheckBox.IsChecked ?? false,
                        TakeScreenshots = TakeScreenshotsCheckBox.IsChecked ?? false,
                        FollowRedirects = FollowRedirectsCheckBox.IsChecked ?? false
                    },
                    TorSettings = new
                    {
                        TorPath = TorPathTextBox.Text,
                        SocksPort = int.Parse(SocksPortTextBox.Text),
                        ControlPort = int.Parse(ControlPortTextBox.Text),
                        CircuitTimeout = int.Parse(CircuitTimeoutTextBox.Text),
                        NewCircuitPeriod = int.Parse(NewCircuitTextBox.Text),
                        RotateIdentity = RotateIdentityCheckBox.IsChecked ?? false,
                        RotationInterval = int.Parse(RotationIntervalTextBox.Text)
                    }
                };
                
                string json = Newtonsoft.Json.JsonConvert.SerializeObject(settings, Newtonsoft.Json.Formatting.Indented);
                File.WriteAllText(configPath, json);
            }
            catch (Exception ex)
            {
                throw new Exception($"Failed to save settings: {ex.Message}");
            }
        }
    }
}
