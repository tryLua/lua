// ============================================================================
// GLOBAL SYSTEM SCANNER
// Ported from luna/extension/extension/content.js
// ============================================================================

export function scanGlobalSystem() {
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
