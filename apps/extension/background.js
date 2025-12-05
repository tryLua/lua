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

        // Sanitize user data - remove ID, keep only necessary fields
        const userToStore = {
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
    chrome.storage.local.get(["isAuthenticated", "user"], (result) => {
        console.log("checkAuth - storage contents:", result);
        sendResponse({
            isAuthenticated: result.isAuthenticated,
            user: result.user
        });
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
            const blueprint = request.payload.data;
            const restructuredComponent = {
                html: blueprint.html,
                structure: {
                    styles: blueprint.styles,
                    tag: blueprint.tag,
                    classes: blueprint.classes,
                    children: blueprint.children
                },
                screenshot: blueprint.screenshot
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
                throw new Error(`API Error ${response.status}: ${errorText}`);
            }

            const responseData = await response.json();
            console.log("✅ Component saved successfully:", responseData);
            sendResponse({ success: true, data: responseData });

        } catch (error) {
            console.error("❌ Save failed:", error);
            sendResponse({ success: false, error: error.message });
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

    const tabId = sender.tab.id;
    const targetId = request.targetId;

    // 1. Inject the html2canvas library
    chrome.scripting.executeScript({
        target: { tabId: tabId },
        files: ['html2canvas.min.js'],
    }, () => {
        if (chrome.runtime.lastError) {
            console.error("html2canvas injection failed:", chrome.runtime.lastError.message);
            sendResponse({ error: "html2canvas injection failed: " + chrome.runtime.lastError.message });
            return;
        }

        // 2. Inject and execute the function that uses html2canvas
        chrome.scripting.executeScript({
            target: { tabId: tabId },
            func: takeScreenshot,
            args: [targetId],
        }, (injectionResults) => {
            if (chrome.runtime.lastError) {
                console.error("Screenshot script execution failed:", chrome.runtime.lastError.message);
                sendResponse({ error: "Screenshot script execution failed: " + chrome.runtime.lastError.message });
                return;
            }

            if (injectionResults && injectionResults[0] && injectionResults[0].result) {
                sendResponse({ dataUrl: injectionResults[0].result });
            } else {
                // Check if html2canvas itself threw an error inside the page
                const errorResult = injectionResults[0]?.result?.error;
                if (errorResult) {
                    sendResponse({ error: `html2canvas error: ${errorResult}` });
                } else {
                    sendResponse({ error: "Failed to get screenshot data. The element might be empty or not renderable." });
                }
            }
        });
    });
}

// This function is injected into the target page to run html2canvas.
function takeScreenshot(targetId) {
    const element = document.getElementById(targetId);
    if (!element) {
        return { error: "Target element not found." };
    }

    // This code runs in the page's context, so we can use a try/catch
    // to handle errors from html2canvas and return them.
    try {
        // DIRECT CAPTURE STRATEGY
        // We capture the element directly to preserve styles and context.
        // The overlay and other UI elements should be hidden by the caller before this runs.

        return html2canvas(element, {
            useCORS: true,
            backgroundColor: null,
            scale: window.devicePixelRatio,
            logging: false,
            // allowTaint: false, // Default
            // foreignObjectRendering: false // Default
        }).then(canvas => {
            return canvas.toDataURL("image/png");
        }).catch(err => {
            console.error("html2canvas error:", err);
            throw err;
        });
    } catch (e) {
        return { error: e.toString() };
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
