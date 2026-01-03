logger.info("Auth content script loaded on extension-success page");

const MAX_RETRIES = 5;

// Function to fetch user session from the backend using cookies
async function fetchUserSession(retryCount = 0) {
    try {
        logger.debug(
            `Fetching user session from backend... (Attempt ${retryCount + 1}/${MAX_RETRIES + 1})`,
        );

        // The cookies are automatically sent with this fetch request
        // because we have host_permissions for the web URL
        const response = await fetch(`${config.WEB_URL}/api/auth/get-session`, {
            credentials: 'include' // Include cookies in the request
        });

        if (!response.ok) {
            logger.error("Failed to fetch session", response.status);
            handleRetry(retryCount);
            return;
        }

        const data = await response.json();
        logger.debug("Session data from backend", data);

        if (data.session && data.user) {
            const user = {
                id: data.user.id,
                name: data.user.name,
                email: data.user.email
            };

            logger.info("Found user session, sending to background", user);

            // Notify background script that login was successful
            chrome.runtime.sendMessage({
                action: "loginSuccess",
                user: user
            }, (response) => {
                if (chrome.runtime.lastError) {
                    logger.error(
                        "Error sending message",
                        chrome.runtime.lastError.message,
                    );
                    return;
                }
                logger.debug("Login success message sent to background", response);
            });
        } else {
            logger.debug("No session found in response.");
            handleRetry(retryCount);
        }
    } catch (error) {
        logger.error("Error fetching session", error);
        handleRetry(retryCount);
    }
}

function handleRetry(retryCount) {
    if (retryCount < MAX_RETRIES) {
        const delay = 1000 * Math.pow(2, retryCount); // Exponential backoff: 1s, 2s, 4s, 8s, 16s
        logger.debug(`Retrying in ${delay}ms...`);
        setTimeout(() => fetchUserSession(retryCount + 1), delay);
    } else {
        logger.error("Max retries reached. Stopping session fetch.");
    }
}

// Start fetching user session
fetchUserSession();