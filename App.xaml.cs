using System;
using System.Windows;

namespace VireonIntel
{
    /// <summary>
    /// Interaction logic for App.xaml
    /// </summary>
    public partial class App : Application
    {
        protected override void OnStartup(StartupEventArgs e)
        {
            base.OnStartup(e);
            
            // Set up global exception handling
            AppDomain.CurrentDomain.UnhandledException += CurrentDomain_UnhandledException;
            DispatcherUnhandledException += App_DispatcherUnhandledException;
            
            // Initialize application
            InitializeApplication();
        }
        
        private void InitializeApplication()
        {
            // Create application directories
            string appDataPath = System.IO.Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), 
                "VireonIntel"
            );
            
            System.IO.Directory.CreateDirectory(appDataPath);
            System.IO.Directory.CreateDirectory(System.IO.Path.Combine(appDataPath, "Database"));
            System.IO.Directory.CreateDirectory(System.IO.Path.Combine(appDataPath, "Logs"));
            System.IO.Directory.CreateDirectory(System.IO.Path.Combine(appDataPath, "Reports"));
            System.IO.Directory.CreateDirectory(System.IO.Path.Combine(appDataPath, "Screenshots"));
            System.IO.Directory.CreateDirectory(System.IO.Path.Combine(appDataPath, "Config"));
        }
        
        private void CurrentDomain_UnhandledException(object sender, UnhandledExceptionEventArgs e)
        {
            LogException(e.ExceptionObject as Exception);
            MessageBox.Show("A critical error occurred. Please check the logs.", "Critical Error", 
                           MessageBoxButton.OK, MessageBoxImage.Error);
        }
        
        private void App_DispatcherUnhandledException(object sender, System.Windows.Threading.DispatcherUnhandledExceptionEventArgs e)
        {
            LogException(e.Exception);
            MessageBox.Show($"An error occurred: {e.Exception.Message}", "Error", 
                           MessageBoxButton.OK, MessageBoxImage.Error);
            e.Handled = true;
        }
        
        private void LogException(Exception ex)
        {
            if (ex == null) return;
            
            try
            {
                string logPath = System.IO.Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    "VireonIntel", "Logs", $"error_{DateTime.Now:yyyyMMdd}.log"
                );
                
                string logEntry = $"[{DateTime.Now:yyyy-MM-dd HH:mm:ss}] {ex.Message}\n{ex.StackTrace}\n\n";
                System.IO.File.AppendAllText(logPath, logEntry);
            }
            catch
            {
                // Ignore logging errors
            }
        }
    }
}
