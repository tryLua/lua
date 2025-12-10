/**
 * Component Specification Generator v2 - FULL CONTEXT
 * 
 * Captures COMPLETE context for LLM recreation:
 * - Full CSS for every element
 * - All border details
 * - Complete animation CSS and inline styles
 * - @keyframes from stylesheets
 */

// ============================================================================
// MAIN EXPORT
// ============================================================================

export function generateComponentSpec(element, componentName = 'Component') {
    const spec = [];

    spec.push(`╔══════════════════════════════════════════════════════════════════════════════╗`);
    spec.push(`║  COMPONENT: ${componentName.padEnd(65)}║`);
    spec.push(`╚══════════════════════════════════════════════════════════════════════════════╝`);
    spec.push('');

    // 1. Component Overview
    spec.push('═══ OVERVIEW ═══');
    spec.push(`Type: ${detectType(element)}`);
    spec.push(`Dimensions: ${Math.round(element.offsetWidth)}px × ${Math.round(element.offsetHeight)}px`);
    spec.push('');

    // 2. Design Tokens (colors, fonts)
    spec.push('═══ DESIGN TOKENS ═══');
    const tokens = extractDesignTokens(element);
    spec.push(`Fonts: ${tokens.fonts.join(', ') || 'system default'}`);
    spec.push(`Background Colors: ${tokens.bgColors.join(', ')}`);
    spec.push(`Text Colors: ${tokens.textColors.join(', ')}`);
    spec.push(`Border Colors: ${tokens.borderColors.join(', ') || 'none'}`);
    spec.push('');

    // 3. All Borders in Component
    spec.push('═══ BORDERS ═══');
    const borders = extractAllBorders(element);
    if (borders.length > 0) {
        for (const b of borders) {
            spec.push(`${b.element}: ${b.border}`);
        }
    } else {
        spec.push('No borders detected');
    }
    spec.push('');

    // 4. Layout Structure
    spec.push('═══ LAYOUT STRUCTURE ═══');
    spec.push(describeStructure(element, 0));
    spec.push('');

    // 5. Complete CSS per Element
    spec.push('═══ COMPLETE CSS (element by element) ═══');
    spec.push(extractCompleteCSSTree(element, 0));
    spec.push('');

    // 6. Animations - FULL DETAIL
    spec.push('═══ ANIMATIONS ═══');
    const animInfo = extractFullAnimationInfo(element);
    spec.push(animInfo);
    spec.push('');

    // 7. @keyframes from stylesheets
    spec.push('═══ @KEYFRAMES (from stylesheets) ═══');
    const keyframes = extractAllKeyframes();
    spec.push(keyframes || 'No @keyframes found');
    spec.push('');

    // 8. Raw HTML
    spec.push('═══ RAW HTML ═══');
    spec.push(getCleanHTML(element));

    return spec.join('\n');
}

// ============================================================================
// EXTRACT DESIGN TOKENS
// ============================================================================

function extractDesignTokens(element) {
    const fonts = new Set();
    const bgColors = new Set();
    const textColors = new Set();
    const borderColors = new Set();

    function process(el) {
        const s = window.getComputedStyle(el);

        // Font
        const font = s.fontFamily.split(',')[0].replace(/['"]/g, '').trim();
        if (font && !font.includes('ui-sans-serif') && !font.includes('system-ui')) {
            fonts.add(font);
        }

        // Background
        const bg = s.backgroundColor;
        if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') {
            bgColors.add(rgbToHex(bg));
        }

        // Text
        textColors.add(rgbToHex(s.color));

        // Border
        if (parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== 'none') {
            borderColors.add(rgbToHex(s.borderTopColor));
        }

        for (const child of el.children) process(child);
    }

    process(element);

    return {
        fonts: [...fonts].slice(0, 5),
        bgColors: [...bgColors].slice(0, 10),
        textColors: [...textColors].slice(0, 10),
        borderColors: [...borderColors].slice(0, 5)
    };
}

// ============================================================================
// EXTRACT ALL BORDERS
// ============================================================================

function extractAllBorders(element) {
    const borders = [];

    function process(el, path = '') {
        const s = window.getComputedStyle(el);
        const tag = el.tagName.toLowerCase();
        const id = el.id ? `#${el.id}` : '';
        const cls = el.className && typeof el.className === 'string' ? `.${el.className.split(' ')[0]}` : '';
        const selector = `${tag}${id}${cls}` || tag;

        // Check all sides
        const top = parseFloat(s.borderTopWidth);
        const right = parseFloat(s.borderRightWidth);
        const bottom = parseFloat(s.borderBottomWidth);
        const left = parseFloat(s.borderLeftWidth);

        if (top > 0 || right > 0 || bottom > 0 || left > 0) {
            const borderInfo = [];
            if (top > 0) borderInfo.push(`top: ${s.borderTopWidth} ${s.borderTopStyle} ${s.borderTopColor}`);
            if (right > 0) borderInfo.push(`right: ${s.borderRightWidth} ${s.borderRightStyle} ${s.borderRightColor}`);
            if (bottom > 0) borderInfo.push(`bottom: ${s.borderBottomWidth} ${s.borderBottomStyle} ${s.borderBottomColor}`);
            if (left > 0) borderInfo.push(`left: ${s.borderLeftWidth} ${s.borderLeftStyle} ${s.borderLeftColor}`);

            // Also add radius if present
            if (s.borderRadius && s.borderRadius !== '0px') {
                borderInfo.push(`radius: ${s.borderRadius}`);
            }

            borders.push({
                element: path + selector,
                border: borderInfo.join('; ')
            });
        }

        for (let i = 0; i < el.children.length; i++) {
            process(el.children[i], path + selector + ' > ');
        }
    }

    process(element);
    return borders;
}

// ============================================================================
// DESCRIBE STRUCTURE
// ============================================================================

function describeStructure(element, depth) {
    const lines = [];
    const indent = '  '.repeat(depth);
    const tag = element.tagName.toLowerCase();
    const s = window.getComputedStyle(element);

    // Skip hidden
    if (s.display === 'none') return '';

    // Build description
    let desc = `${indent}${tag}`;

    // Add ID/class
    if (element.id) desc += `#${element.id}`;
    if (element.className && typeof element.className === 'string') {
        const firstClass = element.className.split(' ')[0];
        if (firstClass) desc += `.${firstClass}`;
    }

    // Add layout info
    if (s.display === 'grid') {
        const cols = s.gridTemplateColumns.split(/\s+/).filter(c => c && c !== 'none').length;
        desc += ` [GRID: ${cols} cols, gap: ${s.gap}]`;
    } else if (s.display === 'flex') {
        desc += ` [FLEX: ${s.flexDirection}, justify: ${s.justifyContent}, align: ${s.alignItems}]`;
    }

    // Add text content if leaf
    const text = getDirectText(element);
    if (text) {
        const shortText = text.length > 40 ? text.slice(0, 40) + '...' : text;
        desc += ` "${shortText}"`;
    }

    lines.push(desc);

    // Children
    for (const child of element.children) {
        const childDesc = describeStructure(child, depth + 1);
        if (childDesc) lines.push(childDesc);
    }

    return lines.join('\n');
}

// ============================================================================
// EXTRACT COMPLETE CSS TREE
// ============================================================================

function extractCompleteCSSTree(element, depth) {
    const lines = [];
    const indent = '  '.repeat(depth);
    const tag = element.tagName.toLowerCase();
    const s = window.getComputedStyle(element);

    if (s.display === 'none') return '';
    if (['script', 'style', 'noscript'].includes(tag)) return '';

    // Element identifier
    let selector = tag;
    if (element.id) selector += `#${element.id}`;
    if (element.className && typeof element.className === 'string') {
        selector += `.${element.className.split(' ').slice(0, 2).join('.')}`;
    }

    lines.push(`${indent}${selector} {`);

    // ALL important CSS properties
    const props = [
        // Layout
        ['display', s.display],
        ['position', s.position !== 'static' ? s.position : null],
        ['top', s.position !== 'static' && s.top !== 'auto' ? s.top : null],
        ['left', s.position !== 'static' && s.left !== 'auto' ? s.left : null],
        ['z-index', s.zIndex !== 'auto' ? s.zIndex : null],

        // Dimensions
        ['width', s.width],
        ['height', s.height],
        ['min-width', s.minWidth !== '0px' ? s.minWidth : null],
        ['max-width', s.maxWidth !== 'none' ? s.maxWidth : null],

        // Flex/Grid
        ['flex-direction', s.display.includes('flex') ? s.flexDirection : null],
        ['justify-content', s.display.includes('flex') || s.display === 'grid' ? s.justifyContent : null],
        ['align-items', s.display.includes('flex') || s.display === 'grid' ? s.alignItems : null],
        ['gap', s.gap !== 'normal' && s.gap !== '0px' ? s.gap : null],
        ['grid-template-columns', s.display === 'grid' ? s.gridTemplateColumns : null],

        // Spacing
        ['padding', s.padding !== '0px' ? s.padding : null],
        ['margin', s.margin !== '0px' ? s.margin : null],

        // Typography
        ['font-family', s.fontFamily],
        ['font-size', s.fontSize],
        ['font-weight', s.fontWeight !== '400' ? s.fontWeight : null],
        ['line-height', s.lineHeight],
        ['letter-spacing', s.letterSpacing !== 'normal' ? s.letterSpacing : null],
        ['text-align', s.textAlign !== 'start' && s.textAlign !== 'left' ? s.textAlign : null],
        ['color', s.color],

        // Background
        ['background-color', s.backgroundColor !== 'rgba(0, 0, 0, 0)' ? s.backgroundColor : null],
        ['background-image', s.backgroundImage !== 'none' ? s.backgroundImage : null],

        // Border (ALL SIDES)
        ['border-top', parseFloat(s.borderTopWidth) > 0 ? `${s.borderTopWidth} ${s.borderTopStyle} ${s.borderTopColor}` : null],
        ['border-right', parseFloat(s.borderRightWidth) > 0 ? `${s.borderRightWidth} ${s.borderRightStyle} ${s.borderRightColor}` : null],
        ['border-bottom', parseFloat(s.borderBottomWidth) > 0 ? `${s.borderBottomWidth} ${s.borderBottomStyle} ${s.borderBottomColor}` : null],
        ['border-left', parseFloat(s.borderLeftWidth) > 0 ? `${s.borderLeftWidth} ${s.borderLeftStyle} ${s.borderLeftColor}` : null],
        ['border-radius', s.borderRadius !== '0px' ? s.borderRadius : null],

        // Effects
        ['box-shadow', s.boxShadow !== 'none' ? s.boxShadow : null],
        ['opacity', s.opacity !== '1' ? s.opacity : null],
        ['transform', s.transform !== 'none' && s.transform !== 'matrix(1, 0, 0, 1, 0, 0)' ? s.transform : null],

        // Animation
        ['transition', s.transition !== 'all 0s ease 0s' && s.transition !== 'none' ? s.transition : null],
        ['animation', s.animation !== 'none' && !s.animation.includes('0s') ? s.animation : null],
    ];

    for (const [prop, value] of props) {
        if (value) {
            lines.push(`${indent}  ${prop}: ${value};`);
        }
    }

    // Include inline style if present (contains animation state!)
    const inlineStyle = element.getAttribute('style');
    if (inlineStyle) {
        lines.push(`${indent}  /* INLINE STYLE: ${inlineStyle} */`);
    }

    lines.push(`${indent}}`);

    // Process children (limit depth to avoid too much output)
    if (depth < 4) {
        for (const child of element.children) {
            const childCSS = extractCompleteCSSTree(child, depth + 1);
            if (childCSS) lines.push(childCSS);
        }
    }

    return lines.join('\n');
}

// ============================================================================
// EXTRACT FULL ANIMATION INFO
// ============================================================================

function extractFullAnimationInfo(element) {
    const lines = [];

    // Detect library
    const hasFramerMotion = element.querySelector('[data-motion-pop-id]');
    const hasAOS = element.querySelector('[data-aos]');
    const hasGSAP = element.querySelector('[data-gsap]') || document.querySelector('.gsap-marker-start');

    if (hasFramerMotion) {
        lines.push('LIBRARY: Framer Motion');
        lines.push('HOW TO RECREATE: Use <motion.div> with animate, initial, transition props');
        lines.push('');
    }
    if (hasAOS) {
        lines.push('LIBRARY: AOS (Animate on Scroll)');
        lines.push('HOW TO RECREATE: Add data-aos attributes with animation names');
        lines.push('');
    }
    if (hasGSAP) {
        lines.push('LIBRARY: GSAP');
        lines.push('HOW TO RECREATE: Use gsap.to(), gsap.from(), gsap.timeline()');
        lines.push('');
    }

    // Find all elements with inline animation styles
    const animatedElements = element.querySelectorAll('[style*="transform"], [style*="opacity"], [style*="translate"]');

    if (animatedElements.length > 0) {
        lines.push(`ANIMATED ELEMENTS: ${animatedElements.length} found`);
        lines.push('');
        lines.push('CURRENT ANIMATION STATES (from inline styles):');

        for (let i = 0; i < Math.min(10, animatedElements.length); i++) {
            const el = animatedElements[i];
            const style = el.getAttribute('style');
            const tag = el.tagName.toLowerCase();
            const cls = el.className && typeof el.className === 'string' ? `.${el.className.split(' ')[0]}` : '';

            lines.push(`  ${tag}${cls}:`);
            lines.push(`    style="${style}"`);

            // Parse the animation values
            const parsed = parseAnimationStyle(style);
            if (parsed) {
                lines.push(`    → opacity: ${parsed.opacity || '1'}`);
                lines.push(`    → transform: ${parsed.transform || 'none'}`);
                lines.push(`    → filter: ${parsed.filter || 'none'}`);
            }
            lines.push('');
        }

        // Try to infer animation pattern
        lines.push('INFERRED ANIMATION PATTERN:');
        const pattern = inferAnimationPattern(animatedElements);
        lines.push(pattern);
    } else {
        lines.push('No inline animation styles detected');
    }

    // Check for CSS animation classes
    const cssAnimated = element.querySelectorAll('[class*="animate-"]');
    if (cssAnimated.length > 0) {
        lines.push('');
        lines.push('CSS ANIMATION CLASSES:');
        const classes = new Set();
        cssAnimated.forEach(el => {
            const matches = el.className.match(/animate-\S+/g);
            if (matches) matches.forEach(m => classes.add(m));
        });
        lines.push(`  ${[...classes].join(', ')}`);
    }

    return lines.join('\n');
}

function parseAnimationStyle(style) {
    if (!style) return null;

    const result = {};

    const opacityMatch = style.match(/opacity:\s*([^;]+)/);
    if (opacityMatch) result.opacity = opacityMatch[1].trim();

    const transformMatch = style.match(/transform:\s*([^;]+)/);
    if (transformMatch) result.transform = transformMatch[1].trim();

    const filterMatch = style.match(/filter:\s*([^;]+)/);
    if (filterMatch) result.filter = filterMatch[1].trim();

    return result;
}

function inferAnimationPattern(elements) {
    const states = [];

    for (const el of elements) {
        const style = el.getAttribute('style') || '';
        const parsed = parseAnimationStyle(style);
        if (parsed) states.push(parsed);
    }

    if (states.length < 2) return '  Unable to determine pattern from single element';

    // Check for stagger (varying opacities)
    const opacities = states.map(s => parseFloat(s.opacity || '1'));
    const hasVariation = new Set(opacities.map(o => Math.round(o * 10))).size > 1;

    if (hasVariation) {
        const visible = opacities.filter(o => o > 0.5).length;
        const hidden = opacities.filter(o => o <= 0.5).length;

        return `  STAGGER/REVEAL ANIMATION
  - ${visible} elements visible (opacity > 0.5)
  - ${hidden} elements hidden/animating (opacity ≤ 0.5)
  - Elements likely animate in sequence with delay
  
  RECOMMENDED IMPLEMENTATION:
  const variants = {
    hidden: { opacity: 0, y: 20 },
    visible: (i) => ({
      opacity: 1, y: 0,
      transition: { delay: i * 0.1, duration: 0.5 }
    })
  };`;
    }

    // Check for transform-based animation
    const transforms = states.filter(s => s.transform && s.transform !== 'none');
    if (transforms.length > 0) {
        return `  TRANSFORM ANIMATION
  - ${transforms.length} elements have transforms
  - Example: ${transforms[0].transform}
  
  RECOMMENDED IMPLEMENTATION:
  Use Framer Motion or CSS transitions for smooth transforms`;
    }

    return '  Animation pattern unclear - check inline styles above';
}

// ============================================================================
// EXTRACT ALL @KEYFRAMES
// ============================================================================

function extractAllKeyframes() {
    const keyframes = [];

    try {
        for (const sheet of document.styleSheets) {
            try {
                const rules = sheet.cssRules || sheet.rules;
                if (!rules) continue;

                for (const rule of rules) {
                    if (rule.type === CSSRule.KEYFRAMES_RULE) {
                        const lines = [`@keyframes ${rule.name} {`];

                        for (const kf of rule.cssRules) {
                            lines.push(`  ${kf.keyText} {`);
                            lines.push(`    ${kf.style.cssText}`);
                            lines.push(`  }`);
                        }

                        lines.push('}');
                        keyframes.push(lines.join('\n'));
                    }
                }
            } catch (e) {
                // CORS blocked
            }
        }
    } catch (e) {
        console.warn('Error extracting keyframes:', e);
    }

    return keyframes.length > 0 ? keyframes.join('\n\n') : null;
}

// ============================================================================
// HELPERS
// ============================================================================

function getCleanHTML(element) {
    const clone = element.cloneNode(true);
    clone.querySelectorAll('script, noscript, style, iframe').forEach(el => el.remove());
    return clone.outerHTML;
}

function getDirectText(element) {
    return Array.from(element.childNodes)
        .filter(n => n.nodeType === Node.TEXT_NODE)
        .map(n => n.textContent.trim())
        .filter(t => t)
        .join(' ');
}

function rgbToHex(rgb) {
    const match = rgb.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!match) return rgb;
    return '#' + [match[1], match[2], match[3]].map(x => parseInt(x).toString(16).padStart(2, '0')).join('');
}

function detectType(element) {
    const text = element.textContent?.toLowerCase() || '';
    if (text.includes('sign up') || text.includes('get started')) return 'Hero Section';
    if (text.includes('pricing')) return 'Pricing Section';
    if (element.querySelectorAll('img').length > 3) return 'Logo/Image Grid';
    if (element.querySelector('form')) return 'Form Section';
    if (element.querySelector('nav')) return 'Navigation';
    return 'Component';
}

// Export with the name that selector.js expects
export const generateComponentOutput = generateComponentSpec;
export default { generateComponentSpec, generateComponentOutput };
