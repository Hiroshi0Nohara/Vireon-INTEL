/**
 * Vireon-INTEL Main Application JavaScript
 * Handles navigation, API calls, and core functionality
 */

class VireonIntel {
    constructor() {
        this.currentSection = 'dashboard';
        this.investigations = [];
        this.torStatus = 'unknown';
        this.aiConfig = null;
        
        this.init();
    }
    
    init() {
        this.setupEventListeners();
        this.loadInitialData();
        this.checkSystemStatus();
        
        // Initialize with dashboard
        this.showSection('dashboard');
    }
    
    setupEventListeners() {
        // Navigation
        document.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                const section = link.getAttribute('href').substring(1);
                this.showSection(section);
            });
        });
        
        // Quick investigation form
        const quickForm = document.getElementById('quickInvestigationForm');
        if (quickForm) {
            quickForm.addEventListener('submit', (e) => {
                e.preventDefault();
                this.startQuickInvestigation();
            });
        }
        
        // New investigation button
        const newInvestigationBtn = document.getElementById('newInvestigationBtn');
        if (newInvestigationBtn) {
            newInvestigationBtn.addEventListener('click', () => {
                this.showNewInvestigationModal();
            });
        }
        
        // Refresh investigations
        const refreshBtn = document.getElementById('refreshInvestigations');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                this.loadInvestigations();
            });
        }
        
        // AI config form
        const aiConfigForm = document.getElementById('aiConfigForm');
        if (aiConfigForm) {
            aiConfigForm.addEventListener('submit', (e) => {
                e.preventDefault();
                this.saveAIConfig();
            });
        }
        // Local search / seeds
        const lsf = document.getElementById('localSearchForm');
        if (lsf) lsf.addEventListener('submit', e => { e.preventDefault(); this.localSearch(); });
        const lsb = document.getElementById('loadSeedsBtn');
        if (lsb) lsb.addEventListener('click', () => this.loadSeeds());
        const rdb = document.getElementById('refreshDirectoryBtn');
        if (rdb) rdb.addEventListener('click', () => this.loadDirectory());
        // Monitoring
        const mf = document.getElementById('monitorForm');
        if (mf) mf.addEventListener('submit', e => { e.preventDefault(); this.addMonitorKeyword(); });
        const rsb = document.getElementById('runScanBtn');
        if (rsb) rsb.addEventListener('click', () => this.runMonitorScan());
        const mrb = document.getElementById('markReadBtn');
        if (mrb) mrb.addEventListener('click', () => this.markAlertsRead());
        // IOC
        const iocb = document.getElementById('extractIocsBtn');
        if (iocb) iocb.addEventListener('click', () => this.extractIocs());
        // License
        const lf = document.getElementById('licenseForm');
        if (lf) lf.addEventListener('submit', e => { e.preventDefault(); this.activateLicense(); });
        // Deep research
        const rsf = document.getElementById('researchForm');
        if (rsf) rsf.addEventListener('submit', e => { e.preventDefault(); this.runResearch(); });
        
        // Settings tabs
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                this.switchTab(btn.dataset.tab);
            });
        });
        
        // New Tor identity
        const newIdentityBtn = document.getElementById('newTorIdentity');
        if (newIdentityBtn) {
            newIdentityBtn.addEventListener('click', () => {
                this.requestNewTorIdentity();
            });
        }
        
        // Modal close
        document.querySelectorAll('.modal-close').forEach(btn => {
            btn.addEventListener('click', () => {
                this.closeModal();
            });
        });
        
        // Click outside modal to close
        document.addEventListener('click', (e) => {
            if (e.target.classList.contains('modal')) {
                this.closeModal();
            }
        });
        
        // Investigation filters
        const statusFilter = document.getElementById('statusFilter');
        const searchFilter = document.getElementById('searchFilter');
        
        if (statusFilter) {
            statusFilter.addEventListener('change', () => this.filterInvestigations());
        }
        
        if (searchFilter) {
            searchFilter.addEventListener('input', () => this.filterInvestigations());
        }
    }
    
    async loadInitialData() {
        try {
            await Promise.all([
                this.loadStatistics(),
                this.loadRecentActivity(),
                this.loadInvestigations(),
                this.loadAIConfig(),
                this.loadToolStatus(),
                this.loadLocalStats(),
                this.loadDirectory(),
                this.loadMonitorKeywords(),
                this.loadMonitorAlerts(),
                this.loadLicenseStatus(),
                this.loadResearchHistory()
            ]);
        } catch (error) {
            console.error('Error loading initial data:', error);
            this.showNotification('Error loading application data', 'error');
        }
    }
    
    async checkSystemStatus() {
        try {
            const response = await fetch('/api/status');
            const status = await response.json();
            
            this.updateSystemStatus(status);
            
            // Check Tor status
            await this.checkTorStatus();
            
        } catch (error) {
            console.error('Error checking system status:', error);
            this.updateSystemStatus({ status: 'error' });
        }
    }
    
    async checkTorStatus() {
        try {
            const response = await fetch('/api/tor/status');
            const torStatus = await response.json();
            
            this.torStatus = torStatus.connected ? 'connected' : 'disconnected';
            this.updateTorStatusDisplay(torStatus);
            
        } catch (error) {
            console.error('Error checking Tor status:', error);
            this.torStatus = 'error';
            this.updateTorStatusDisplay({ connected: false, error: error.message });
        }
    }
    
    updateSystemStatus(status) {
        const statusIndicator = document.getElementById('torStatus');
        if (statusIndicator) {
            const icon = statusIndicator.querySelector('i');
            const text = statusIndicator.querySelector('span');
            
            if (status.status === 'online') {
                statusIndicator.className = 'status-indicator connected';
                text.textContent = 'System Online';
            } else {
                statusIndicator.className = 'status-indicator disconnected';
                text.textContent = 'System Error';
            }
        }
    }
    
    updateTorStatusDisplay(torStatus) {
        const torStatusElement = document.getElementById('torConnectionStatus');
        const torDetailsElement = document.getElementById('torDetails');
        
        if (torStatusElement) {
            const icon = torStatusElement.querySelector('i');
            const text = torStatusElement.querySelector('span');
            
            if (torStatus.connected) {
                torStatusElement.className = 'status-indicator connected';
                text.textContent = 'Connected';
                
                if (torDetailsElement) {
                    torDetailsElement.innerHTML = `
                        <p><strong>Status:</strong> Connected to Tor network</p>
                        <p><strong>Current IP:</strong> ${torStatus.ip_address || 'Unknown'}</p>
                        <p><strong>Circuit ID:</strong> ${torStatus.circuit_id || 'Unknown'}</p>
                    `;
                }
            } else {
                torStatusElement.className = 'status-indicator disconnected';
                text.textContent = 'Disconnected';
                
                if (torDetailsElement) {
                    torDetailsElement.innerHTML = `
                        <p><strong>Status:</strong> Not connected to Tor network</p>
                        <p><strong>Error:</strong> ${torStatus.error || 'Tor service may not be running'}</p>
                        <p>Please ensure Tor is installed and running.</p>
                    `;
                }
            }
        }
        
        // Update navbar Tor status
        const navTorStatus = document.querySelector('.nav-status .status-indicator');
        if (navTorStatus) {
            const icon = navTorStatus.querySelector('i');
            const text = navTorStatus.querySelector('span');
            
            if (torStatus.connected) {
                navTorStatus.className = 'status-indicator connected';
                text.textContent = 'Tor Connected';
            } else {
                navTorStatus.className = 'status-indicator disconnected';
                text.textContent = 'Tor Disconnected';
            }
        }
    }
    
    async loadStatistics() {
        try {
            const response = await fetch('/api/statistics');
            if (response.ok) {
                const stats = await response.json();
                this.updateStatisticsDisplay(stats);
            }
        } catch (error) {
            console.error('Error loading statistics:', error);
        }
    }
    
    updateStatisticsDisplay(stats) {
        const elements = {
            totalInvestigations: document.getElementById('totalInvestigations'),
            totalSites: document.getElementById('totalSites'),
            totalEmails: document.getElementById('totalEmails'),
            activeSites: document.getElementById('activeSites')
        };
        
        if (elements.totalInvestigations) {
            elements.totalInvestigations.textContent = stats.total_investigations || 0;
        }
        if (elements.totalSites) {
            elements.totalSites.textContent = stats.total_crawl_results || 0;
        }
        if (elements.totalEmails) {
            elements.totalEmails.textContent = stats.total_emails || 0;
        }
        if (elements.activeSites) {
            elements.activeSites.textContent = stats.active_sites || 0;
        }
    }
    
    async loadRecentActivity() {
        try {
            const response = await fetch('/api/investigations?limit=5');
            if (response.ok) {
                const investigations = await response.json();
                this.updateRecentActivityDisplay(investigations);
            }
        } catch (error) {
            console.error('Error loading recent activity:', error);
        }
    }
    
    updateRecentActivityDisplay(investigations) {
        const container = document.getElementById('recentActivity');
        if (!container) return;
        
        if (!investigations || investigations.length === 0) {
            container.innerHTML = `
                <div class="loading-placeholder">
                    <i class="fas fa-search"></i>
                    <p>No recent investigations found</p>
                </div>
            `;
            return;
        }
        
        container.innerHTML = investigations.map(inv => `
            <div class="activity-item" onclick="app.showInvestigationDetails(${inv.id})">
                <div class="activity-info">
                    <div class="activity-title">${this.escapeHtml(inv.query)}</div>
                    <div class="activity-meta">
                        ${this.formatDate(inv.created_at)} • ${inv.results_count || 0} results
                    </div>
                </div>
                <div class="activity-status status-${inv.status}">
                    ${inv.status}
                </div>
            </div>
        `).join('');
    }
    
    async loadInvestigations() {
        try {
            const response = await fetch('/api/investigations');
            if (response.ok) {
                const investigations = await response.json();
                this.investigations = investigations;
                this.updateInvestigationsDisplay(investigations);
            }
        } catch (error) {
            console.error('Error loading investigations:', error);
        }
    }
    
    updateInvestigationsDisplay(investigations) {
        const container = document.getElementById('investigationsList');
        if (!container) return;
        
        if (!investigations || investigations.length === 0) {
            container.innerHTML = `
                <div class="loading-placeholder">
                    <i class="fas fa-search"></i>
                    <p>No investigations found</p>
                    <button class="btn btn-primary" onclick="app.showNewInvestigationModal()">
                        <i class="fas fa-plus"></i>
                        Start Your First Investigation
                    </button>
                </div>
            `;
            return;
        }
        
        container.innerHTML = investigations.map(inv => `
            <div class="investigation-item" onclick="app.showInvestigationDetails(${inv.id})">
                <div class="investigation-header">
                    <div>
                        <div class="investigation-title">${this.escapeHtml(inv.query)}</div>
                        <div class="investigation-query">
                            ${inv.refined_query ? this.escapeHtml(inv.refined_query) : 'Original query'}
                        </div>
                    </div>
                    <div class="activity-status status-${inv.status}">
                        ${inv.status}
                    </div>
                </div>
                <div class="investigation-meta">
                    <div class="meta-item">
                        <div class="meta-label">Created</div>
                        <div class="meta-value">${this.formatDate(inv.created_at)}</div>
                    </div>
                    <div class="meta-item">
                        <div class="meta-label">Results</div>
                        <div class="meta-value">${inv.results_count || 0}</div>
                    </div>
                    <div class="meta-item">
                        <div class="meta-label">Status</div>
                        <div class="meta-value">${inv.status}</div>
                    </div>
                    <div class="meta-item">
                        <div class="meta-label">Duration</div>
                        <div class="meta-value">${this.calculateDuration(inv.created_at, inv.completed_at)}</div>
                    </div>
                </div>
            </div>
        `).join('');
    }
    
    async loadAIConfig() {
        try {
            const response = await fetch('/api/ai/config');
            if (response.ok) {
                const config = await response.json();
                this.aiConfig = config;
                this.updateAIConfigDisplay(config);
            }
        } catch (error) {
            console.error('Error loading AI config:', error);
        }
    }
    
    updateAIConfigDisplay(config) {
        const elements = {
            provider: document.getElementById('aiProvider'),
            model: document.getElementById('aiModel'),
            baseUrl: document.getElementById('aiBaseUrl'),
            apiKey: document.getElementById('aiApiKey')
        };
        
        if (elements.provider) elements.provider.value = config.provider || 'openrouter';
        if (elements.model) elements.model.value = config.model_name || 'deepseek/deepseek-r1-0528:free';
        if (elements.baseUrl) elements.baseUrl.value = config.base_url || 'https://openrouter.ai/api/v1';
        if (elements.apiKey && config.api_key) elements.apiKey.placeholder = 'API key configured';
    }
    
    async loadToolStatus() {
        try {
            const response = await fetch('/api/tools');
            if (response.ok) {
                const tools = await response.json();
                this.updateToolStatusDisplay(tools);
            }
        } catch (error) {
            console.error('Error loading tool status:', error);
        }
    }
    
    updateToolStatusDisplay(tools) {
        // Update TORCH status specifically
        const torchStatus = document.getElementById('torchStatus');
        if (torchStatus) {
            torchStatus.textContent = this.torStatus === 'connected' ? 'Active' : 'Requires Tor';
            torchStatus.className = this.torStatus === 'connected' ? 'tool-status active' : 'tool-status inactive';
        }
    }
    
    filterInvestigations() {
        const statusFilter = document.getElementById('statusFilter').value;
        const searchFilter = document.getElementById('searchFilter').value.toLowerCase();
        
        let filtered = [...this.investigations];
        
        if (statusFilter) {
            filtered = filtered.filter(inv => inv.status === statusFilter);
        }
        
        if (searchFilter) {
            filtered = filtered.filter(inv => 
                inv.query.toLowerCase().includes(searchFilter) ||
                (inv.refined_query && inv.refined_query.toLowerCase().includes(searchFilter))
            );
        }
        
        this.updateInvestigationsDisplay(filtered);
    }
    
    async startQuickInvestigation() {
        const query = document.getElementById('queryInput').value.trim();
        const useAI = document.getElementById('useAI').checked;
        const takeScreenshots = document.getElementById('takeScreenshots').checked;
        const extractEmails = document.getElementById('extractEmails').checked;
        
        if (!query) {
            this.showNotification('Please enter a search query', 'warning');
            return;
        }
        
        const options = {
            use_ai: useAI,
            take_screenshots: takeScreenshots,
            extract_emails: extractEmails
        };
        
        try {
            this.showLoadingOverlay('Starting Investigation', 'AI is analyzing your query and preparing the search...');
            
            const response = await fetch('/api/investigate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    query: query,
                    options: options
                })
            });
            
            if (response.ok) {
                const result = await response.json();
                this.showNotification('Investigation started successfully!', 'success');
                
                // Clear form
                document.getElementById('queryInput').value = '';
                
                // Switch to investigations section
                this.showSection('investigations');
                
                // Start polling for updates
                this.pollInvestigationStatus(result.investigation_id);
                
            } else {
                const error = await response.json();
                throw new Error(error.error || 'Failed to start investigation');
            }
        } catch (error) {
            console.error('Error starting investigation:', error);
            this.showNotification(error.message, 'error');
        } finally {
            this.hideLoadingOverlay();
        }
    }
    
    async pollInvestigationStatus(investigationId) {
        const pollInterval = setInterval(async () => {
            try {
                const response = await fetch(`/api/investigations/${investigationId}`);
                if (response.ok) {
                    const investigation = await response.json();
                    
                    if (investigation.investigation.status === 'completed' || investigation.investigation.status === 'failed') {
                        clearInterval(pollInterval);
                        this.loadInvestigations(); // Refresh the list
                        
                        if (investigation.investigation.status === 'completed') {
                            this.showNotification('Investigation completed successfully!', 'success');
                        } else {
                            this.showNotification('Investigation failed', 'error');
                        }
                    }
                }
            } catch (error) {
                console.error('Error polling investigation status:', error);
                clearInterval(pollInterval);
            }
        }, 5000); // Poll every 5 seconds
        
        // Stop polling after 10 minutes
        setTimeout(() => {
            clearInterval(pollInterval);
        }, 600000);
    }
    
    async showInvestigationDetails(investigationId) {
        try {
            this.showLoadingOverlay('Loading Investigation', 'Fetching investigation details...');
            
            const response = await fetch(`/api/investigations/${investigationId}`);
            if (response.ok) {
                const data = await response.json();
                this.displayInvestigationModal(data);
            } else {
                throw new Error('Failed to load investigation details');
            }
        } catch (error) {
            console.error('Error loading investigation details:', error);
            this.showNotification('Failed to load investigation details', 'error');
        } finally {
            this.hideLoadingOverlay();
        }
    }
    
    displayInvestigationModal(data) {
        const modal = document.getElementById('investigationModal');
        const title = document.getElementById('modalTitle');
        const body = document.getElementById('modalBody');
        
        const investigation = data.investigation;
        const results = data.results || [];
        
        title.textContent = `Investigation: ${investigation.query}`;
        
        body.innerHTML = `
            <div class="investigation-details">
                <div class="detail-section">
                    <h3><i class="fas fa-info-circle"></i> Investigation Summary</h3>
                    <div class="detail-grid">
                        <div class="detail-item">
                            <label>Original Query:</label>
                            <span>${this.escapeHtml(investigation.query)}</span>
                        </div>
                        <div class="detail-item">
                            <label>Refined Query:</label>
                            <span>${investigation.refined_query ? this.escapeHtml(investigation.refined_query) : 'Not refined'}</span>
                        </div>
                        <div class="detail-item">
                            <label>Status:</label>
                            <span class="status-badge status-${investigation.status}">${investigation.status}</span>
                        </div>
                        <div class="detail-item">
                            <label>Results Found:</label>
                            <span>${investigation.results_count || 0}</span>
                        </div>
                        <div class="detail-item">
                            <label>Created:</label>
                            <span>${this.formatDate(investigation.created_at)}</span>
                        </div>
                        <div class="detail-item">
                            <label>Completed:</label>
                            <span>${investigation.completed_at ? this.formatDate(investigation.completed_at) : 'In progress'}</span>
                        </div>
                    </div>
                </div>
                
                ${investigation.summary ? `
                <div class="detail-section">
                    <h3><i class="fas fa-brain"></i> AI Analysis Summary</h3>
                    <div class="summary-content">
                        ${this.escapeHtml(investigation.summary).replace(/\n/g, '<br>')}
                    </div>
                </div>
                ` : ''}
                
                <div class="detail-section">
                    <h3><i class="fas fa-list"></i> Search Results (${results.length})</h3>
                    <div class="results-list">
                        ${results.length > 0 ? results.slice(0, 20).map(result => `
                            <div class="result-item">
                                <div class="result-header">
                                    <h4>${this.escapeHtml(result.title || 'No Title')}</h4>
                                    <span class="status-badge status-${result.link_status}">${result.link_status}</span>
                                </div>
                                <div class="result-url">${this.escapeHtml(result.url)}</div>
                                <div class="result-description">${this.escapeHtml(result.description || 'No description').substring(0, 200)}...</div>
                                ${result.emails && JSON.parse(result.emails).length > 0 ? `
                                    <div class="result-emails">
                                        <strong>Emails found:</strong> ${JSON.parse(result.emails).slice(0, 5).map(email => 
                                            `<span class="email-tag">${this.escapeHtml(email)}</span>`
                                        ).join('')}
                                    </div>
                                ` : ''}
                            </div>
                        `).join('') : '<p>No results found</p>'}
                    </div>
                </div>
                
                <div class="detail-actions">
                    ${investigation.report_path ? `
                        <button class="btn btn-primary" onclick="app.downloadReport(${investigation.id})">
                            <i class="fas fa-download"></i>
                            Download Report
                        </button>
                    ` : ''}
                    <button class="btn btn-secondary" onclick="app.closeModal()">
                        <i class="fas fa-times"></i>
                        Close
                    </button>
                </div>
            </div>
        `;
        
        modal.style.display = 'block';
    }
    
    async downloadReport(investigationId) {
        try {
            const response = await fetch(`/api/investigations/${investigationId}/report`);
            if (response.ok) {
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `investigation_${investigationId}_report.json`;
                a.click();
                window.URL.revokeObjectURL(url);
            } else {
                throw new Error('Report not found');
            }
        } catch (error) {
            console.error('Error downloading report:', error);
            this.showNotification('Failed to download report', 'error');
        }
    }
    
    async saveAIConfig() {
        const config = {
            provider: document.getElementById('aiProvider').value,
            model_name: document.getElementById('aiModel').value,
            base_url: document.getElementById('aiBaseUrl').value,
            api_key: document.getElementById('aiApiKey').value
        };
        
        try {
            const response = await fetch('/api/ai/config', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(config)
            });
            
            if (response.ok) {
                this.showNotification('AI configuration saved successfully!', 'success');
                this.aiConfig = config;
            } else {
                throw new Error('Failed to save AI configuration');
            }
        } catch (error) {
            console.error('Error saving AI config:', error);
            this.showNotification('Failed to save AI configuration', 'error');
        }
    }
    
    async requestNewTorIdentity() {
        try {
            const response = await fetch('/api/tor/new-identity', {
                method: 'POST'
            });
            
            if (response.ok) {
                const result = await response.json();
                if (result.success) {
                    this.showNotification('New Tor identity requested successfully!', 'success');
                    
                    // Refresh Tor status after a delay
                    setTimeout(() => {
                        this.checkTorStatus();
                    }, 3000);
                } else {
                    throw new Error(result.message);
                }
            } else {
                throw new Error('Failed to request new identity');
            }
        } catch (error) {
            console.error('Error requesting new Tor identity:', error);
            this.showNotification('Failed to request new Tor identity', 'error');
        }
    }
    
    showSection(sectionId) {
        console.log('Switching to section:', sectionId);
        
        // Hide all sections
        document.querySelectorAll('.section').forEach(section => {
            section.classList.remove('active');
            section.style.display = 'none';
        });
        
        // Show target section - try multiple possible IDs
        const possibleIds = [sectionId, `${sectionId}-section`, `section-${sectionId}`, `${sectionId}Section`];
        let targetSection = null;
        
        for (const id of possibleIds) {
            targetSection = document.getElementById(id);
            if (targetSection) {
                console.log('Found section with ID:', id);
                break;
            }
        }
        
        if (targetSection) {
            targetSection.classList.add('active');
            targetSection.style.display = 'block';
        } else {
            console.error('Section not found for:', sectionId, 'tried IDs:', possibleIds);
            // Fallback to dashboard
            const dashboard = document.getElementById('dashboard') || document.getElementById('dashboard-section');
            if (dashboard) {
                dashboard.classList.add('active');
                dashboard.style.display = 'block';
                sectionId = 'dashboard';
            }
        }
        
        // Update navigation
        document.querySelectorAll('.nav-link').forEach(link => {
            link.classList.remove('active');
        });
        
        const activeLink = document.querySelector(`[href="#${sectionId}"]`);
        if (activeLink) {
            activeLink.classList.add('active');
        }
        
        this.currentSection = sectionId;
        
        // Load section-specific data
        if (sectionId === 'investigations') {
            this.loadInvestigations();
        } else if (sectionId === 'settings') {
            this.checkTorStatus();
            this.loadAIConfig(); 
        } else if (sectionId === 'tools') {
            this.loadToolStatus();
        }
    }
    
    startQuickInvestigation(event) {
        if (event) event.preventDefault();
        
        const queryInput = document.getElementById('queryInput');
        if (!queryInput) {
            console.error('Query input not found');
            return;
        }
        
        const query = queryInput.value.trim();
        if (!query) {
            this.showNotification('Please enter a search query', 'warning');
            return;
        }
        
        this.startInvestigation(query);
        queryInput.value = '';
    }
    
    async startInvestigation(query) {
        try {
            this.showLoadingOverlay(true, 'Starting Investigation', 'Analyzing query and preparing search...');
            
            const response = await fetch('/api/investigate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ query })
            });
            
            if (response.ok) {
                const result = await response.json();
                this.showNotification(`Investigation started: ID ${result.investigation_id}`, 'success');
                this.loadInvestigations(); // Refresh the list
                
                // Switch to investigations tab if not already there
                if (this.currentSection !== 'investigations') {
                    this.showSection('investigations');
                }
            } else {
                const error = await response.json();
                this.showNotification(`Failed to start investigation: ${error.error}`, 'error');
            }
        } catch (error) {
            console.error('Error starting investigation:', error);
            this.showNotification('Failed to start investigation', 'error');
        } finally {
            this.showLoadingOverlay(false);
        }
    }
    
    async saveAIConfig(event) {
        if (event) event.preventDefault();
        
        const provider = document.getElementById('aiProvider').value;
        const model = document.getElementById('aiModel').value;
        const baseUrl = document.getElementById('aiBaseUrl').value;
        const apiKey = document.getElementById('aiApiKey').value;
        
        try {
            const response = await fetch('/api/ai/config', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    provider,
                    model_name: model,
                    base_url: baseUrl,
                    api_key: apiKey
                })
            });
            
            if (response.ok) {
                this.showNotification('AI configuration saved successfully', 'success');
                this.loadAIConfig(); // Refresh display
            } else {
                const error = await response.json();
                this.showNotification(`Failed to save configuration: ${error.error}`, 'error');
            }
        } catch (error) {
            console.error('Error saving AI config:', error);
            this.showNotification('Failed to save AI configuration', 'error');
        }
    }
    
    showLoadingOverlay(show, title = 'Loading...', message = 'Please wait...') {
        const overlay = document.getElementById('loadingOverlay');
        const titleElement = document.getElementById('loadingTitle');
        const messageElement = document.getElementById('loadingMessage');
        
        if (overlay) {
            overlay.style.display = show ? 'flex' : 'none';
        }
        if (titleElement) {
            titleElement.textContent = title;
        }
        if (messageElement) {
            messageElement.textContent = message;
        }
    }
    
    showNewInvestigationModal() {
        // For now, focus on the query input in investigations section
        this.showSection('investigations');
        setTimeout(() => {
            const queryInput = document.getElementById('queryInput');
            if (queryInput) {
                queryInput.focus();
            }
        }, 100);
    }
    
    switchTab(tabId) {
        // Hide all tab contents
        document.querySelectorAll('.tab-content').forEach(tab => {
            tab.classList.remove('active');
        });
        
        // Show target tab
        const targetTab = document.getElementById(tabId);
        if (targetTab) {
            targetTab.classList.add('active');
        }
        
        // Update tab buttons
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.classList.remove('active');
        });
        
        const activeBtn = document.querySelector(`[data-tab="${tabId}"]`);
        if (activeBtn) {
            activeBtn.classList.add('active');
        }
    }
    
    showNewInvestigationModal() {
        // For now, just switch to dashboard where the quick start form is
        this.showSection('dashboard');
        document.getElementById('queryInput').focus();
    }
    
    showLoadingOverlay(title, message) {
        const overlay = document.getElementById('loadingOverlay');
        const titleElement = document.getElementById('loadingTitle');
        const messageElement = document.getElementById('loadingMessage');
        
        if (titleElement) titleElement.textContent = title;
        if (messageElement) messageElement.textContent = message;
        
        overlay.style.display = 'block';
        
        // Simulate progress
        this.updateProgress(0);
        const progressInterval = setInterval(() => {
            const currentProgress = parseInt(document.getElementById('progressText').textContent);
            if (currentProgress < 90) {
                this.updateProgress(currentProgress + Math.random() * 10);
            } else {
                clearInterval(progressInterval);
            }
        }, 1000);
        
        // Store interval for cleanup
        overlay.progressInterval = progressInterval;
    }
    
    hideLoadingOverlay() {
        const overlay = document.getElementById('loadingOverlay');
        
        // Clear progress interval
        if (overlay.progressInterval) {
            clearInterval(overlay.progressInterval);
        }
        
        // Complete progress
        this.updateProgress(100);
        
        setTimeout(() => {
            overlay.style.display = 'none';
        }, 500);
    }
    
    updateProgress(percentage) {
        const progressFill = document.getElementById('progressFill');
        const progressText = document.getElementById('progressText');
        
        if (progressFill) {
            progressFill.style.width = `${percentage}%`;
        }
        
        if (progressText) {
            progressText.textContent = `${Math.round(percentage)}%`;
        }
    }
    
    closeModal() {
        const modals = document.querySelectorAll('.modal');
        modals.forEach(modal => {
            modal.style.display = 'none';
        });
    }
    
    showNotification(message, type = 'info') {
        const container = document.getElementById('notificationContainer');
        if (!container) return;
        
        const notification = document.createElement('div');
        notification.className = `notification ${type}`;
        
        const icons = {
            success: 'fas fa-check-circle',
            error: 'fas fa-exclamation-circle',
            warning: 'fas fa-exclamation-triangle',
            info: 'fas fa-info-circle'
        };
        
        notification.innerHTML = `
            <i class="${icons[type] || icons.info}"></i>
            <span>${this.escapeHtml(message)}</span>
        `;
        
        container.appendChild(notification);
        
        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 5000);
        
        // Click to remove
        notification.addEventListener('click', () => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        });
    }
    
    // Utility functions
    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    
    formatDate(dateString) {
        if (!dateString) return 'Unknown';
        
        const date = new Date(dateString);
        const now = new Date();
        const diffMs = now - date;
        const diffHours = diffMs / (1000 * 60 * 60);
        const diffDays = diffMs / (1000 * 60 * 60 * 24);
        
        if (diffHours < 1) {
            return 'Just now';
        } else if (diffHours < 24) {
            return `${Math.floor(diffHours)} hours ago`;
        } else if (diffDays < 7) {
            return `${Math.floor(diffDays)} days ago`;
        } else {
            return date.toLocaleDateString();
        }
    }
    
    calculateDuration(startDate, endDate) {
        if (!startDate) return 'Unknown';
        if (!endDate) return 'In progress';
        
        const start = new Date(startDate);
        const end = new Date(endDate);
        const diffMs = end - start;
        const diffMinutes = diffMs / (1000 * 60);
        
        if (diffMinutes < 1) {
            return '< 1 minute';
        } else if (diffMinutes < 60) {
            return `${Math.floor(diffMinutes)} minutes`;
        } else {
            const hours = Math.floor(diffMinutes / 60);
            const minutes = Math.floor(diffMinutes % 60);
            return `${hours}h ${minutes}m`;
        }
    }

    async loadLocalStats() {
        try { const d = await (await fetch('/api/local/stats')).json();
              const el=document.getElementById('indexDocCount'); if(el) el.textContent=d.documents||0;
        } catch(e){ console.error(e); }
    }
    async localSearch() {
        const q=document.getElementById('localSearchInput').value.trim();
        const c=document.getElementById('localSearchResults');
        if(!q){ c.innerHTML='<p style="opacity:.6;">Enter a search term.</p>'; return; }
        c.innerHTML='<p style="opacity:.6;">Searching...</p>';
        try {
            const d=await (await fetch('/api/local/search?q='+encodeURIComponent(q))).json();
            if(!d.results||!d.results.length){ c.innerHTML='<p style="opacity:.6;">No results.</p>'; return; }
            c.innerHTML=d.results.slice(0,20).map(r=>`<div class="activity-item"><strong>${r.title||r.url}</strong><div style="font-size:.85rem;opacity:.8;">${r.url}</div><p style="font-size:.9rem;">${r.snippet||''}</p>${r.category?`<span class="badge">${r.category}</span>`:''}</div>`).join('');
        } catch(e){ c.innerHTML='<p style="color:var(--danger-color);">Search failed.</p>'; }
    }
    async loadSeeds() {
        try { const d=await (await fetch('/api/seed/load',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).json();
              this.showNotification(`Seed list loaded: ${d.total_sites} .onion sites`,'success');
              const el=document.getElementById('seedCount'); if(el) el.textContent=d.total_sites||0; this.loadDirectory();
        } catch(e){ this.showNotification('Failed to load seed list','error'); }
    }
    async loadDirectory() {
        try {
            const d=await (await fetch('/api/directory?limit=100')).json();
            const c=document.getElementById('directoryList');
            const el=document.getElementById('seedCount'); if(el) el.textContent=d.total||0;
            if(!d.sites||!d.sites.length){ c.innerHTML='<p style="opacity:.6;">No sites loaded yet.</p>'; return; }
            c.innerHTML=d.sites.slice(0,50).map(s=>`<div class="activity-item"><strong>${s.name||s.url}</strong><div style="font-size:.85rem;opacity:.8;">${s.url}</div><div style="margin-top:5px;"><span class="badge">${s.category}</span></div></div>`).join('');
        } catch(e){ console.error(e); }
    }
    async loadMonitorKeywords() {
        try {
            const d=await (await fetch('/api/monitor/keywords')).json();
            const c=document.getElementById('monitorKeywords');
            if(!d.keywords||!d.keywords.length){ c.innerHTML='<p style="opacity:.6;">No keywords monitored yet.</p>'; return; }
            c.innerHTML=d.keywords.map(k=>`<div class="activity-item" style="display:flex;justify-content:space-between;align-items:center;"><span><strong>${k.keyword}</strong> <span class="badge">${k.category}</span></span><button class="btn btn-secondary btn-sm" data-del="${k.keyword}">Remove</button></div>`).join('');
            c.querySelectorAll('[data-del]').forEach(b=>b.addEventListener('click',async()=>{await fetch('/api/monitor/keywords',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'remove',keyword:b.dataset.del})});this.loadMonitorKeywords();}));
        } catch(e){ console.error(e); }
    }
    async addMonitorKeyword() {
        const kw=document.getElementById('monitorKeyword').value.trim(); if(!kw) return;
        await fetch('/api/monitor/keywords',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keyword:kw,category:'general'})});
        document.getElementById('monitorKeyword').value=''; this.loadMonitorKeywords(); this.showNotification(`Monitoring "${kw}"`,'success');
    }
    async runMonitorScan(){ await fetch('/api/monitor/scan',{method:'POST'}); this.loadMonitorAlerts(); this.showNotification('Scan complete','success'); }
    async loadMonitorAlerts() {
        try {
            const d=await (await fetch('/api/monitor/alerts?limit=50')).json();
            const c=document.getElementById('monitorAlerts');
            if(!d.alerts||!d.alerts.length){ c.innerHTML='<p style="opacity:.6;">No alerts yet.</p>'; return; }
            c.innerHTML=d.alerts.map(a=>`<div class="activity-item"><span class="badge">${a.severity}</span> <strong>${a.keyword}</strong><div style="font-size:.85rem;opacity:.8;">${a.url||''}</div><p style="font-size:.9rem;">${a.snippet||''}</p><div style="font-size:.8rem;opacity:.6;">${a.created_at} · ${a.status}</div></div>`).join('');
        } catch(e){ console.error(e); }
    }
    async markAlertsRead(){ await fetch('/api/monitor/alerts/status',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:'read'})}); this.loadMonitorAlerts(); }
    async extractIocs() {
        const t=document.getElementById('iocInput').value.trim();
        const c=document.getElementById('iocResults');
        if(!t){ c.innerHTML='<p style="opacity:.6;">Paste content to extract indicators.</p>'; return; }
        c.innerHTML='<p style="opacity:.6;">Extracting...</p>';
        try {
            const d=await (await fetch('/api/analyze/iocs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t})})).json();
            const iocs=d.iocs||{}, sec=[];
            const labels={emails:'📧 Emails',bitcoin:'₿ Bitcoin',ethereum:'⬡ Ethereum',monero:'◈ Monero',onion:'🧅 .onion Links',url:'🔗 URLs',ipv4:'🖧 IPv4',ipv6:'🖧 IPv6',phone:'📞 Phones',telegram:'💬 Telegram',wickr:'💬 Wickr',credit_card:'💳 Credit Cards'};
            for(const k of Object.keys(labels)){ const it=iocs[k]||[]; if(it.length) sec.push(`<p><strong>${labels[k]} (${it.length})</strong></p><ul>${it.slice(0,40).map(i=>`<li style="word-break:break-all;">${i}</li>`).join('')}</ul>`); }
            if(iocs.hashes){ for(const [hk,hl] of Object.entries(iocs.hashes)){ if(hl.length) sec.push(`<p><strong>🔒 ${hk.toUpperCase()} (${hl.length})</strong></p><ul>${hl.slice(0,20).map(i=>`<li style="word-break:break-all;">${i}</li>`).join('')}</ul>`); } }
            c.innerHTML=sec.length?sec.join(''):'<p style="opacity:.6;">No indicators found.</p>';
        } catch(e){ c.innerHTML='<p style="color:var(--danger-color);">Extraction failed.</p>'; }
    }
    async loadLicenseStatus() {
        try {
            const d=await (await fetch('/api/license/status')).json();
            const c=document.getElementById('licenseStatus'); if(!c) return;
            if(d.licensed) c.innerHTML=`<div class="activity-item"><span class="badge" style="background:var(--success-color);">Licensed</span><strong>${d.edition||'Unknown'}</strong><div style="font-size:.9rem;">Licensee: ${d.licensee||'N/A'}</div><div style="font-size:.9rem;">Seats: ${d.seats||1}</div>${d.valid_until?`<div style="font-size:.85rem;opacity:.7;">Valid until ${d.valid_until}</div>`:''}</div>`;
            else c.innerHTML=`<div class="activity-item"><span class="badge" style="background:var(--warning-color);">Not Licensed</span><p style="opacity:.8;">Enter your license key to activate this installation.</p></div>`;
        } catch(e){ console.error(e); }
    }
    async activateLicense() {
        const key=document.getElementById('licenseKeyInput').value.trim(); if(!key) return;
        try { const d=await (await fetch('/api/license/activate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key})})).json();
              this.showNotification(d.message||'License result', d.success?'success':'error'); this.loadLicenseStatus();
        } catch(e){ this.showNotification('Activation failed','error'); }
    }

    // ------------------------------------------------------------------
    // Deep research (Perplexity-style)
    // ------------------------------------------------------------------
    async runResearch() {
        const q=document.getElementById('researchQuery').value.trim();
        const mode=document.getElementById('researchMode').value;
        const srcBox=document.getElementById('researchSources');
        const ansBox=document.getElementById('researchAnswer');
        if(!q){ ansBox.innerHTML='<p style="opacity:.6;">Enter a research question.</p>'; return; }
        srcBox.innerHTML='<p style="opacity:.6;">Searching sources...</p>';
        ansBox.innerHTML='<p style="opacity:.6;">Synthesizing answer...</p>';
        this._mdSourceMap = null; // reset per query
        try {
            // SSE streaming
            const res=await fetch('/api/research/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q,mode})});
            if(!res.ok || !res.body){ await this.runResearchPlain(q,mode); return; }
            const reader=res.body.getReader();
            const dec=new TextDecoder(); let buf='';
            let answer=''; let sources=[];
            const srcByUrl={};
            for(;;){
                const {done,value}=await reader.read(); if(done) break;
                buf+=dec.decode(value,{stream:true});
                let idx;
                while((idx=buf.indexOf('\n\n'))>=0){
                    const evt=buf.slice(0,idx); buf=buf.slice(idx+2);
                    if(evt.startsWith('data:')){
                        try{
                            const d=JSON.parse(evt.slice(5).trim());
                            if(d.type==='sources'){ sources=d.data||[];
                                srcBox.innerHTML=sources.map((s,i)=>`<div id="source${i+1}" class="activity-item" style="font-size:.9rem;scroll-margin-top:60px;"><strong>[${i+1}]</strong> ${s.title||s.url}<div style="font-size:.8rem;opacity:.7;word-break:break-all;"><a href="${s.url}" target="_blank" rel="noopener">${s.url}</a> — score ${(s.score||0).toFixed(3)}</div></div>`).join('')||'<p style="opacity:.6;">No sources found.</p>';
                            } else if(d.type==='chunk'){ answer+=d.data; ansBox.innerHTML=this._renderMarkdown(answer)+'<span class="caret"></span>'; }
                            else if(d.type==='done'){ }
                            else {
                                // Real lifecycle progress events (Blueprint 90-92).
                                const pl=document.getElementById('researchProgress');
                                if(pl && d.type) pl.innerHTML=this._progressLabel(d.type,d.data||{});
                            }
                        }catch(e){}
                    }
                }
            }
            ansBox.innerHTML=answer?this._renderMarkdown(answer):'<p style="opacity:.6;">No answer generated.</p>';
        } catch(e){
            console.error('research stream failed', e);
            await this.runResearchPlain(q,mode);
        }
    }
    async runResearchPlain(q, mode) {
        try{
            const d=await (await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q,mode})})).json();
            document.getElementById('researchSources').innerHTML=(d.sources||[]).map((s,i)=>`<div id="source${i+1}" class="activity-item" style="font-size:.9rem;scroll-margin-top:60px;"><strong>[${i+1}]</strong> ${s.title||s.url}<div style="font-size:.8rem;opacity:.7;word-break:break-all;"><a href="${s.url}" target="_blank" rel="noopener">${s.url}</a> — score ${(s.score||0).toFixed(3)}</div></div>`).join('')||'<p style="opacity:.6;">No sources found.</p>';
            document.getElementById('researchAnswer').innerHTML=this._renderMarkdown(d.answer||'');
        }catch(e){ document.getElementById('researchAnswer').innerHTML='<p style="color:var(--danger-color);">Research failed.</p>'; }
    }
    async loadResearchHistory() {
        try {
            const d = await (await fetch('/api/research/history?limit=10')).json();
            const c = document.getElementById('researchHistory');
            if(!c) return;
            const hist = d.history||[];
            if(!hist.length){ c.innerHTML='<p style="opacity:.6;">No research yet.</p>'; return; }
            c.innerHTML = hist.map(h=>`<div class="activity-item" style="font-size:.9rem;">
                <strong>${h.query||''}</strong>
                <div style="font-size:.8rem;opacity:.7;">${h.created_at} · ${h.candidate_count||0} candidates</div>
                <button class="btn btn-secondary btn-sm" data-rid="${h.id}">View</button>
            </div>`).join('');
            c.querySelectorAll('[data-rid]').forEach(b=>b.addEventListener('click', async ()=>{
                try{
                    const d2 = await (await fetch('/api/research/history/'+b.dataset.rid)).json();
                    document.getElementById('researchAnswer').innerHTML = this._renderMarkdown(d2.answer||'');
                    document.getElementById('researchSources').innerHTML = (d2.sources||[]).map((s,i)=>
                        `<div id="source${i+1}" class="activity-item" style="font-size:.9rem;"><strong>[${i+1}]</strong> ${s.title||s.url}<div style="font-size:.8rem;opacity:.7;word-break:break-all;"><a href="${s.url}" target="_blank" rel="noopener">${s.url}</a></div></div>`).join('')||'<p style="opacity:.6;">No sources.</p>';
                }catch(e){ console.error(e); }
            }));
        } catch(e){ console.error('loadResearchHistory failed', e); }
    }
    _progressLabel(type, data) {
        const labels = {
            'research.started':'Researching…', 'query.expanded':'✓ Query understood',
            'source.discovered':'✓ Discovery candidate found',
            'crawl.started':'→ Acquiring dynamic content…',
            'crawl.waiting':'⏳ Source requires additional interaction (paused, research continues)',
            'crawl.completed':'✓ Content acquired', 'document.indexed':'✓ Document indexed',
            'evidence.found':'✓ Evidence indexed', 'synthesis.started':'→ Preparing answer',
            'research.completed':'✓ Answer ready'
        };
        return '<span style="opacity:.7;font-size:.85rem;">'+(labels[type]||type)+'</span>';
    }
    // Lightweight markdown renderer (headings, bold, italics, lists, code,
    // and inline [n] citations as links to the sources shown above).
    _renderMarkdown(md) {
        if(!md) return '<p style="opacity:.6;">No answer generated.</p>';
        let src = md
            .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
            .replace(/^### (.*)$/gm, '<h4>$1</h4>')
            .replace(/^## (.*)$/gm, '<h3>$1</h3>')
            .replace(/^# (.*)$/gm, '<h2>$1</h2>')
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/(^|\s)\*([^*\n]+)\*/g, '$1<em>$2</em>')
            .replace(/`([^`]+)`/g, '<code>$1</code>')
            .replace(/^- (.*)$/gm, '<li>$1</li>')
            .replace(/(\[(\d+)\])/g, (m,p,n)=>`<a href="#source${n}" class="cite">${p}</a>`);
        // turn consecutive <li> into a <ul>
        src = src.replace(/(<li>.*<\/li>\n?)+/g, m=>'<ul>'+m.replace(/\n/g,'')+'</ul>');
        // paragraphs
        src = src.split('\n').map(l=>l.trim()?`<p>${l}</p>`:'').join('\n');
        return src;
    }
}

// Initialize application when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.app = new VireonIntel();
});

// Add additional styles for investigation details
const additionalStyles = `
<style>
.investigation-details {
    max-width: 100%;
}

.detail-section {
    margin-bottom: 30px;
    padding-bottom: 20px;
    border-bottom: 1px solid var(--border-color);
}

.detail-section:last-child {
    border-bottom: none;
}

.detail-section h3 {
    color: var(--primary-color);
    margin-bottom: 15px;
    display: flex;
    align-items: center;
    gap: 10px;
}

.detail-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 15px;
}

.detail-item {
    display: flex;
    flex-direction: column;
    gap: 5px;
}

.detail-item label {
    font-weight: 600;
    color: var(--text-secondary);
    font-size: 0.9rem;
}

.detail-item span {
    color: var(--text-primary);
}

.status-badge {
    padding: 4px 8px;
    border-radius: 12px;
    font-size: 0.75rem;
    font-weight: 600;
    text-transform: uppercase;
}

.summary-content {
    background: var(--bg-secondary);
    padding: 20px;
    border-radius: var(--border-radius);
    border-left: 4px solid var(--primary-color);
    line-height: 1.6;
}

.results-list {
    max-height: 400px;
    overflow-y: auto;
}

.result-item {
    background: var(--bg-secondary);
    padding: 20px;
    border-radius: var(--border-radius);
    margin-bottom: 15px;
}

.result-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    margin-bottom: 10px;
}

.result-header h4 {
    margin: 0;
    font-size: 1.1rem;
    color: var(--primary-color);
}

.result-url {
    font-family: monospace;
    background: var(--bg-primary);
    padding: 8px;
    border-radius: 4px;
    font-size: 0.9rem;
    word-break: break-all;
    margin: 10px 0;
    border: 1px solid var(--border-color);
}

.result-description {
    color: var(--text-secondary);
    margin: 10px 0;
}

.result-emails {
    margin-top: 10px;
}

.email-tag {
    background: var(--info-color);
    color: white;
    padding: 2px 6px;
    border-radius: 8px;
    font-size: 0.75rem;
    margin-right: 5px;
    display: inline-block;
    margin-bottom: 5px;
}

.detail-actions {
    display: flex;
    gap: 15px;
    justify-content: flex-end;
    margin-top: 20px;
    padding-top: 20px;
    border-top: 1px solid var(--border-color);
}

@media (max-width: 768px) {
    .detail-grid {
        grid-template-columns: 1fr;
    }
    
    .result-header {
        flex-direction: column;
        gap: 10px;
    }
    
    .detail-actions {
        flex-direction: column;
    }
}
</style>
`;

// Inject additional styles
document.head.insertAdjacentHTML('beforeend', additionalStyles);
