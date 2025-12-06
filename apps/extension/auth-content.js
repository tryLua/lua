console.log("Auth content script loaded on extension-success page");

const MAX_RETRIES = 5;

// Function to fetch user session from the backend using cookies
async function fetchUserSession(retryCount = 0) {
    try {
        console.log(`Fetching user session from backend... (Attempt ${retryCount + 1}/${MAX_RETRIES + 1})`);

        // The cookies are automatically sent with this fetch request
        // because we have host_permissions for the web URL
        const response = await fetch(`${config.WEB_URL}/api/auth/get-session`, {
            credentials: 'include' // Include cookies in the request
        });

        if (!response.ok) {
            console.error("Failed to fetch session:", response.status);
            handleRetry(retryCount);
            return;
        }

        const data = await response.json();
        console.log("Session data from backend:", data);

        if (data.session && data.user) {
            const user = {
                id: data.user.id,
                name: data.user.name,
                email: data.user.email
            };

            console.log("Found user session, sending to background:", user);

            // Notify background script that login was successful
            chrome.runtime.sendMessage({
                action: "loginSuccess",
                user: user
            }, (response) => {
                if (chrome.runtime.lastError) {
                    console.error("Error sending message:", chrome.runtime.lastError.message);
                    return;
                }
                console.log("Login success message sent to background", response);
            });
        } else {
            console.log("No session found in response.");
            handleRetry(retryCount);
        }
    } catch (error) {
        console.error("Error fetching session:", error);
        handleRetry(retryCount);
    }
}

function handleRetry(retryCount) {
    if (retryCount < MAX_RETRIES) {
        const delay = 1000 * Math.pow(2, retryCount); // Exponential backoff: 1s, 2s, 4s, 8s, 16s
        console.log(`Retrying in ${delay}ms...`);
        setTimeout(() => fetchUserSession(retryCount + 1), delay);
    } else {
        console.error("Max retries reached. Stopping session fetch.");
    }
}

// Start fetching user session
fetchUserSession();