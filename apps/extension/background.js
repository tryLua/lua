importScripts('config.js');

chrome.action.onClicked.addListener(async (tab) => {
    if (!tab.id) return;

    try {
        // Try to send message to existing content script
        await chrome.tabs.sendMessage(tab.id, { action: "toggleUIPanel" });
    } catch (error) {
        // Content script not loaded, inject it first
        console.log("Content script not found, injecting...");

        try {
            // Inject CSS
            await chrome.scripting.insertCSS({
                target: { tabId: tab.id },
                files: ['style.css']
            });

            // Inject content script
            await chrome.scripting.executeScript({
                target: { tabId: tab.id },
                files: ['config.js', 'content.js'] // Inject config here too if needed for manual injection
            });

            // Wait a bit for content script to initialize
            // Wait for content script to initialize using retry logic
            await sendMessageWithRetry(tab.id, { action: "toggleUIPanel" });
        } catch (injectionError) {
            console.error("Failed to inject content script:", injectionError);
        }
    }
});

// Listens for the message from the content script
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    switch (request.action) {
        case "login":
            handleLogin(sendResponse);
            return true;
        case "loginSuccess":
            handleLoginSuccess(request, sendResponse);
            return true;
        case "checkAuth":
            handleCheckAuth(sendResponse);
            return true;
        case "logout":
            handleLogout(sendResponse);
            return true;
        case "saveComponent":
            handleSaveComponent(request, sender, sendResponse);
            return true;
        case "saveDesignSystem":
            handleSaveDesignSystem(request, sender, sendResponse);
            return true;
        case "takeScreenshot":
            handleTakeScreenshot(request, sender, sendResponse);
            return true;
        case "takeCDPScreenshot":
            handleCDPScreenshot(request, sender, sendResponse);
            return true;
        default:
            return false;
    }
});

function handleLogin(sendResponse) {
    chrome.tabs.create({ url: `${config.WEB_URL}/login?redirect=extension` }, () => {
        sendResponse({ status: "login_initiated" });
    });
}

function handleLoginSuccess(request, sendResponse) {
    const userData = request.user || {};

    // Validate that we have required user data
    if (!userData.id) {
        console.error("Login failed - missing user ID");
        sendResponse({ status: "error", message: "Missing user ID" });
        return;
    }

    // Get the session token from cookies
    chrome.cookies.get({ url: config.WEB_URL, name: "better-auth.session_token" }, (cookie) => {
        const sessionToken = cookie ? cookie.value : null;

        if (!sessionToken) {
            console.warn("Session token cookie not found");
        } else {
            console.log("Session token found:", sessionToken.substring(0, 10) + "...");
        }

        // Sanitize user data - keep necessary fields including ID
        const userToStore = {
            id: userData.id,
            name: userData.name,
            email: userData.email,
            image: userData.image
        };

        chrome.storage.local.set({
            isAuthenticated: true,
            user: userToStore,
            sessionToken: sessionToken
        }, () => {
            console.log("User authenticated and token stored", userToStore);
            sendResponse({ status: "success" });

            // Broadcast to all tabs that auth state has changed
            chrome.tabs.query({}, (tabs) => {
                for (const tab of tabs) {
                    chrome.tabs.sendMessage(tab.id, {
                        action: "authUpdated",
                        isAuthenticated: true,
                        user: userToStore
                    }).catch(() => {
                        // Ignore errors for tabs that don't have the content script
                    });
                }
            });
        });
    });
}

function handleCheckAuth(sendResponse) {
    // Validate live session token from cookies (source of truth)
    chrome.cookies.get({ url: config.WEB_URL, name: "better-auth.session_token" }, async (cookie) => {
        const sessionToken = cookie ? cookie.value : null;

        if (!sessionToken) {
            chrome.storage.local.remove(["isAuthenticated", "user", "sessionToken"], () => {
                sendResponse({ isAuthenticated: false, user: null });
            });
            return;
        }

        try {
            const res = await fetch(`${config.API_URL}/api/extension/me`, {
                method: "GET",
                headers: {
                    "Authorization": `Bearer ${sessionToken}`
                }
            });

            if (!res.ok) {
                chrome.storage.local.remove(["isAuthenticated", "user", "sessionToken"], () => {
                    sendResponse({ isAuthenticated: false, user: null });
                });
                return;
            }

            const data = await res.json();
            const user = data?.user || null;

            chrome.storage.local.set(
                {
                    isAuthenticated: true,
                    user,
                    sessionToken
                },
                () => {
                    sendResponse({ isAuthenticated: true, user });
                }
            );
        } catch (e) {
            console.error("checkAuth validation failed", e);
            sendResponse({ isAuthenticated: false, user: null });
        }
    });
}

function handleLogout(sendResponse) {
    console.log("Logging out from extension (clearing local storage only)");
    // Clear local storage
    chrome.storage.local.remove(["isAuthenticated", "user", "sessionToken"], () => {
        sendResponse({ status: "logged_out" });
    });
}

function handleSaveComponent(request, sender, sendResponse) {
    console.log("--------------------------------------------------");
    console.log("📥 BACKGROUND: Received Component Data");
    console.log("--------------------------------------------------");
    console.log("Name:", request.payload.name);
    console.log("Folder:", request.payload.folder);
    console.log("Generated Code Preview:", request.payload.generatedCode ? request.payload.generatedCode.substring(0, 100) + "..." : "None");
    console.log("Full Payload:", request.payload);
    console.log("--------------------------------------------------");

    // Get auth data from storage
    chrome.storage.local.get(["user", "sessionToken"], async (result) => {
        const user = result.user;
        const sessionToken = result.sessionToken;

        if (!user || !sessionToken) {
            console.error("❌ Save failed: User not authenticated");
            sendResponse({ success: false, error: "Not authenticated" });
            return;
        }

        try {
            // Construct payload for API
            // API expects: { type: "COMPONENT_CAPTURE", data: { component: { html: ..., structure: { styles: ... } } }, user_id: ..., url: ... }

            // The blueprint from ui.js has styles at the root. We need to restructure it.
            // The blueprint from ui.js has styles at the root. We need to restructure it.
            const blueprint = request.payload.data;

            // Simplified Payload: We prioritize screenshot and formattedSpec text.
            const restructuredComponent = {
                screenshot: blueprint.screenshot,
                formattedSpec: blueprint.formattedSpec
            };

            const apiPayload = {
                type: "COMPONENT_CAPTURE",
                data: {
                    component: restructuredComponent,
                    meta: {
                        folder: request.payload.folder,
                        name: request.payload.name,
                        timestamp: request.payload.timestamp
                    }
                },
                user_id: user.id || "unknown",
                url: sender.tab.url
            };

            console.log("🚀 Sending to API:", apiPayload);

            const response = await fetch(`${config.API_URL}/api/extension/capture`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${sessionToken}`
                },
                body: JSON.stringify(apiPayload)
            });

            if (!response.ok) {
                const errorText = await response.text();
                let errorMessage = errorText;
                try {
                    const errorJson = JSON.parse(errorText);
                    if (errorJson.detail) errorMessage = errorJson.detail;
                } catch (e) {
                    // Not JSON, keep original text
                }
                throw new Error(errorMessage);
            }

            const responseData = await response.json();
            console.log("✅ Component saved successfully:", responseData);
            sendResponse({ success: true, data: responseData });

        } catch (error) {
            console.error("❌ Save failed:", error);
            console.error("Error name:", error.name);
            console.error("Error message:", error.message);
            console.error("API URL:", config.API_URL);

            // Provide more helpful error message
            let userMessage = error.message;
            if (error.name === "TypeError" && error.message.includes("fetch")) {
                userMessage = `Cannot connect to API server at ${config.API_URL}. Please ensure the API is running.`;
            }

            sendResponse({ success: false, error: userMessage });
        }
    });
}

function handleSaveDesignSystem(request, sender, sendResponse) {
    console.log("--------------------------------------------------");
    console.log("📥 BACKGROUND: Received Design System Data");
    console.log("--------------------------------------------------");

    // Get auth data from storage
    chrome.storage.local.get(["user", "sessionToken"], async (result) => {
        const user = result.user;
        const sessionToken = result.sessionToken;

        if (!user || !sessionToken) {
            console.error("❌ Save failed: User not authenticated");
            sendResponse({ success: false, error: "Not authenticated" });
            return;
        }

        try {
            const apiPayload = {
                type: "GLOBAL_SCAN",
                data: request.payload,
                user_id: user.id || "unknown",
                url: sender.tab.url
            };

            console.log("🚀 Sending Design System to API:", apiPayload);

            const response = await fetch(`${config.API_URL}/api/extension/capture`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${sessionToken}`
                },
                body: JSON.stringify(apiPayload)
            });

            if (!response.ok) {
                const errorText = await response.text();
                throw new Error(`API Error ${response.status}: ${errorText}`);
            }

            const responseData = await response.json();
            console.log("✅ Design System saved successfully:", responseData);
            sendResponse({ success: true, data: responseData });

        } catch (error) {
            console.error("❌ Save failed:", error);
            sendResponse({ success: false, error: error.message });
        }
    });
}

function handleTakeScreenshot(request, sender, sendResponse) {
    if (!sender.tab?.id) return;

    // Use native API to capture the visible tab
    chrome.tabs.captureVisibleTab(
        sender.tab.windowId,
        { format: "png" },
        (dataUrl) => {
            if (chrome.runtime.lastError) {
                console.error("Capture failed:", chrome.runtime.lastError.message);
                sendResponse({ error: chrome.runtime.lastError.message });
            } else {
                sendResponse({ dataUrl: dataUrl });
            }
        }
    );

    // Asynchronous response
    return true;
}

/**
 * Handle CDP-based screenshot using chrome.debugger API.
 * This captures a specific region of the page using Chrome DevTools Protocol.
 */
async function handleCDPScreenshot(request, sender, sendResponse) {
    const tabId = sender.tab?.id;
    if (!tabId) {
        sendResponse({ error: "No tab ID" });
        return;
    }

    const { clip, devicePixelRatio = 1 } = request;
    const debuggeeId = { tabId: tabId };

    console.log("📸 CDP request received:", { tabId, clip, devicePixelRatio });

    try {
        // Attach debugger to the tab
        await new Promise((resolve, reject) => {
            chrome.debugger.attach(debuggeeId, "1.3", () => {
                if (chrome.runtime.lastError) {
                    reject(new Error(chrome.runtime.lastError.message));
                } else {
                    resolve();
                }
            });
        });

        console.log("📸 CDP: Debugger attached to tab", tabId);

        // Take screenshot with clip region
        // Note: clip coordinates are viewport-relative (from getBoundingClientRect)
        const screenshotParams = {
            format: "png",
            quality: 100,
            clip: {
                x: Math.max(0, clip.x),  // Ensure non-negative
                y: Math.max(0, clip.y),  // Ensure non-negative
                width: clip.width,
                height: clip.height,
                scale: 1
            },
            // Enable captureBeyondViewport to ensure we capture the full element
            // even if part of it extends beyond the current viewport
            captureBeyondViewport: true,
            // Optimize for quality
            optimizeForSpeed: false
        };

        console.log("📸 CDP: Taking screenshot with params:", JSON.stringify(screenshotParams, null, 2));

        const result = await new Promise((resolve, reject) => {
            chrome.debugger.sendCommand(
                debuggeeId,
                "Page.captureScreenshot",
                screenshotParams,
                (response) => {
                    if (chrome.runtime.lastError) {
                        reject(new Error(chrome.runtime.lastError.message));
                    } else if (response && response.data) {
                        resolve(response.data);
                    } else {
                        reject(new Error("No screenshot data in CDP response"));
                    }
                }
            );
        });

        console.log("✅ CDP: Screenshot captured");

        // Detach debugger
        await new Promise((resolve) => {
            chrome.debugger.detach(debuggeeId, () => {
                if (chrome.runtime.lastError) {
                    console.warn("CDP detach warning:", chrome.runtime.lastError.message);
                }
                resolve();
            });
        });

        // Convert base64 to data URL
        const dataUrl = `data:image/png;base64,${result}`;
        sendResponse({ dataUrl: dataUrl });

    } catch (error) {
        console.error("❌ CDP screenshot error:", error);

        // Try to detach debugger on error
        try {
            await new Promise((resolve) => {
                chrome.debugger.detach(debuggeeId, () => resolve());
            });
        } catch (detachError) {
            // Ignore detach errors
        }

        sendResponse({ error: error.message });
    }
}

// Helper function to send message with retry logic
async function sendMessageWithRetry(tabId, message, maxRetries = 5) {
    for (let i = 0; i < maxRetries; i++) {
        try {
            await chrome.tabs.sendMessage(tabId, message);
            return; // Success
        } catch (error) {
            if (i === maxRetries - 1) {
                console.error(`Failed to send message after ${maxRetries} attempts:`, error);
                throw error;
            }
            // Exponential backoff: 100ms, 200ms, 400ms, 800ms, 1600ms
            const delay = 100 * Math.pow(2, i);
            await new Promise(resolve => setTimeout(resolve, delay));
        }
    }
}
