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
                <div id="cc-auth-loading" class="cc-auth-loading">
                    <span class="cc-spinner" aria-hidden="true"></span>
                    <span>Checking session…</span>
                </div>
                <button id="cc-login-btn" class="cc-btn-login hidden">Login</button>
                <div id="cc-user-info" class="cc-user-info hidden">
                    <div class="cc-user-avatar">
                        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"></path>
                            <circle cx="12" cy="7" r="4"></circle>
                        </svg>
                    </div>
                    <span class="cc-user-status">User</span>
                </div>
            </div>

            <!-- Main Content -->
            <div id="cc-main-content" class="hidden">
                <!-- Help section for keyboard navigation -->
                <div class="cc-help-section">
                    <div class="cc-help-title">Keyboard shortcuts</div>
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
        </div>
    </div>
`;

// CSS for the UI panel
const panelCSS = `
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Instrument+Serif&display=swap');
    
    #component-capture-panel {
        position: fixed;
        top: 20px;
        right: 20px;
        width: 360px;
        background: #000000;
        border: 1px solid rgb(38 38 38);
        border-radius: 0px;
        clip-path: polygon(
            12px 0,
            calc(100% - 12px) 0,
            100% 12px,
            100% calc(100% - 12px),
            calc(100% - 12px) 100%,
            12px 100%,
            0 calc(100% - 12px),
            0 12px
        );
        box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55);
        backdrop-filter: blur(12px);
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
        border-bottom: 1px solid rgb(38 38 38);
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
        border-bottom: 1px solid rgb(38 38 38);
    }

    .cc-auth-loading {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 10px;
        width: 100%;
        padding: 12px 12px;
        background: rgb(10 10 10);
        border: 1px solid rgb(38 38 38);
        border-radius: 0px;
        color: rgba(255, 255, 255, 0.8);
        font-size: 13px;
        font-weight: 300;
    }

    .cc-spinner {
        width: 14px;
        height: 14px;
        border-radius: 9999px;
        border: 2px solid rgba(255, 255, 255, 0.18);
        border-top-color: rgba(255, 255, 255, 0.75);
        animation: cc-spin 0.8s linear infinite;
        flex: 0 0 auto;
    }

    @keyframes cc-spin {
        to { transform: rotate(360deg); }
    }
    
    .cc-btn-login {
        width: 100%;
        padding: 12px 20px;
        background: #ffffff;
        color: #000000;
        border: none;
        border-radius: 10px;
        font-weight: 500;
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
        padding: 10px 12px;
        background: rgb(10 10 10);
        border: 1px solid rgb(38 38 38);
        border-radius: 12px;
    }
    
    .cc-user-avatar {
        width: 32px;
        height: 32px;
        border-radius: 50%;
        background: rgb(23 23 23);
        display: flex;
        align-items: center;
        justify-content: center;
        color: rgba(255, 255, 255, 0.7);
    }
    
    .cc-user-status {
        flex: 1;
        font-weight: 300;
        font-size: 14px;
        color: #ffffff;
    }
    
    /* Help Section */
    .cc-help-section {
        background: rgb(10 10 10);
        border: 1px solid rgb(38 38 38);
        border-radius: 12px;
        padding: 14px;
        margin-bottom: 20px;
    }
    
    .cc-help-title {
        font-weight: 500;
        font-size: 12px;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 10px;
        color: rgba(255, 255, 255, 0.75);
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
        background: rgb(23 23 23);
        border: 1px solid rgb(38 38 38);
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
        font-weight: 300;
        font-size: 13px;
        color: rgba(255, 255, 255, 0.7);
    }
    
    #component-capture-panel input[type="text"],
    #component-capture-panel select {
        width: 100%;
        padding: 10px 14px;
        background: rgb(0 0 0);
        border: 1px solid rgb(38 38 38);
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
        border-color: rgba(255, 255, 255, 0.25);
        background: rgb(0 0 0);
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
        font-weight: 500;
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
    }
    
    .cc-btn-secondary {
        background: rgb(10 10 10);
        color: #ffffff;
        border: 1px solid rgb(38 38 38);
    }
    
    .cc-btn-secondary:hover {
        border-color: rgba(255, 255, 255, 0.25);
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
        border: 1px solid rgb(38 38 38);
        border-radius: 8px;
        background: rgb(0 0 0);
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
        color: rgba(255, 255, 255, 0.85);
    }
    
    .cc-status:not(:empty) {
        background: rgb(10 10 10);
        border: 1px solid rgb(38 38 38);
    }

    .cc-status.cc-status--error {
        color: rgba(255, 255, 255, 0.95);
        border-color: rgba(255, 255, 255, 0.22);
    }

    .cc-status.cc-status--ok {
        color: rgba(255, 255, 255, 0.95);
    }
    
    #component-capture-panel .hidden {
        display: none;
    }
`;

export const uiManager = {
    panel: null,
    capturedBlueprint: null,
    isPanelVisible: false,
    authChecking: false,

    createPanel() {
        const existingPanel = document.getElementById('component-capture-panel');
        if (existingPanel) {
            // If the DOM panel persists across extension reloads, it may not match the current
            // template (or may be partially removed). Recreate it if required elements are missing.
            const hasRequiredElements = Boolean(
                existingPanel.querySelector('#cc-close-btn') &&
                existingPanel.querySelector('#cc-auth-loading') &&
                existingPanel.querySelector('#cc-login-btn') &&
                existingPanel.querySelector('#cc-select-component-btn') &&
                existingPanel.querySelector('#cc-save-btn') &&
                existingPanel.querySelector('#cc-reset-btn')
            );

            if (!hasRequiredElements) {
                try { existingPanel.remove(); } catch (_) {}
            } else {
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

    setAuthCheckingState(isChecking) {
        this.authChecking = Boolean(isChecking);

        const root = this.panel || document;
        const authLoading = root.querySelector('#cc-auth-loading');
        const mainContent = root.querySelector('#cc-main-content');
        const loginBtn = root.querySelector('#cc-login-btn');
        const userInfo = root.querySelector('#cc-user-info');

        if (!authLoading || !mainContent || !loginBtn || !userInfo) return;

        authLoading.classList.toggle('hidden', !this.authChecking);

        if (this.authChecking) {
            loginBtn.classList.add('hidden');
            userInfo.classList.add('hidden');
            mainContent.classList.add('hidden');
        }
    },

    togglePanel() {
        if (!this.panel) this.createPanel();
        this.isPanelVisible = !this.isPanelVisible;
        this.panel.classList.toggle('hidden', !this.isPanelVisible);
    },

    addEventListeners() {
        const root = this.panel || document;
        const get = (id) => root.querySelector(`#${id}`);
        const bind = (id, event, handler) => {
            const el = get(id);
            if (!el) {
                console.warn(`UI panel missing #${id}; skipping listener.`);
                return;
            }
            el.addEventListener(event, handler);
        };

        // Main actions
        bind('cc-select-component-btn', 'click', () => this.startSelection());
        bind('cc-close-btn', 'click', () => this.togglePanel());

        // Auth actions
        bind('cc-login-btn', 'click', () => this.login());

        // Capture actions
        bind('cc-save-btn', 'click', () => this.save());
        bind('cc-reset-btn', 'click', () => this.reset());
    },

    checkAuth() {
        this.setAuthCheckingState(true);
        try {
            chrome.runtime.sendMessage({ action: "checkAuth" }, (response) => {
                if (chrome.runtime.lastError) {
                    console.log("Check auth error:", chrome.runtime.lastError.message);
                    this.setAuthCheckingState(false);
                    this.setAuthenticatedState(false);
                    // If context invalidated, we can't do much but maybe show a message if we could
                    return;
                }

                console.log("checkAuth response:", response);
                this.setAuthCheckingState(false);
                if (response && response.isAuthenticated) {
                    this.setAuthenticatedState(true, response.user);
                } else {
                    this.setAuthenticatedState(false);
                }
            });
        } catch (e) {
            console.log("Check auth exception:", e);
            this.setAuthCheckingState(false);
            this.setAuthenticatedState(false);
        }
    },

    setAuthenticatedState(isAuthenticated, user) {
        console.log("setAuthenticatedState called with:", { isAuthenticated, user });

        const root = this.panel || document;
        const authSection = root.querySelector('#cc-auth-section');
        const mainContent = root.querySelector('#cc-main-content');
        const loginBtn = root.querySelector('#cc-login-btn');
        const userInfo = root.querySelector('#cc-user-info');
        const userStatus = userInfo ? userInfo.querySelector('.cc-user-status') : null;
        const authLoading = root.querySelector('#cc-auth-loading');

        if (!authSection || !mainContent || !loginBtn || !userInfo || !userStatus || !authLoading) {
            console.warn('UI elements missing; cannot update auth state.');
            return;
        }

        // Auth check completed at this point.
        authLoading.classList.add('hidden');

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
                this.showStatus("No component captured to save.", true);
                return;
            }

            const saveBtn = document.getElementById('cc-save-btn');
            const originalText = saveBtn.textContent;
            saveBtn.textContent = 'Saving...';
            saveBtn.disabled = true;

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
                // Reset button
                saveBtn.textContent = originalText;
                saveBtn.disabled = false;

                if (chrome.runtime.lastError) {
                    console.error("Save error:", chrome.runtime.lastError.message);
                    this.showStatus("Error saving component. Please reload page.", true);
                    return;
                }

                console.log("Save response:", response);
                if (response && response.success) {
                    this.showStatus("Component saved!", false);
                    setTimeout(() => this.reset(), 2000);
                } else {
                    this.showStatus(response.error || "Failed to save component.", true);
                }
            });

        } catch (e) {
            console.error("Save exception:", e);
            this.showStatus("Error saving. Please reload page.", true);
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
        statusEl.textContent = message;
        statusEl.classList.remove('cc-status--error', 'cc-status--ok');
        statusEl.classList.add(isError ? 'cc-status--error' : 'cc-status--ok');

        if (message) {
            setTimeout(() => {
                statusEl.textContent = '';
            }, 3000);
        }
    },

};
