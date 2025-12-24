// This module manages the in-page UI panel.

// HTML template for the UI panel
const panelHTML = `
    <div id="component-capture-panel" class="cc-panel hidden">
        <div class="cc-panel-header">
            <h3 class="cc-logo">Lua</h3>
            <button id="cc-close-btn">&times;</button>
        </div>
        <div class="cc-panel-body">
            <!-- Auth Section -->
            <div id="cc-auth-section" class="cc-auth-section">
                <button id="cc-login-btn" class="cc-btn-login">Login to Lua</button>
                <div id="cc-user-info" class="cc-user-info hidden">
                    <div class="cc-user-avatar">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"></path>
                            <circle cx="12" cy="7" r="4"></circle>
                        </svg>
                    </div>
                    <span class="cc-user-status">User</span>
                    <button id="cc-logout-btn" class="cc-btn-logout">Logout</button>
                </div>
            </div>

            <!-- Main Content -->
            <div id="cc-main-content" class="hidden">
                <!-- Help section for keyboard navigation -->
                <div class="cc-help-section">
                    <div class="cc-help-title">⌨️ Keyboard Navigation</div>
                    <div class="cc-help-content">
                        <div class="cc-help-item">
                            <span class="cc-key">↑</span> <strong>Up:</strong> Select parent
                        </div>
                        <div class="cc-help-item">
                            <span class="cc-key">↓</span> <strong>Down:</strong> Select child
                        </div>
                        <div class="cc-help-item">
                            <span class="cc-key">Esc</span> <strong>Cancel</strong> selection
                        </div>
                    </div>
                </div>
                
                <!-- Initial view for capturing a component -->
                <div id="cc-pre-capture-view">

                    <div class="cc-form-group">
                        <label for="cc-component-name">Component Name</label>
                        <input type="text" id="cc-component-name" placeholder="e.g., 'Primary Button'">
                    </div>
                    <button id="cc-select-component-btn" class="cc-btn-primary">Select Component</button>
                    <button id="cc-global-scan-btn" class="cc-btn-secondary" style="margin-top: 10px; width: 100%;">Global Scan</button>
                    <button id="cc-save-scan-btn" class="cc-btn-primary hidden" style="margin-top: 10px; width: 100%;">Save Design System</button>
                </div>
                
                <!-- View after a component has been captured -->
                <div id="cc-post-capture-view" class="hidden">
                    <h4 class="cc-success-title">Component Captured!</h4>
                    <p id="cc-captured-name" class="cc-captured-name"></p>
                    <div class="cc-screenshot-container">
                        <img id="cc-captured-screenshot" src="" alt="Captured Component Screenshot" />
                    </div>
                    <div class="cc-button-group">
                        <button id="cc-reset-btn" class="cc-btn-secondary">Reset</button>
                        <button id="cc-save-btn" class="cc-btn-primary">Save</button>
                    </div>
                </div>
            </div>
            <div id="cc-status-message" class="cc-status"></div>
            <div id="cc-queue-container" class="cc-queue-container hidden">
                <div class="cc-queue-info">
                    <div class="cc-queue-text">
                        <span id="cc-queue-count">0</span> pending
                    </div>
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <span id="cc-queue-processing" class="cc-processing-badge hidden">
                            <span class="cc-dot"></span> Processing
                        </span>
                        <button id="cc-queue-close-btn" class="cc-queue-close">&times;</button>
                    </div>
                </div>
            </div>
        </div>
    </div>
`;

// CSS for the UI panel
const panelCSS = `
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Instrument+Serif&display=swap');
    
    #component-capture-panel {
        position: fixed;
        top: 20px;
        right: 20px;
        width: 360px;
        background: #0a0a0a;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 16px;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4), 0 0 0 1px rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(20px);
        z-index: 2147483647;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        font-size: 14px;
        color: #ffffff;
    }
    
    #component-capture-panel.hidden { display: none; }
    
    .cc-panel-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 16px 20px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    
    .cc-logo {
        margin: 0;
        font-family: 'Instrument Serif', serif;
        font-size: 24px;
        font-weight: 400;
        color: #ffffff;
    }
    
    #cc-close-btn {
        background: none;
        border: none;
        font-size: 28px;
        cursor: pointer;
        color: rgba(255, 255, 255, 0.5);
        transition: color 0.2s;
        padding: 0;
        width: 32px;
        height: 32px;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    
    #cc-close-btn:hover {
        color: rgba(255, 255, 255, 0.9);
    }
    
    .cc-panel-body {
        padding: 20px;
    }
    
    /* Auth Section */
    .cc-auth-section {
        margin-bottom: 20px;
        padding-bottom: 20px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    
    .cc-btn-login {
        width: 100%;
        padding: 12px 20px;
        background: #ffffff;
        color: #000000;
        border: none;
        border-radius: 9999px;
        font-weight: 600;
        font-size: 14px;
        cursor: pointer;
        transition: all 0.2s;
    }
    
    .cc-btn-login:hover {
        background: rgba(255, 255, 255, 0.9);
    }
    
    .cc-user-info {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 8px 12px;
        background: rgba(255, 255, 255, 0.05);
        border-radius: 12px;
    }
    
    .cc-user-avatar {
        width: 32px;
        height: 32px;
        border-radius: 50%;
        background: rgba(255, 255, 255, 0.1);
        display: flex;
        align-items: center;
        justify-content: center;
        color: rgba(255, 255, 255, 0.7);
    }
    
    .cc-user-status {
        flex: 1;
        font-weight: 500;
        font-size: 14px;
        color: #ffffff;
    }
    
    .cc-btn-logout {
        background: none;
        border: none;
        color: rgba(255, 255, 255, 0.6);
        cursor: pointer;
        font-size: 13px;
        font-weight: 500;
        padding: 4px 8px;
        border-radius: 6px;
        transition: all 0.2s;
    }
    
    .cc-btn-logout:hover {
        color: #ffffff;
        background: rgba(255, 255, 255, 0.1);
    }
    
    /* Help Section */
    .cc-help-section {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.15) 0%, rgba(118, 75, 162, 0.15) 100%);
        border: 1px solid rgba(102, 126, 234, 0.2);
        border-radius: 12px;
        padding: 14px;
        margin-bottom: 20px;
    }
    
    .cc-help-title {
        font-weight: 600;
        font-size: 13px;
        margin-bottom: 10px;
        color: rgba(255, 255, 255, 0.9);
    }
    
    .cc-help-content {
        font-size: 12px;
    }
    
    .cc-help-item {
        margin-bottom: 6px;
        display: flex;
        align-items: center;
        gap: 8px;
        color: rgba(255, 255, 255, 0.7);
    }
    
    .cc-key {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: rgba(255, 255, 255, 0.1);
        border: 1px solid rgba(255, 255, 255, 0.2);
        border-radius: 4px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
        min-width: 28px;
        color: #ffffff;
    }
    
    /* Form Elements */
    .cc-form-group {
        margin-bottom: 16px;
    }
    
    .cc-form-group label {
        display: block;
        margin-bottom: 8px;
        font-weight: 500;
        font-size: 13px;
        color: rgba(255, 255, 255, 0.7);
    }
    
    #component-capture-panel input[type="text"],
    #component-capture-panel select {
        width: 100%;
        padding: 10px 14px;
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        box-sizing: border-box;
        color: #ffffff;
        font-size: 14px;
        font-family: inherit;
        transition: all 0.2s;
    }
    
    #component-capture-panel input[type="text"]:focus,
    #component-capture-panel select:focus {
        outline: none;
        border-color: rgba(255, 255, 255, 0.3);
        background: rgba(255, 255, 255, 0.08);
    }
    
    #component-capture-panel input::placeholder {
        color: rgba(255, 255, 255, 0.4);
    }
    
    .cc-input-group {
        display: flex;
        gap: 8px;
    }
    
    .cc-input-group input {
        flex: 1;
    }
    
    .cc-input-group button {
        flex-shrink: 0;
    }
    
    /* Buttons */
    #component-capture-panel button {
        cursor: pointer;
        padding: 10px 16px;
        border: none;
        border-radius: 8px;
        font-weight: 600;
        font-size: 14px;
        transition: all 0.2s;
        font-family: inherit;
    }
    
    .cc-btn-primary {
        width: 100%;
        background: #ffffff;
        color: #000000;
        padding: 12px 20px;
        font-size: 15px;
    }
    
    .cc-btn-primary:hover {
        background: rgba(255, 255, 255, 0.9);
        transform: translateY(-1px);
    }
    
    .cc-btn-secondary {
        background: rgba(255, 255, 255, 0.1);
        color: #ffffff;
        border: 1px solid rgba(255, 255, 255, 0.2);
    }
    
    .cc-btn-secondary:hover {
        background: rgba(255, 255, 255, 0.15);
    }
    
    .cc-button-group {
        display: flex;
        gap: 10px;
        margin-top: 16px;
    }
    
    .cc-button-group button {
        flex: 1;
    }
    
    /* Success State */
    .cc-success-title {
        text-align: center;
        margin: 0 0 8px 0;
        font-size: 18px;
        font-weight: 600;
        color: #ffffff;
    }
    
    .cc-captured-name {
        text-align: center;
        font-size: 13px;
        color: rgba(255, 255, 255, 0.6);
        margin: 0 0 16px 0;
    }
    
    .cc-screenshot-container {
        text-align: center;
        margin: 16px 0;
        max-height: 200px;
        overflow-y: auto;
        overflow-x: hidden;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        background: rgba(255, 255, 255, 0.02);
        display: block;
    }
    
    #cc-captured-screenshot {
        width: 100%;
        height: auto;
        display: block;
    }
    
    .cc-status {
        margin-top: 12px;
        text-align: center;
        font-size: 13px;
        padding: 8px;
        border-radius: 6px;
    }
    
    .cc-status:not(:empty) {
        background: rgba(255, 255, 255, 0.05);
    }

    /* Queue Status */
    .cc-queue-container {
        margin-top: 16px;
        padding: 8px 12px;
        background: rgba(255, 255, 255, 0.05); /* Match user-info */
        border-radius: 12px; /* Match user-info */
        font-size: 13px;
    }

    .cc-queue-info {
        display: flex;
        justify-content: space-between;
        align-items: center;
        color: rgba(255, 255, 255, 0.9);
        gap: 10px;
    }
    
    .cc-queue-text {
        color: rgba(255, 255, 255, 0.6);
    }
    
    #cc-queue-count {
        color: #ffffff;
        font-weight: 600;
    }

    .cc-processing-badge {
        display: flex;
        align-items: center;
        gap: 6px;
        color: #ffffff;
        font-size: 12px;
        font-weight: 500;
        background: rgba(33, 150, 243, 0.2);
        padding: 4px 8px;
        border-radius: 99px;
        border: 1px solid rgba(33, 150, 243, 0.4);
    }
    
    .cc-dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background-color: #2196f3;
        box-shadow: 0 0 8px rgba(33, 150, 243, 0.8);
        animation: pulse 1.5s infinite;
    }

    @keyframes pulse {
        0% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.5; transform: scale(0.9); }
        100% { opacity: 1; transform: scale(1); }
    }
    
    #cc-status-message .cc-status-content {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
    }
    
    #cc-status-message .cc-status-close {
        background: none;
        border: none;
        color: inherit;
        cursor: pointer;
        padding: 0 4px;
        font-size: 16px;
        opacity: 0.7;
        line-height: 1;
    }
    
    #cc-status-message .cc-status-close:hover {
        opacity: 1;
    }

    .cc-queue-close {
        background: none;
        border: none;
        color: rgba(255, 255, 255, 0.6);
        cursor: pointer;
        padding: 0 4px;
        font-size: 16px;
        line-height: 1;
        transition: color 0.2s;
    }

    .cc-queue-close:hover {
        color: #ffffff;
    }

    #component-capture-panel .hidden {
        display: none;
    }
`;

export const uiManager = {
    panel: null,
    capturedBlueprint: null,
    isPanelVisible: false,

    createPanel() {
        const existingPanel = document.getElementById('component-capture-panel');
        if (existingPanel) {
            this.panel = existingPanel;
            // Re-attach listeners just in case, though usually not needed if element persisted
            // But if the script was reloaded, the old listeners are gone (attached to old script context? no, DOM listeners persist if element persists, but the callbacks are gone if the script context is gone)
            // Actually, if the extension reloads, the content script is re-injected. The old DOM element is there.
            // The old listeners were attached to functions in the OLD content script context which is now dead/invalid.
            // So we MUST re-attach listeners.
            // But wait, if we re-attach listeners to the SAME element, we might duplicate them if the old ones somehow survived?
            // No, if the context is dead, the listeners are effectively dead or removed.
            // Safe to re-attach.
            this.addEventListeners();
            this.checkAuth();
            return;
        }

        // Inject CSS
        const styleSheet = document.createElement("style");
        styleSheet.type = "text/css";
        styleSheet.innerText = panelCSS;
        document.head.appendChild(styleSheet);

        // Inject HTML
        const panelDiv = document.createElement('div');
        panelDiv.innerHTML = panelHTML;
        document.body.appendChild(panelDiv.firstElementChild);

        this.panel = document.getElementById('component-capture-panel');
        this.addEventListeners();
        this.checkAuth();
    },

    togglePanel() {
        if (!this.panel) this.createPanel();
        this.isPanelVisible = !this.isPanelVisible;
        this.panel.classList.toggle('hidden', !this.isPanelVisible);
    },

    addEventListeners() {
        // Main actions
        document.getElementById('cc-select-component-btn').addEventListener('click', () => this.startSelection());
        document.getElementById('cc-global-scan-btn').addEventListener('click', () => this.handleGlobalScan());
        document.getElementById('cc-save-scan-btn').addEventListener('click', () => this.saveGlobalScan());
        document.getElementById('cc-close-btn').addEventListener('click', () => this.togglePanel());

        // Auth actions
        document.getElementById('cc-login-btn').addEventListener('click', () => this.login());
        document.getElementById('cc-logout-btn').addEventListener('click', () => this.logout());

        // Dummy actions
        // Dummy actions
        // Dummy actions
        // document.getElementById('cc-create-folder-btn').addEventListener('click', () => this.createFolder());
        document.getElementById('cc-save-btn').addEventListener('click', () => this.save());
        document.getElementById('cc-reset-btn').addEventListener('click', () => this.reset());

        // Listen for Queue Updates
        if (!this._hasMessageListener) {
            chrome.runtime.onMessage.addListener((message) => {
                if (message.action === "QUEUE_UPDATE") {
                    this.updateQueueStatus(message);
                } else if (message.action === "TASK_COMPLETE") {
                    this.showStatus(`✅ Saved: ${message.data.type || 'Component'}`, false);
                } else if (message.action === "TASK_ERROR") {
                    this.showStatus(`❌ Error: ${message.error}`, true);
                }
            });
            this._hasMessageListener = true;
        }

        // Queue close button
        const queueCloseBtn = document.getElementById('cc-queue-close-btn');
        if (queueCloseBtn) {
            queueCloseBtn.addEventListener('click', () => {
                document.getElementById('cc-queue-container').classList.add('hidden');
            });
        }
    },

    checkAuth() {
        try {
            chrome.runtime.sendMessage({ action: "checkAuth" }, (response) => {
                if (chrome.runtime.lastError) {
                    console.log("Check auth error:", chrome.runtime.lastError.message);
                    // If context invalidated, we can't do much but maybe show a message if we could
                    return;
                }

                console.log("checkAuth response:", response);
                if (response && response.isAuthenticated) {
                    this.setAuthenticatedState(true, response.user);
                } else {
                    this.setAuthenticatedState(false);
                }
            });
        } catch (e) {
            console.log("Check auth exception:", e);
        }
    },

    setAuthenticatedState(isAuthenticated, user) {
        console.log("setAuthenticatedState called with:", { isAuthenticated, user });

        const authSection = document.getElementById('cc-auth-section');
        const mainContent = document.getElementById('cc-main-content');
        const loginBtn = document.getElementById('cc-login-btn');
        const userInfo = document.getElementById('cc-user-info');
        const userStatus = userInfo.querySelector('.cc-user-status');

        if (isAuthenticated) {
            loginBtn.classList.add('hidden');
            userInfo.classList.remove('hidden');
            mainContent.classList.remove('hidden');

            if (user && user.name) {
                console.log("Setting user name:", user.name);
                userStatus.textContent = user.name;
            } else if (user && user.email) {
                console.log("Setting user email:", user.email);
                userStatus.textContent = user.email;
            } else {
                console.log("No user name or email, showing 'User'");
                userStatus.textContent = 'User';
            }
        } else {
            loginBtn.classList.remove('hidden');
            userInfo.classList.add('hidden');
            mainContent.classList.add('hidden');
        }
    },

    login() {
        try {
            chrome.runtime.sendMessage({ action: "login" }, (response) => {
                if (chrome.runtime.lastError) {
                    console.error("Login error:", chrome.runtime.lastError.message);
                }
            });
        } catch (e) {
            console.error("Login exception:", e);
        }
    },

    logout() {
        try {
            chrome.runtime.sendMessage({ action: "logout" }, (response) => {
                if (chrome.runtime.lastError) {
                    console.error("Logout error:", chrome.runtime.lastError.message);
                    return;
                }
                this.setAuthenticatedState(false);
            });
        } catch (e) {
            console.error("Logout exception:", e);
        }
    },

    async startSelection() {
        if (!chrome.runtime?.id) {
            console.error("Extension context invalidated");
            this.showStatus("Extension updated. Please reload the page.", true);
            return;
        }

        try {
            const componentNameInput = document.getElementById('cc-component-name');
            const componentName = componentNameInput ? componentNameInput.value : '';

            this.panel.classList.add('hidden');

            // Dynamic import with error handling
            let selectorModule;
            try {
                const src = chrome.runtime.getURL('selector.js');
                selectorModule = await import(src);
            } catch (err) {
                console.error("Failed to load selector module:", err);
                this.panel.classList.remove('hidden');
                this.showStatus("Error loading selector. Please reload page.", true);
                return;
            }

            selectorModule.startSelectionMode((blueprint) => {
                this.panel.classList.remove('hidden');

                if (!blueprint) {
                    // Selection was cancelled or failed
                    return;
                }

                // Blueprint is already complete with screenshot
                this.capturedBlueprint = blueprint;

                // Update UI with captured name/image
                const nameDisplay = document.getElementById('cc-captured-name');
                const safeName = componentName || 'GeneratedComponent';
                if (nameDisplay) nameDisplay.textContent = `Component: "${safeName}"`;

                const screenshotImg = document.getElementById('cc-captured-screenshot');
                if (blueprint.screenshot) {
                    screenshotImg.src = blueprint.screenshot;
                    screenshotImg.style.display = 'block';
                } else {
                    screenshotImg.style.display = 'none';
                }

                document.getElementById('cc-pre-capture-view').classList.add('hidden');
                document.getElementById('cc-post-capture-view').classList.remove('hidden');
            });

        } catch (e) {
            console.error("Start selection exception:", e);
            this.showStatus("Error starting selection. Please reload page.", true);
            this.panel.classList.remove('hidden');
        }
    },





    save() {
        try {
            const componentName = document.getElementById('cc-component-name').value || 'GeneratedComponent';

            if (!this.capturedBlueprint) {
                this.showStatus("Please capture a component first.", true);
                return;
            }

            const saveBtn = document.getElementById('cc-save-btn');
            // const originalText = saveBtn.textContent;
            // saveBtn.textContent = 'Queuing...';
            // saveBtn.disabled = true;

            // Generate code automatically
            const payload = {
                name: componentName,
                data: this.capturedBlueprint,
                timestamp: new Date().toISOString()
            };

            console.log("Saving component:", payload);

            chrome.runtime.sendMessage({
                action: "saveComponent",
                payload: payload
            }, (response) => {
                // saveBtn.textContent = originalText;
                // saveBtn.disabled = false;

                if (chrome.runtime.lastError) {
                    console.error("Save error:", chrome.runtime.lastError.message);
                    this.showStatus("Error saving component. Please reload page.", true);
                    return;
                }

                console.log("Save response:", response);

                if (response && response.success) {
                    if (response.status === 'queued') {
                        this.showStatus("Component queued for processing!", false);
                        // Don't reset immediately for queued items so user sees the message
                        setTimeout(() => this.reset(), 2000);
                    } else {
                        // Fallback for immediate save (legacy or if queue logic changes)
                        this.showStatus("Component saved!", false);
                        setTimeout(() => this.reset(), 2000);
                    }
                } else {
                    this.showStatus(response.error || "Failed to save component.", true);
                }
            });

        } catch (e) {
            console.error("Save exception:", e);
            this.showStatus("Error saving. Please reload page.", true);
        }
    },

    updateQueueStatus(status) {
        const container = document.getElementById('cc-queue-container');
        const countEl = document.getElementById('cc-queue-count');
        const processingBadge = document.getElementById('cc-queue-processing');

        if (!container) return;

        // Always update the count and badge state, regardless of whether we are hiding or showing
        countEl.textContent = status.count;

        if (status.isProcessing) {
            processingBadge.classList.remove('hidden');
        } else {
            processingBadge.classList.add('hidden');
        }

        // Show container if there is activity, or if we want it to persist
        // Since we want it persistent, we just remove hidden if it was ever active?
        // Actually, logic is: if activity, show.
        // If no activity, we keep it shown (per user request) but state is updated above.

        if (status.count > 0 || status.isProcessing) {
            container.classList.remove('hidden');
        } else {
            // Queue is empty and idle.
            // We keep it visible so user sees it is done, until they close it.
            // Optional: Change text to "All caught up" or similar?
            if (countEl.textContent === '0') {
                // It is 0 pending
            }
        }
    },

    reset() {
        try {
            this.capturedBlueprint = null;
            document.getElementById('cc-captured-name').textContent = '';
            document.getElementById('cc-captured-screenshot').src = '';
            document.getElementById('cc-component-name').value = '';

            document.getElementById('cc-pre-capture-view').classList.remove('hidden');
            document.getElementById('cc-post-capture-view').classList.add('hidden');

            this.showStatus("", false);
        } catch (e) {
            console.error("Reset exception:", e);
        }
    },

    showStatus(message, isError) {
        const statusEl = document.getElementById('cc-status-message');
        if (!message) {
            statusEl.innerHTML = ''; // Safe to clear
            return;
        }

        const color = isError ? '#ff4444' : '#00C851';
        statusEl.style.color = color;

        // Clear previous content safely
        statusEl.innerHTML = '';

        // Create container
        const contentDiv = document.createElement('div');
        contentDiv.className = 'cc-status-content';

        // Create message span
        const messageSpan = document.createElement('span');
        messageSpan.textContent = message; // Safe text insertion

        // Create close button
        const closeBtn = document.createElement('button');
        closeBtn.className = 'cc-status-close';
        closeBtn.innerHTML = '&times;'; // Safe entity

        // Assemble
        contentDiv.appendChild(messageSpan);
        contentDiv.appendChild(closeBtn);
        statusEl.appendChild(contentDiv);

        // Add close listener
        closeBtn.addEventListener('click', () => {
            statusEl.innerHTML = '';
        });
    },

    handleGlobalScan() {
        try {
            this.showStatus("Scanning global system...", false);

            import(chrome.runtime.getURL('global-scanner.js'))
                .then(module => {
                    const result = module.scanGlobalSystem();
                    console.log('🌍 GLOBAL SYSTEM SCAN:', result);

                    // Store result for saving
                    this.scannedDesignSystem = result;

                    this.showStatus("Scan Complete! Ready to save.", false);

                    // Toggle buttons
                    document.getElementById('cc-global-scan-btn').classList.add('hidden');
                    document.getElementById('cc-save-scan-btn').classList.remove('hidden');
                })
                .catch(err => {
                    console.error("Failed to load global scanner module:", err);
                    this.showStatus("Error loading scanner. Please reload page.", true);
                });
        } catch (e) {
            console.error("Global scan exception:", e);
            this.showStatus("Error during scan. Please reload page.", true);
        }
    },

    saveGlobalScan() {
        if (!this.scannedDesignSystem) {
            this.showStatus("No scan data found.", true);
            return;
        }

        this.showStatus("Saving Design System...", false);

        chrome.runtime.sendMessage({
            action: "saveDesignSystem",
            payload: this.scannedDesignSystem
        }, (response) => {
            if (chrome.runtime.lastError) {
                console.error("Save error:", chrome.runtime.lastError.message);
                this.showStatus("Error saving scan.", true);
                return;
            }

            if (response && response.success) {
                this.showStatus("Design System Saved Successfully!", false);
                // Reset UI
                document.getElementById('cc-save-scan-btn').classList.add('hidden');
                document.getElementById('cc-global-scan-btn').classList.remove('hidden');
                this.scannedDesignSystem = null;
            } else {
                this.showStatus("Failed to save: " + (response?.error || "Unknown error"), true);
            }
        });
    }
};
