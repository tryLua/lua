// ============================================================================
// DUAL-MODE DESIGN EXTRACTION EXTENSION
// Mode 1: Global System Scanner
// Mode 2: Component Selector & Serializer
// ============================================================================

// State
let selectorMode = false;
let overlayElement = null;
let selectedElement = null;

// Message listener
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === 'scan_global') {
        const result = scanGlobalSystem();
        console.log('🌍 GLOBAL SYSTEM SCAN:', JSON.stringify(result, null, 2));
        sendResponse({ status: 'ok', data: result });
    } else if (request.action === 'capture_component') {
        startComponentSelector();
        sendResponse({ status: 'ok' });
    }
    return true;
});

// ============================================================================
// MODE 1: GLOBAL SYSTEM SCANNER
// ============================================================================

function scanGlobalSystem() {
    return {
        meta: {
            url: window.location.href,
            title: document.title,
            viewport: {
                width: window.innerWidth,
                height: window.innerHeight
            },
            capturedAt: new Date().toISOString()
        },
        globalSystem: {
            breakpoints: extractBreakpoints(),
            pageWrapper: detectPageWrapper(),
            tokens: aggregateTokens(),
            rootBackground: window.getComputedStyle(document.body).backgroundColor,
            rootFont: window.getComputedStyle(document.body).fontFamily
        }
    };
}

// --- Breakpoint Detector ---
function extractBreakpoints() {
    const breakpoints = new Set();

    try {
        Array.from(document.styleSheets).forEach(sheet => {
            try {
                Array.from(sheet.cssRules || []).forEach(rule => {
                    if (rule instanceof CSSMediaRule) {
                        const text = rule.conditionText || rule.media.mediaText;
                        // Match min-width and max-width
                        const matches = text.matchAll(/(min|max)-width:\s*(\d+)px/g);
                        for (const match of matches) {
                            breakpoints.add(parseInt(match[2]));
                        }
                    }
                });
            } catch (e) {
                // CORS blocked stylesheet
            }
        });
    } catch (e) {
        console.warn('Could not access stylesheets:', e);
    }

    return Array.from(breakpoints).sort((a, b) => a - b);
}

// --- Wrapper Detector ---
function detectPageWrapper() {
    const defaultWrapper = {
        detected: false,
        maxWidth: null,
        borders: {},
        backgroundPattern: null
    };

    // Check body's direct children
    const bodyChildren = Array.from(document.body.children);

    for (const child of bodyChildren) {
        const style = window.getComputedStyle(child);

        // Check for centering
        const isCentered = (style.marginLeft === 'auto' || style.marginRight === 'auto') ||
            (style.marginInline === 'auto');

        // Check for max-width constraint
        const hasMaxWidth = style.maxWidth && style.maxWidth !== 'none';

        // Check for borders (the grid lines)
        const hasBorders = style.borderLeftWidth !== '0px' ||
            style.borderRightWidth !== '0px' ||
            style.borderTopWidth !== '0px' ||
            style.borderBottomWidth !== '0px';

        if ((isCentered && hasMaxWidth) || hasBorders) {
            const wrapper = {
                detected: true,
                maxWidth: style.maxWidth !== 'none' ? style.maxWidth : null,
                borders: {},
                backgroundPattern: null
            };

            // Capture borders
            if (style.borderTopWidth !== '0px') {
                wrapper.borders.top = `${style.borderTopWidth} ${style.borderTopStyle} ${style.borderTopColor}`;
            }
            if (style.borderRightWidth !== '0px') {
                wrapper.borders.right = `${style.borderRightWidth} ${style.borderRightStyle} ${style.borderRightColor}`;
            }
            if (style.borderBottomWidth !== '0px') {
                wrapper.borders.bottom = `${style.borderBottomWidth} ${style.borderBottomStyle} ${style.borderBottomColor}`;
            }
            if (style.borderLeftWidth !== '0px') {
                wrapper.borders.left = `${style.borderLeftWidth} ${style.borderLeftStyle} ${style.borderLeftColor}`;
            }

            // Check for background patterns
            if (style.backgroundImage && style.backgroundImage !== 'none') {
                wrapper.backgroundPattern = style.backgroundImage;
            }

            return wrapper;
        }
    }

    return defaultWrapper;
}

// --- Token Aggregator ---
function aggregateTokens() {
    const colorMap = new Map();
    const fontFamilyMap = new Map();
    const fontSizeSet = new Set();
    const fontWeightSet = new Set();
    const spacingValues = [];
    const borderStyleMap = new Map();
    const radiusSet = new Set();

    // Traverse all visible elements
    const walker = document.createTreeWalker(
        document.body,
        NodeFilter.SHOW_ELEMENT,
        {
            acceptNode: (node) => isVisible(node) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT
        }
    );

    let node = document.body;
    processTokenNode(node, colorMap, fontFamilyMap, fontSizeSet, fontWeightSet, spacingValues, borderStyleMap, radiusSet);

    while (walker.nextNode()) {
        processTokenNode(walker.currentNode, colorMap, fontFamilyMap, fontSizeSet, fontWeightSet, spacingValues, borderStyleMap, radiusSet);
    }

    // Process and return
    return {
        colors: {
            palette: sortMapByFrequency(colorMap).map(([value, count]) => ({
                value,
                count,
                usage: guessColorUsage(value, colorMap)
            }))
        },
        typography: {
            families: sortMapByFrequency(fontFamilyMap).map(([name, count]) => ({ name, count })),
            sizeScale: Array.from(fontSizeSet).map(s => parseFloat(s)).sort((a, b) => a - b),
            weightScale: Array.from(fontWeightSet).sort()
        },
        spacing: {
            baselineGrid: calculateGCD(spacingValues),
            scale: frequencyCount(spacingValues).map(([value, count]) => ({ value, count }))
        },
        borders: {
            styles: sortMapByFrequency(borderStyleMap).map(([value, count]) => ({ value, count }))
        },
        radius: {
            scale: Array.from(radiusSet).filter(r => r !== '0px').sort()
        }
    };
}

function processTokenNode(el, colorMap, fontFamilyMap, fontSizeSet, fontWeightSet, spacingValues, borderStyleMap, radiusSet) {
    const style = window.getComputedStyle(el);

    // Colors
    if (style.color && style.color !== 'rgba(0, 0, 0, 0)') {
        colorMap.set(style.color, (colorMap.get(style.color) || 0) + 1);
    }
    if (style.backgroundColor && style.backgroundColor !== 'rgba(0, 0, 0, 0)' && style.backgroundColor !== 'transparent') {
        colorMap.set(style.backgroundColor, (colorMap.get(style.backgroundColor) || 0) + 1);
    }
    if (style.borderColor && style.borderColor !== 'rgb(0, 0, 0)') {
        colorMap.set(style.borderColor, (colorMap.get(style.borderColor) || 0) + 1);
    }

    // Typography
    if (style.fontFamily) {
        fontFamilyMap.set(style.fontFamily, (fontFamilyMap.get(style.fontFamily) || 0) + 1);
    }
    if (style.fontSize) fontSizeSet.add(style.fontSize);
    if (style.fontWeight) fontWeightSet.add(style.fontWeight);

    // Spacing
    ['marginTop', 'marginRight', 'marginBottom', 'marginLeft',
        'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'gap'].forEach(prop => {
            const value = style[prop];
            if (value && value !== '0px' && value !== 'auto' && value.endsWith('px')) {
                spacingValues.push(parseFloat(value));
            }
        });

    // Borders
    if (style.borderStyle && style.borderStyle !== 'none' && style.borderWidth !== '0px') {
        const borderStr = `${style.borderWidth} ${style.borderStyle} ${style.borderColor}`;
        borderStyleMap.set(borderStr, (borderStyleMap.get(borderStr) || 0) + 1);
    }

    // Radius
    if (style.borderRadius) radiusSet.add(style.borderRadius);
}

// Utilities
function sortMapByFrequency(map) {
    return Array.from(map.entries())
        .filter(([_, count]) => count >= 3) // Filter noise
        .sort((a, b) => b[1] - a[1]);
}

function guessColorUsage(color, colorMap) {
    // Simple heuristic - could be improved
    return 'bg'; // Placeholder
}

function frequencyCount(arr) {
    const map = new Map();
    arr.forEach(v => {
        const key = `${v}px`;
        map.set(key, (map.get(key) || 0) + 1);
    });
    return sortMapByFrequency(map);
}

function calculateGCD(values) {
    if (values.length === 0) return 0;

    const integers = values.filter(v => Number.isInteger(v) && v > 0);
    if (integers.length === 0) return 0;

    const gcd = (a, b) => (!b ? a : gcd(b, a % b));

    let result = integers[0];
    for (let i = 1; i < integers.length; i++) {
        result = gcd(result, integers[i]);
        if (result === 1) return 1;
    }

    return result;
}

// ============================================================================
// MODE 2: COMPONENT SELECTOR
// ============================================================================

function startComponentSelector() {
    if (selectorMode) return;

    selectorMode = true;
    selectedElement = null;

    // Create overlay
    overlayElement = document.createElement('div');
    overlayElement.style.cssText = `
        position: fixed;
        pointer-events: none;
        border: 2px solid #4173F0;
        background-color: rgba(65, 115, 240, 0.1);
        z-index: 999999;
        transition: all 0.1s ease;
    `;
    document.body.appendChild(overlayElement);

    // Add listeners
    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('click', handleClick, { capture: true });
    document.addEventListener('keydown', handleKeyDown);

    console.log('🎯 Component Selector Active. Hover to select, ↑ for parent, Click to capture, Esc to cancel.');
}

function stopComponentSelector() {
    selectorMode = false;

    if (overlayElement) {
        overlayElement.remove();
        overlayElement = null;
    }

    document.removeEventListener('mousemove', handleMouseMove);
    document.removeEventListener('click', handleClick, { capture: true });
    document.removeEventListener('keydown', handleKeyDown);
}

function handleMouseMove(e) {
    if (!selectorMode) return;

    const target = e.target;
    if (target === overlayElement) return;

    selectedElement = target;
    updateOverlay(target);
}

function handleKeyDown(e) {
    if (!selectorMode) return;

    if (e.key === 'Escape') {
        stopComponentSelector();
        console.log('❌ Selector cancelled');
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (selectedElement && selectedElement.parentElement) {
            selectedElement = selectedElement.parentElement;
            updateOverlay(selectedElement);
        }
    }
}

function handleClick(e) {
    if (!selectorMode) return;

    e.preventDefault();
    e.stopPropagation();

    const target = selectedElement || e.target;
    stopComponentSelector();

    // Serialize and output
    const result = {
        meta: {
            url: window.location.href,
            title: document.title,
            viewport: {
                width: window.innerWidth,
                height: window.innerHeight
            },
            capturedAt: new Date().toISOString()
        },
        component: {
            id: `component_${Date.now()}`,
            typeGuess: target.tagName.toLowerCase(),
            boundingBox: target.getBoundingClientRect(),
            html: getOptimizedHTML(target),
            structure: serializeComponent(target)
        }
    };

    console.log('📦 COMPONENT CAPTURED:', JSON.stringify(result, null, 2));
}

function updateOverlay(element) {
    if (!overlayElement) return;

    const rect = element.getBoundingClientRect();
    overlayElement.style.top = `${rect.top}px`;
    overlayElement.style.left = `${rect.left}px`;
    overlayElement.style.width = `${rect.width}px`;
    overlayElement.style.height = `${rect.height}px`;
}

// ============================================================================
// COMPONENT SERIALIZER
// ============================================================================

function serializeComponent(element, maxDepth = 10) {
    if (maxDepth === 0) return null;
    if (!isVisible(element)) return null;

    const style = window.getComputedStyle(element);
    const node = {
        tag: element.tagName.toLowerCase(),
        hints: {
            id: element.id || undefined,
            classes: element.className ? Array.from(element.classList) : undefined
        },
        styles: extractStyles(element, style),
        children: []
    };

    // Asset handling
    if (element.tagName === 'IMG') {
        node.assets = { type: 'img', src: 'PLACEHOLDER' };
    }

    // Text content (for leaf nodes)
    if (element.children.length === 0 && element.textContent.trim()) {
        node.hints.textContent = element.textContent.trim().substring(0, 100);
    }

    // Recurse
    node.children = Array.from(element.children)
        .map(child => serializeComponent(child, maxDepth - 1))
        .filter(Boolean);

    return node;
}

function getOptimizedHTML(element) {
    if (!element) return '';

    const clone = element.cloneNode(true);

    // Remove scripts and styles
    const scriptsAndStyles = clone.querySelectorAll('script, style, link[rel="stylesheet"]');
    scriptsAndStyles.forEach(el => el.remove());

    // Strip SVG content
    const svgs = clone.querySelectorAll('svg');
    svgs.forEach(svg => {
        svg.innerHTML = '<!-- SVG -->';
        svg.setAttribute('width', '24'); // Placeholder size
        svg.setAttribute('height', '24');
    });

    // Truncate large data URIs
    const images = clone.querySelectorAll('img');
    images.forEach(img => {
        if (img.src && img.src.startsWith('data:image') && img.src.length > 100) {
            img.src = 'data:image/...[truncated]';
        }
    });

    // Remove comments
    const walker = document.createTreeWalker(clone, NodeFilter.SHOW_COMMENT);
    const comments = [];
    while (walker.nextNode()) comments.push(walker.currentNode);
    comments.forEach(c => c.remove());

    return clone.outerHTML;
}

function extractStyles(element, style) {
    const styles = {
        layout: {},
        box: {},
        visuals: {},
        borders: {}
    };

    // Layout
    if (style.display !== 'block') styles.layout.display = style.display;
    if (style.display === 'flex' || style.display === 'inline-flex') {
        if (style.flexDirection !== 'row') styles.layout.flexDirection = style.flexDirection;
        if (style.justifyContent !== 'normal') styles.layout.justifyContent = style.justifyContent;
        if (style.alignItems !== 'normal') styles.layout.alignItems = style.alignItems;
        if (style.gap !== '0px') styles.layout.gap = style.gap;
    }
    if (style.display === 'grid' || style.display === 'inline-grid') {
        if (style.gridTemplateColumns !== 'none') styles.layout.gridTemplateColumns = style.gridTemplateColumns;
        if (style.gridTemplateRows !== 'none') styles.layout.gridTemplateRows = style.gridTemplateRows;
        if (style.gap !== '0px') styles.layout.gap = style.gap;
    }

    // Box model
    if (style.width !== 'auto') styles.box.width = style.width;
    if (style.height !== 'auto') styles.box.height = style.height;
    if (style.maxWidth !== 'none') styles.box.maxWidth = style.maxWidth;
    if (style.margin !== '0px') styles.box.margin = style.margin;
    if (style.padding !== '0px') styles.box.padding = style.padding;
    if (style.position !== 'static') styles.box.position = style.position;

    // Visuals
    if (style.backgroundColor && style.backgroundColor !== 'rgba(0, 0, 0, 0)' && style.backgroundColor !== 'transparent') {
        styles.visuals.background = style.backgroundColor;
    }
    if (style.color) styles.visuals.color = style.color;
    if (style.borderRadius !== '0px') styles.visuals.borderRadius = style.borderRadius;
    if (style.opacity !== '1') styles.visuals.opacity = style.opacity;
    if (style.boxShadow !== 'none') styles.visuals.boxShadow = style.boxShadow;
    if (style.zIndex !== 'auto') styles.visuals.zIndex = style.zIndex;

    // Borders (explicit tracking)
    if (style.borderTopWidth !== '0px') {
        styles.borders.top = `${style.borderTopWidth} ${style.borderTopStyle} ${style.borderTopColor}`;
    }
    if (style.borderRightWidth !== '0px') {
        styles.borders.right = `${style.borderRightWidth} ${style.borderRightStyle} ${style.borderRightColor}`;
    }
    if (style.borderBottomWidth !== '0px') {
        styles.borders.bottom = `${style.borderBottomWidth} ${style.borderBottomStyle} ${style.borderBottomColor}`;
    }
    if (style.borderLeftWidth !== '0px') {
        styles.borders.left = `${style.borderLeftWidth} ${style.borderLeftStyle} ${style.borderLeftColor}`;
    }

    // Clean up empty objects
    Object.keys(styles).forEach(key => {
        if (Object.keys(styles[key]).length === 0) {
            delete styles[key];
        }
    });

    return styles;
}

// ============================================================================
// UTILITIES
// ============================================================================

function isVisible(el) {
    if (el.nodeType !== Node.ELEMENT_NODE) return false;
    const style = window.getComputedStyle(el);
    return (
        style.display !== 'none' &&
        style.visibility !== 'hidden' &&
        style.opacity !== '0' &&
        el.getBoundingClientRect().width > 0 &&
        el.getBoundingClientRect().height > 0
    );
}
