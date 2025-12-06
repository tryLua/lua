const config = {
    API_URL: 'http://localhost:8000',
    WEB_URL: 'http://localhost:5173'
};

// Make it available in different contexts
if (typeof self !== 'undefined') {
    self.config = config;
} else if (typeof window !== 'undefined') {
    window.config = config;
} else if (typeof global !== 'undefined') {
    global.config = config;
}
