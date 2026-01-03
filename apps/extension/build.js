const fs = require('fs');
const path = require('path');

// Read the config.js file to extract the WEB_URL
// Note: config.js is a client-side file, so we parse it manually
const configPath = path.join(__dirname, 'config.js');
const configContent = fs.readFileSync(configPath, 'utf8');

// Simple regex to extract WEB_URL
const webUrlMatch = configContent.match(/WEB_URL:\s*['"]([^'"]+)['"]/);
const webUrl = webUrlMatch ? webUrlMatch[1] : 'http://localhost:5173';

process.stdout.write(`Building manifest.json with WEB_URL: ${webUrl}\n`);

// Read the template
const templatePath = path.join(__dirname, 'manifest.template.json');
const templateContent = fs.readFileSync(templatePath, 'utf8');

// Replace placeholders
const manifestContent = templateContent.replace(/{{WEB_URL}}/g, webUrl);

// Write manifest.json
const manifestPath = path.join(__dirname, 'manifest.json');
fs.writeFileSync(manifestPath, manifestContent);

process.stdout.write('manifest.json generated successfully!\n');
