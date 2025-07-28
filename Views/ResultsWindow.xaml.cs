using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using VireonIntel.Models;
using VireonIntel.Services;

namespace VireonIntel.Views
{
    public partial class ResultsWindow : Window
    {
        private ObservableCollection<ResultViewModel> results;
        private DatabaseService databaseService;
        
        public class ResultViewModel : INotifyPropertyChanged
        {
            private bool isSelected;
            private CrawlResult crawlResult;
            
            public ResultViewModel(CrawlResult result)
            {
                crawlResult = result;
            }
            
            public bool IsSelected
            {
                get => isSelected;
                set
                {
                    isSelected = value;
                    OnPropertyChanged(nameof(IsSelected));
                }
            }
            
            public string Url => crawlResult.Url;
            public string Title => crawlResult.Title ?? "No Title";
            public string StatusText => crawlResult.IsActive ? "Active" : "Inactive";
            public int EmailCount => crawlResult.Emails?.Count ?? 0;
            public int LinkCount => crawlResult.Links?.Count ?? 0;
            public string Source => crawlResult.Source ?? "Unknown";
            public string FormattedTimestamp => crawlResult.Timestamp.ToString("yyyy-MM-dd HH:mm:ss");
            public CrawlResult CrawlResult => crawlResult;
            
            public event PropertyChangedEventHandler PropertyChanged;
            protected virtual void OnPropertyChanged(string propertyName)
            {
                PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(propertyName));
            }
        }
        
        public ResultsWindow()
        {
            InitializeComponent();
            results = new ObservableCollection<ResultViewModel>();
            databaseService = new DatabaseService();
            ResultsDataGrid.ItemsSource = results;
            LoadResults();
        }
        
        public ResultsWindow(List<CrawlResult> crawlResults) : this()
        {
            LoadResults(crawlResults);
        }
        
        private async void LoadResults(List<CrawlResult> crawlResults = null)
        {
            try
            {
                StatusText.Text = "Loading results...";
                
                var resultsToLoad = crawlResults ?? await databaseService.GetCrawlResults();
                
                results.Clear();
                foreach (var result in resultsToLoad)
                {
                    results.Add(new ResultViewModel(result));
                }
                
                UpdateStatusCounts();
                StatusText.Text = "Results loaded successfully";
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to load results: {ex.Message}", "Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
                StatusText.Text = "Failed to load results";
            }
        }
        
        private void UpdateStatusCounts()
        {
            TotalCountText.Text = results.Count.ToString();
            SelectedCountText.Text = results.Count(r => r.IsSelected).ToString();
        }
        
        private void ExportSelected_Click(object sender, RoutedEventArgs e)
        {
            var selectedResults = results.Where(r => r.IsSelected).ToList();
            if (selectedResults.Count == 0)
            {
                MessageBox.Show("Please select results to export.", "No Selection", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            
            var saveDialog = new SaveFileDialog
            {
                Filter = "CSV files (*.csv)|*.csv|JSON files (*.json)|*.json|Excel files (*.xlsx)|*.xlsx",
                Title = "Export Selected Results"
            };
            
            if (saveDialog.ShowDialog() == true)
            {
                try
                {
                    ExportResults(selectedResults, saveDialog.FileName);
                    MessageBox.Show($"Results exported to: {saveDialog.FileName}", "Export Complete", 
                                   MessageBoxButton.OK, MessageBoxImage.Information);
                }
                catch (Exception ex)
                {
                    MessageBox.Show($"Export failed: {ex.Message}", "Export Error", 
                                   MessageBoxButton.OK, MessageBoxImage.Error);
                }
            }
        }
        
        private void ExportResults(List<ResultViewModel> resultsToExport, string filePath)
        {
            string extension = Path.GetExtension(filePath).ToLower();
            
            switch (extension)
            {
                case ".csv":
                    ExportToCsv(resultsToExport, filePath);
                    break;
                case ".json":
                    ExportToJson(resultsToExport, filePath);
                    break;
                case ".xlsx":
                    ExportToExcel(resultsToExport, filePath);
                    break;
                default:
                    throw new ArgumentException("Unsupported file format");
            }
        }
        
        private void ExportToCsv(List<ResultViewModel> resultsToExport, string filePath)
        {
            using (var writer = new StreamWriter(filePath))
            {
                // Write header
                writer.WriteLine("URL,Title,Status,Response Code,Emails,Links,Source,Timestamp,Description");
                
                // Write data
                foreach (var result in resultsToExport)
                {
                    var emails = string.Join("; ", result.CrawlResult.Emails ?? new List<string>());
                    var links = string.Join("; ", result.CrawlResult.Links ?? new List<string>());
                    var description = (result.CrawlResult.Description ?? "").Replace("\"", "\"\"");
                    
                    writer.WriteLine($"\"{result.Url}\",\"{result.Title}\",\"{result.StatusText}\"," +
                                   $"{result.CrawlResult.ResponseCode},\"{emails}\",\"{links}\"," +
                                   $"\"{result.Source}\",\"{result.FormattedTimestamp}\",\"{description}\"");
                }
            }
        }
        
        private void ExportToJson(List<ResultViewModel> resultsToExport, string filePath)
        {
            var exportData = resultsToExport.Select(r => new
            {
                Url = r.Url,
                Title = r.Title,
                Status = r.StatusText,
                ResponseCode = r.CrawlResult.ResponseCode,
                Emails = r.CrawlResult.Emails,
                Links = r.CrawlResult.Links,
                Source = r.Source,
                Timestamp = r.CrawlResult.Timestamp,
                Description = r.CrawlResult.Description,
                Content = r.CrawlResult.Content,
                Metadata = r.CrawlResult.Metadata
            }).ToList();
            
            string json = Newtonsoft.Json.JsonConvert.SerializeObject(exportData, Newtonsoft.Json.Formatting.Indented);
            File.WriteAllText(filePath, json);
        }
        
        private void ExportToExcel(List<ResultViewModel> resultsToExport, string filePath)
        {
            // For Excel export, we'll create a CSV file with .xlsx extension
            // In a full implementation, you would use a library like EPPlus
            ExportToCsv(resultsToExport, filePath);
        }
        
        private void ViewDetails_Click(object sender, RoutedEventArgs e)
        {
            var selectedResult = ResultsDataGrid.SelectedItem as ResultViewModel;
            if (selectedResult == null)
            {
                MessageBox.Show("Please select a result to view details.", "No Selection", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            
            var detailsWindow = new ResultDetailsWindow(selectedResult.CrawlResult);
            detailsWindow.Owner = this;
            detailsWindow.ShowDialog();
        }
        
        private void OpenUrl_Click(object sender, RoutedEventArgs e)
        {
            var selectedResult = ResultsDataGrid.SelectedItem as ResultViewModel;
            if (selectedResult == null)
            {
                MessageBox.Show("Please select a result to open.", "No Selection", 
                               MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            
            try
            {
                // Warning about opening .onion URLs
                var result = MessageBox.Show(
                    $"You are about to open a dark web URL:\n{selectedResult.Url}\n\n" +
                    "This will open in your default browser. Make sure you have Tor Browser configured.\n\n" +
                    "Continue?", "Open Dark Web URL", 
                    MessageBoxButton.YesNo, MessageBoxImage.Warning);
                
                if (result == MessageBoxResult.Yes)
                {
                    Process.Start(selectedResult.Url);
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show($"Failed to open URL: {ex.Message}", "Error", 
                               MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }
        
        private async void Refresh_Click(object sender, RoutedEventArgs e)
        {
            await LoadResults();
        }
        
        private void ClearAll_Click(object sender, RoutedEventArgs e)
        {
            var result = MessageBox.Show(
                "This will clear all results from the display (database will not be affected).\n\nContinue?", 
                "Clear Results", MessageBoxButton.YesNo, MessageBoxImage.Question);
            
            if (result == MessageBoxResult.Yes)
            {
                results.Clear();
                UpdateStatusCounts();
                StatusText.Text = "Results cleared";
            }
        }
        
        private void ResultsDataGrid_SelectionChanged(object sender, SelectionChangedEventArgs e)
        {
            UpdateStatusCounts();
        }
    }
    
    // Simple details window for individual results
    public class ResultDetailsWindow : Window
    {
        public ResultDetailsWindow(CrawlResult result)
        {
            Title = $"Details - {result.Url}";
            Width = 800;
            Height = 600;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(0x25, 0x25, 0x26));
            
            var scrollViewer = new ScrollViewer();
            var stackPanel = new StackPanel { Margin = new Thickness(20) };
            
            // Add details
            AddDetailItem(stackPanel, "URL:", result.Url);
            AddDetailItem(stackPanel, "Title:", result.Title ?? "N/A");
            AddDetailItem(stackPanel, "Description:", result.Description ?? "N/A");
            AddDetailItem(stackPanel, "Status:", result.IsActive ? "Active" : "Inactive");
            AddDetailItem(stackPanel, "Response Code:", result.ResponseCode.ToString());
            AddDetailItem(stackPanel, "Source:", result.Source ?? "Unknown");
            AddDetailItem(stackPanel, "Timestamp:", result.Timestamp.ToString("yyyy-MM-dd HH:mm:ss"));
            
            if (result.Emails?.Count > 0)
            {
                AddDetailItem(stackPanel, "Emails:", string.Join("\n", result.Emails));
            }
            
            if (result.Links?.Count > 0)
            {
                AddDetailItem(stackPanel, "Links:", string.Join("\n", result.Links.Take(10)));
                if (result.Links.Count > 10)
                {
                    AddDetailItem(stackPanel, "", $"... and {result.Links.Count - 10} more links");
                }
            }
            
            if (!string.IsNullOrEmpty(result.Content))
            {
                AddDetailItem(stackPanel, "Content Preview:", result.Content.Substring(0, Math.Min(500, result.Content.Length)) + "...");
            }
            
            scrollViewer.Content = stackPanel;
            Content = scrollViewer;
        }
        
        private void AddDetailItem(StackPanel parent, string label, string value)
        {
            if (string.IsNullOrEmpty(value)) return;
            
            var labelBlock = new TextBlock
            {
                Text = label,
                FontWeight = FontWeights.Bold,
                Foreground = System.Windows.Media.Brushes.White,
                Margin = new Thickness(0, 10, 0, 5)
            };
            parent.Children.Add(labelBlock);
            
            var valueBlock = new TextBlock
            {
                Text = value,
                Foreground = System.Windows.Media.Brushes.LightGray,
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 0, 0, 5)
            };
            parent.Children.Add(valueBlock);
        }
    }
}
