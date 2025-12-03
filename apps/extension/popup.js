document.getElementById('scanGlobal').addEventListener('click', () => {
    sendMessageToContentScript('scan_global', 'Scanning global system...');
});

document.getElementById('captureComponent').addEventListener('click', () => {
    sendMessageToContentScript('capture_component', 'Selector activated! Check the page.');
    setTimeout(() => window.close(), 500); // Close popup so user can interact
});

function sendMessageToContentScript(action, statusText) {
    const statusDiv = document.getElementById('status');
    statusDiv.textContent = statusText || 'Working...';
    statusDiv.className = 'status';

    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
        if (tabs.length === 0) {
            statusDiv.textContent = 'Error: No active tab found.';
            statusDiv.className = 'status error';
            return;
        }

        chrome.tabs.sendMessage(tabs[0].id, { action: action }, (response) => {
            if (chrome.runtime.lastError) {
                statusDiv.textContent = 'Injecting script...';
                chrome.scripting.executeScript({
                    target: { tabId: tabs[0].id },
                    files: ['content.js']
                }, () => {
                    if (chrome.runtime.lastError) {
                        statusDiv.textContent = 'Error: ' + chrome.runtime.lastError.message;
                        statusDiv.className = 'status error';
                    } else {
                        chrome.tabs.sendMessage(tabs[0].id, { action: action }, (resp) => {
                            if (chrome.runtime.lastError) {
                                statusDiv.textContent = 'Error: ' + chrome.runtime.lastError.message;
                                statusDiv.className = 'status error';
                            } else {
                                statusDiv.textContent = 'Done! Check console for results.';
                                statusDiv.className = 'status success';
                            }
                        });
                    }
                });
            } else {
                statusDiv.textContent = 'Done! Check console for results.';
                statusDiv.className = 'status success';
            }
        });
    });
}
