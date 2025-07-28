/**
 * Dashboard-specific functionality for Vireon-INTEL
 * Handles dashboard widgets, charts, and real-time updates
 */

class DashboardManager {
    constructor() {
        this.charts = {};
        this.refreshInterval = null;
        this.lastUpdateTime = null;
        
        this.init();
    }
    
    init() {
        this.setupDashboardEventListeners();
        this.loadDashboardData();
        this.startAutoRefresh();
    }
    
    setupDashboardEventListeners() {
        // Auto-refresh toggle
        const autoRefreshToggle = document.getElementById('autoRefresh');
        if (autoRefreshToggle) {
            autoRefreshToggle.addEventListener('change', (e) => {
                if (e.target.checked) {
                    this.startAutoRefresh();
                } else {
                    this.stopAutoRefresh();
                }
            });
        }
        
        // Manual refresh button
        const refreshDashboardBtn = document.getElementById('refreshDashboard');
        if (refreshDashboardBtn) {
            refreshDashboardBtn.addEventListener('click', () => {
                this.loadDashboardData();
            });
        }
        
        // Time range selector
        const timeRangeSelect = document.getElementById('timeRange');
        if (timeRangeSelect) {
            timeRangeSelect.addEventListener('change', () => {
                this.loadDashboardData();
            });
        }
    }
    
    async loadDashboardData() {
        try {
            this.showDashboardLoading(true);
            
            await Promise.all([
                this.loadStatisticsWithTrends(),
                this.loadInvestigationTrends(),
                this.loadTopDomains(),
                this.loadRecentAlerts(),
                this.loadSystemHealth()
            ]);
            
            this.lastUpdateTime = new Date();
            this.updateLastRefreshTime();
            
        } catch (error) {
            console.error('Error loading dashboard data:', error);
            app.showNotification('Failed to load dashboard data', 'error');
        } finally {
            this.showDashboardLoading(false);
        }
    }
    
    async loadStatisticsWithTrends() {
        try {
            const response = await fetch('/api/statistics/trends');
            if (response.ok) {
                const data = await response.json();
                this.updateStatisticsWithTrends(data);
            }
        } catch (error) {
            console.error('Error loading statistics trends:', error);
        }
    }
    
    updateStatisticsWithTrends(data) {
        const stats = data.current || {};
        const trends = data.trends || {};
        
        // Update basic stats
        app.updateStatisticsDisplay(stats);
        
        // Add trend indicators
        this.addTrendIndicators('totalInvestigations', trends.investigations_change);
        this.addTrendIndicators('totalSites', trends.sites_change);
        this.addTrendIndicators('totalEmails', trends.emails_change);
        this.addTrendIndicators('activeSites', trends.active_sites_change);
    }
    
    addTrendIndicators(elementId, changePercent) {
        const element = document.getElementById(elementId);
        if (!element || changePercent === undefined) return;
        
        const parent = element.closest('.stat-card');
        if (!parent) return;
        
        // Remove existing trend indicator
        const existingTrend = parent.querySelector('.trend-indicator');
        if (existingTrend) {
            existingTrend.remove();
        }
        
        // Add new trend indicator
        const trendElement = document.createElement('div');
        trendElement.className = 'trend-indicator';
        
        const isPositive = changePercent > 0;
        const icon = isPositive ? 'fa-arrow-up' : changePercent < 0 ? 'fa-arrow-down' : 'fa-minus';
        const colorClass = isPositive ? 'trend-up' : changePercent < 0 ? 'trend-down' : 'trend-neutral';
        
        trendElement.innerHTML = `
            <i class="fas ${icon}"></i>
            <span>${Math.abs(changePercent).toFixed(1)}%</span>
        `;
        trendElement.className += ` ${colorClass}`;
        
        parent.appendChild(trendElement);
    }
    
    async loadInvestigationTrends() {
        try {
            const response = await fetch('/api/investigations/trends');
            if (response.ok) {
                const data = await response.json();
                this.updateInvestigationTrendsChart(data);
            }
        } catch (error) {
            console.error('Error loading investigation trends:', error);
        }
    }
    
    updateInvestigationTrendsChart(data) {
        const chartContainer = document.getElementById('investigationTrendsChart');
        if (!chartContainer) return;
        
        // Destroy existing chart
        if (this.charts.investigationTrends) {
            this.charts.investigationTrends.destroy();
        }
        
        const ctx = chartContainer.getContext('2d');
        
        this.charts.investigationTrends = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.labels || [],
                datasets: [{
                    label: 'Investigations',
                    data: data.investigations || [],
                    borderColor: '#1e3c72',
                    backgroundColor: 'rgba(30, 60, 114, 0.1)',
                    fill: true,
                    tension: 0.4
                }, {
                    label: 'Completed',
                    data: data.completed || [],
                    borderColor: '#4CAF50',
                    backgroundColor: 'rgba(76, 175, 80, 0.1)',
                    fill: true,
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top'
                    },
                    title: {
                        display: true,
                        text: 'Investigation Trends (Last 30 Days)'
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            stepSize: 1
                        }
                    }
                }
            }
        });
    }
    
    async loadTopDomains() {
        try {
            const response = await fetch('/api/analytics/top-domains');
            if (response.ok) {
                const data = await response.json();
                this.updateTopDomainsChart(data);
            }
        } catch (error) {
            console.error('Error loading top domains:', error);
        }
    }
    
    updateTopDomainsChart(data) {
        const chartContainer = document.getElementById('topDomainsChart');
        if (!chartContainer) return;
        
        // Destroy existing chart
        if (this.charts.topDomains) {
            this.charts.topDomains.destroy();
        }
        
        const ctx = chartContainer.getContext('2d');
        
        this.charts.topDomains = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: data.labels || [],
                datasets: [{
                    data: data.values || [],
                    backgroundColor: [
                        '#1e3c72',
                        '#2a5298',
                        '#4CAF50',
                        '#2196F3',
                        '#ff9800',
                        '#f44336',
                        '#9c27b0',
                        '#607d8b'
                    ],
                    borderWidth: 2,
                    borderColor: '#ffffff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right'
                    },
                    title: {
                        display: true,
                        text: 'Top Discovered Domains'
                    }
                }
            }
        });
    }
    
    async loadRecentAlerts() {
        try {
            const response = await fetch('/api/alerts/recent');
            if (response.ok) {
                const alerts = await response.json();
                this.updateRecentAlertsDisplay(alerts);
            }
        } catch (error) {
            console.error('Error loading recent alerts:', error);
        }
    }
    
    updateRecentAlertsDisplay(alerts) {
        const container = document.getElementById('recentAlerts');
        if (!container) return;
        
        if (!alerts || alerts.length === 0) {
            container.innerHTML = `
                <div class="alert-placeholder">
                    <i class="fas fa-shield-alt"></i>
                    <p>No recent alerts</p>
                    <small>All systems operating normally</small>
                </div>
            `;
            return;
        }
        
        container.innerHTML = alerts.map(alert => `
            <div class="alert-item alert-${alert.severity}">
                <div class="alert-icon">
                    <i class="fas ${this.getAlertIcon(alert.type)}"></i>
                </div>
                <div class="alert-content">
                    <div class="alert-title">${app.escapeHtml(alert.title)}</div>
                    <div class="alert-message">${app.escapeHtml(alert.message)}</div>
                    <div class="alert-time">${app.formatDate(alert.created_at)}</div>
                </div>
                <div class="alert-actions">
                    <button class="btn btn-sm" onclick="dashboard.dismissAlert(${alert.id})">
                        <i class="fas fa-times"></i>
                    </button>
                </div>
            </div>
        `).join('');
    }
    
    getAlertIcon(alertType) {
        const icons = {
            'security': 'fa-shield-alt',
            'error': 'fa-exclamation-circle',
            'warning': 'fa-exclamation-triangle',
            'info': 'fa-info-circle',
            'success': 'fa-check-circle'
        };
        
        return icons[alertType] || 'fa-bell';
    }
    
    async loadSystemHealth() {
        try {
            const response = await fetch('/api/system/health');
            if (response.ok) {
                const health = await response.json();
                this.updateSystemHealthDisplay(health);
            }
        } catch (error) {
            console.error('Error loading system health:', error);
        }
    }
    
    updateSystemHealthDisplay(health) {
        const container = document.getElementById('systemHealth');
        if (!container) return;
        
        const services = health.services || {};
        const metrics = health.metrics || {};
        
        container.innerHTML = `
            <div class="health-overview">
                <div class="health-score">
                    <div class="score-circle ${this.getHealthScoreClass(health.overall_score)}">
                        <span class="score-value">${health.overall_score || 0}%</span>
                        <span class="score-label">System Health</span>
                    </div>
                </div>
                
                <div class="health-services">
                    <h4>Service Status</h4>
                    <div class="service-list">
                        ${Object.entries(services).map(([service, status]) => `
                            <div class="service-item">
                                <span class="service-name">${service}</span>
                                <span class="service-status status-${status}">
                                    <i class="fas ${status === 'healthy' ? 'fa-check-circle' : 'fa-exclamation-circle'}"></i>
                                    ${status}
                                </span>
                            </div>
                        `).join('')}
                    </div>
                </div>
                
                <div class="health-metrics">
                    <h4>System Metrics</h4>
                    <div class="metrics-grid">
                        <div class="metric-item">
                            <span class="metric-label">CPU Usage</span>
                            <div class="metric-bar">
                                <div class="metric-fill" style="width: ${metrics.cpu_usage || 0}%"></div>
                            </div>
                            <span class="metric-value">${metrics.cpu_usage || 0}%</span>
                        </div>
                        <div class="metric-item">
                            <span class="metric-label">Memory Usage</span>
                            <div class="metric-bar">
                                <div class="metric-fill" style="width: ${metrics.memory_usage || 0}%"></div>
                            </div>
                            <span class="metric-value">${metrics.memory_usage || 0}%</span>
                        </div>
                        <div class="metric-item">
                            <span class="metric-label">Disk Usage</span>
                            <div class="metric-bar">
                                <div class="metric-fill" style="width: ${metrics.disk_usage || 0}%"></div>
                            </div>
                            <span class="metric-value">${metrics.disk_usage || 0}%</span>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }
    
    getHealthScoreClass(score) {
        if (score >= 90) return 'excellent';
        if (score >= 75) return 'good';
        if (score >= 50) return 'fair';
        return 'poor';
    }
    
    async dismissAlert(alertId) {
        try {
            const response = await fetch(`/api/alerts/${alertId}/dismiss`, {
                method: 'POST'
            });
            
            if (response.ok) {
                // Remove alert from display
                const alertElement = document.querySelector(`[data-alert-id="${alertId}"]`);
                if (alertElement) {
                    alertElement.remove();
                }
                
                app.showNotification('Alert dismissed', 'success');
            }
        } catch (error) {
            console.error('Error dismissing alert:', error);
            app.showNotification('Failed to dismiss alert', 'error');
        }
    }
    
    startAutoRefresh() {
        this.stopAutoRefresh(); // Clear any existing interval
        
        this.refreshInterval = setInterval(() => {
            this.loadDashboardData();
        }, 30000); // Refresh every 30 seconds
    }
    
    stopAutoRefresh() {
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }
    
    showDashboardLoading(show) {
        const loadingElements = document.querySelectorAll('.dashboard-loading');
        loadingElements.forEach(element => {
            element.style.display = show ? 'block' : 'none';
        });
        
        const contentElements = document.querySelectorAll('.dashboard-content');
        contentElements.forEach(element => {
            element.style.opacity = show ? '0.5' : '1';
        });
    }
    
    updateLastRefreshTime() {
        const timeElement = document.getElementById('lastRefreshTime');
        if (timeElement && this.lastUpdateTime) {
            timeElement.textContent = `Last updated: ${this.lastUpdateTime.toLocaleTimeString()}`;
        }
    }
    
    // Export functionality
    async exportDashboardData() {
        try {
            const response = await fetch('/api/dashboard/export');
            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `vireon_intel_dashboard_${new Date().toISOString().split('T')[0]}.json`;
                a.click();
                window.URL.revokeObjectURL(url);
                
                app.showNotification('Dashboard data exported successfully', 'success');
            }
        } catch (error) {
            console.error('Error exporting dashboard data:', error);
            app.showNotification('Failed to export dashboard data', 'error');
        }
    }
    
    // Real-time updates
    initializeRealTimeUpdates() {
        if (typeof EventSource !== 'undefined') {
            const eventSource = new EventSource('/api/events/stream');
            
            eventSource.onmessage = (event) => {
                const data = JSON.parse(event.data);
                this.handleRealTimeUpdate(data);
            };
            
            eventSource.onerror = (error) => {
                console.error('EventSource error:', error);
                eventSource.close();
            };
            
            // Store reference for cleanup
            this.eventSource = eventSource;
        }
    }
    
    handleRealTimeUpdate(data) {
        switch (data.type) {
            case 'investigation_completed':
                this.loadDashboardData();
                app.showNotification(`Investigation "${data.query}" completed`, 'success');
                break;
                
            case 'new_alert':
                this.loadRecentAlerts();
                break;
                
            case 'system_health_change':
                this.loadSystemHealth();
                break;
                
            default:
                console.log('Unknown real-time update:', data);
        }
    }
    
    cleanup() {
        this.stopAutoRefresh();
        
        if (this.eventSource) {
            this.eventSource.close();
        }
        
        // Destroy charts
        Object.values(this.charts).forEach(chart => {
            if (chart && typeof chart.destroy === 'function') {
                chart.destroy();
            }
        });
        
        this.charts = {};
    }
}

// Initialize dashboard manager
let dashboard;

document.addEventListener('DOMContentLoaded', () => {
    dashboard = new DashboardManager();
});

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    if (dashboard) {
        dashboard.cleanup();
    }
});

// Add dashboard-specific styles
const dashboardStyles = `
<style>
.trend-indicator {
    position: absolute;
    top: 10px;
    right: 10px;
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 0.75rem;
    font-weight: 600;
    padding: 4px 8px;
    border-radius: 12px;
}

.trend-up {
    background-color: rgba(76, 175, 80, 0.1);
    color: #4CAF50;
}

.trend-down {
    background-color: rgba(244, 67, 54, 0.1);
    color: #f44336;
}

.trend-neutral {
    background-color: rgba(158, 158, 158, 0.1);
    color: #9e9e9e;
}

.chart-container {
    position: relative;
    height: 300px;
    margin: 20px 0;
}

.alert-placeholder {
    text-align: center;
    padding: 40px 20px;
    color: var(--text-secondary);
}

.alert-placeholder i {
    font-size: 2rem;
    margin-bottom: 15px;
    color: var(--success-color);
}

.alert-item {
    display: flex;
    align-items: flex-start;
    gap: 15px;
    padding: 15px;
    border-radius: var(--border-radius);
    margin-bottom: 10px;
    border-left: 4px solid;
}

.alert-item.alert-error {
    background-color: rgba(244, 67, 54, 0.1);
    border-color: #f44336;
}

.alert-item.alert-warning {
    background-color: rgba(255, 152, 0, 0.1);
    border-color: #ff9800;
}

.alert-item.alert-info {
    background-color: rgba(33, 150, 243, 0.1);
    border-color: #2196F3;
}

.alert-icon {
    font-size: 1.2rem;
    width: 24px;
    text-align: center;
}

.alert-content {
    flex-grow: 1;
}

.alert-title {
    font-weight: 600;
    margin-bottom: 5px;
}

.alert-message {
    font-size: 0.9rem;
    color: var(--text-secondary);
    margin-bottom: 5px;
}

.alert-time {
    font-size: 0.8rem;
    color: var(--text-muted);
}

.alert-actions {
    display: flex;
    gap: 10px;
}

.btn-sm {
    padding: 6px 10px;
    font-size: 0.8rem;
    min-width: auto;
}

.health-overview {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 30px;
    align-items: start;
}

.health-score {
    text-align: center;
}

.score-circle {
    width: 120px;
    height: 120px;
    border-radius: 50%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    border: 8px solid;
    position: relative;
}

.score-circle.excellent {
    border-color: #4CAF50;
    background-color: rgba(76, 175, 80, 0.1);
}

.score-circle.good {
    border-color: #8BC34A;
    background-color: rgba(139, 195, 74, 0.1);
}

.score-circle.fair {
    border-color: #ff9800;
    background-color: rgba(255, 152, 0, 0.1);
}

.score-circle.poor {
    border-color: #f44336;
    background-color: rgba(244, 67, 54, 0.1);
}

.score-value {
    font-size: 1.8rem;
    font-weight: 700;
    color: var(--primary-color);
}

.score-label {
    font-size: 0.8rem;
    color: var(--text-secondary);
    margin-top: 5px;
}

.health-services,
.health-metrics {
    margin-bottom: 25px;
}

.health-services h4,
.health-metrics h4 {
    margin-bottom: 15px;
    color: var(--primary-color);
}

.service-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.service-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 10px 15px;
    background: var(--bg-secondary);
    border-radius: var(--border-radius);
}

.service-status {
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 0.9rem;
    font-weight: 600;
    text-transform: capitalize;
}

.service-status.status-healthy {
    color: #4CAF50;
}

.service-status.status-unhealthy {
    color: #f44336;
}

.metrics-grid {
    display: flex;
    flex-direction: column;
    gap: 15px;
}

.metric-item {
    display: flex;
    align-items: center;
    gap: 15px;
}

.metric-label {
    min-width: 100px;
    font-size: 0.9rem;
    color: var(--text-secondary);
}

.metric-bar {
    flex-grow: 1;
    height: 8px;
    background-color: var(--bg-secondary);
    border-radius: 4px;
    overflow: hidden;
}

.metric-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--success-color), var(--warning-color));
    transition: width 0.5s ease;
}

.metric-value {
    min-width: 40px;
    text-align: right;
    font-weight: 600;
    font-size: 0.9rem;
}

.dashboard-loading {
    display: none;
}

.dashboard-content {
    transition: opacity 0.3s ease;
}

@media (max-width: 768px) {
    .health-overview {
        grid-template-columns: 1fr;
        gap: 20px;
    }
    
    .score-circle {
        width: 100px;
        height: 100px;
        margin: 0 auto;
    }
    
    .score-value {
        font-size: 1.5rem;
    }
    
    .metric-item {
        flex-direction: column;
        align-items: stretch;
        gap: 8px;
    }
    
    .metric-label {
        min-width: auto;
    }
    
    .metric-value {
        text-align: left;
    }
}
</style>
`;

// Inject dashboard-specific styles
document.head.insertAdjacentHTML('beforeend', dashboardStyles);
