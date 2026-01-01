// This is the list of CSS properties we care about.
const STYLE_WHITELIST = [
    'display', 'flex-direction', 'justify-content', 'align-items', 'flex-wrap', 'flex-grow', 'flex-shrink',
    'gap', 'grid-gap', 'grid-template-columns', 'grid-template-rows',
    'width', 'height', 'padding', 'margin',
    'border', 'border-width', 'border-style', 'border-color', 'border-radius', 'box-shadow',
    'color', 'background-color', 'font-family', 'font-size', 'font-weight',
    'line-height', 'letter-spacing', 'text-align', 'position', 'top', 'left',
    'right', 'bottom', 'transform', 'opacity', 'z-index', 'overflow'
];

function getFilteredStyles(computedStyles) {
    const styles = {};
    for (const prop of STYLE_WHITELIST) {
        const value = computedStyles.getPropertyValue(prop);
        if (value && value !== 'none' && value !== '0px' && value !== 'normal' && value !== 'auto') {
            styles[prop] = value;
        }
    }
    return styles;
}

function buildNodeBlueprint(element) {
    if (!element || element.nodeType !== Node.ELEMENT_NODE) {
        return null;
    }

    const computedStyles = window.getComputedStyle(element);
    const blueprint = {
        tag: element.tagName.toLowerCase(),
        classes: Array.from(element.classList),
        styles: getFilteredStyles(computedStyles),
        children: []
    };

    if (['h1', 'h2', 'h3', 'h4', 'p', 'span', 'a', 'button', 'div'].includes(blueprint.tag)) {
        const directText = Array.from(element.childNodes)
            .filter(node => node.nodeType === Node.TEXT_NODE && node.textContent.trim())
            .map(node => node.textContent.trim())
            .join(' ');
        if (directText) {
            blueprint.text = directText;
        }
    }

    element.childNodes.forEach(child => {
        const childBlueprint = buildNodeBlueprint(child);
        if (childBlueprint) {
            blueprint.children.push(childBlueprint);
        }
    });

    return blueprint;
}

function absolutizeUrlMaybe(url) {
    if (!url || typeof url !== 'string') return url;
    try {
        return new URL(url, document.baseURI).href;
    } catch {
        return url;
    }
}

function absolutizeSrcset(srcset) {
    if (!srcset || typeof srcset !== 'string') return srcset;
    // srcset format: "url1 1x, url2 2x" or "url 400w"
    return srcset
        .split(',')
        .map(part => part.trim())
        .filter(Boolean)
        .map(part => {
            const pieces = part.split(/\s+/);
            const url = pieces[0];
            const descriptor = pieces.slice(1).join(' ');
            const abs = absolutizeUrlMaybe(url);
            return descriptor ? `${abs} ${descriptor}` : abs;
        })
        .join(', ');
}

function inlineComputedStylesIntoClone(originalRoot, cloneRoot) {
    const walkerOriginal = document.createTreeWalker(originalRoot, NodeFilter.SHOW_ELEMENT);
    const walkerClone = document.createTreeWalker(cloneRoot, NodeFilter.SHOW_ELEMENT);

    // Apply styles to root first
    const apply = (orig, cloned) => {
        const computed = window.getComputedStyle(orig);
        let styleText = '';
        for (let i = 0; i < computed.length; i++) {
            const prop = computed[i];
            const value = computed.getPropertyValue(prop);
            if (!value) continue;
            styleText += `${prop}:${value};`;
        }
        // Preserve existing inline styles if any, but put computed first for fidelity
        const existing = cloned.getAttribute('style');
        cloned.setAttribute('style', existing ? `${styleText}${existing}` : styleText);
    };

    apply(originalRoot, cloneRoot);

    while (walkerOriginal.nextNode() && walkerClone.nextNode()) {
        apply(walkerOriginal.currentNode, walkerClone.currentNode);
    }
}

function absolutizeAttributes(root) {
    const all = [root, ...root.querySelectorAll('*')];
    for (const el of all) {
        if (!(el instanceof Element)) continue;

        // Common resource attributes
        if (el.hasAttribute('href')) {
            const href = el.getAttribute('href');
            // Avoid rewriting in-page anchors
            if (href && !href.startsWith('#') && !href.startsWith('javascript:')) {
                el.setAttribute('href', absolutizeUrlMaybe(href));
            }
        }
        if (el.hasAttribute('src')) {
            const src = el.getAttribute('src');
            if (src && !src.startsWith('data:')) {
                el.setAttribute('src', absolutizeUrlMaybe(src));
            }
        }
        if (el.hasAttribute('srcset')) {
            el.setAttribute('srcset', absolutizeSrcset(el.getAttribute('srcset')));
        }
        if (el.hasAttribute('poster')) {
            el.setAttribute('poster', absolutizeUrlMaybe(el.getAttribute('poster')));
        }
    }
}

function generateOfflineSingleHTML(element) {
    const clone = element.cloneNode(true);

    // Inline computed styles for fidelity
    inlineComputedStylesIntoClone(element, clone);

    // Make URLs absolute so the doc can resolve resources
    absolutizeAttributes(clone);

    const title = document.title || 'Captured Component';
    const baseHref = document.baseURI || window.location.href;

    return [
        '<!doctype html>',
        '<html>',
        '<head>',
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        `<base href="${baseHref}">`,
        `<title>${title}</title>`,
        '<style>html,body{margin:0;padding:0;}*{box-sizing:border-box;}</style>',
        '</head>',
        '<body>',
        clone.outerHTML,
        '</body>',
        '</html>'
    ].join('');
}

async function createComponentBlueprint(element, screenshotDataUrl) {
    return {
        screenshot: screenshotDataUrl,
        offlineHtml: generateOfflineSingleHTML(element)
    };
}

/**
 * Starts the component selection mode.
 * @param {function} onCaptureComplete - Callback function executed with the blueprint once capture is done.
 */
export function startSelectionMode(onCaptureComplete) {
    const overlay = document.createElement("div");
    overlay.id = "component-highlight-overlay";
    document.body.appendChild(overlay);

    let currentTarget = null;
    let childOverlays = [];
    let isKeyboardNavigating = false; // Flag to prevent mouse from overriding keyboard selection
    let scrollRAFId = null; // For throttling scroll updates

    // Helper function to update overlay positions ONLY (fast path for scroll)
    const updateOverlayPositionsOnly = () => {
        if (!currentTarget) return;

        // Update main overlay position
        const rect = currentTarget.getBoundingClientRect();
        overlay.style.top = `${rect.top}px`;
        overlay.style.left = `${rect.left}px`;
        overlay.style.width = `${rect.width}px`;
        overlay.style.height = `${rect.height}px`;

        // Update child overlay positions (without recreating them)
        const descendants = Array.from(currentTarget.querySelectorAll('*'));
        childOverlays.forEach((childOverlay, index) => {
            if (index < descendants.length) {
                const descendant = descendants[index];
                const descendantRect = descendant.getBoundingClientRect();
                childOverlay.style.top = `${descendantRect.top}px`;
                childOverlay.style.left = `${descendantRect.left}px`;
                childOverlay.style.width = `${descendantRect.width}px`;
                childOverlay.style.height = `${descendantRect.height}px`;
            }
        });
    };

    // Helper function to create/update overlay including all children (for element changes)
    const createChildOverlays = () => {
        if (!currentTarget) return;

        // 1. Update Main Overlay
        const rect = currentTarget.getBoundingClientRect();
        overlay.style.top = `${rect.top}px`;
        overlay.style.left = `${rect.left}px`;
        overlay.style.width = `${rect.width}px`;
        overlay.style.height = `${rect.height}px`;

        // 2. Clear existing child overlays
        childOverlays.forEach(el => el.remove());
        childOverlays = [];

        // 3. Create overlays for ALL nested descendants with depth-based colors
        const allDescendants = currentTarget.querySelectorAll('*');
        allDescendants.forEach(descendant => {
            // Skip if descendant is not visible or has no dimensions
            const descendantRect = descendant.getBoundingClientRect();
            if (descendantRect.width === 0 || descendantRect.height === 0) return;

            // Calculate depth relative to currentTarget
            let depth = 0;
            let element = descendant;
            while (element && element !== currentTarget) {
                depth++;
                element = element.parentElement;
            }

            // Cycle through 5 colors (0-4)
            const colorIndex = (depth - 1) % 5;

            const childOverlay = document.createElement("div");
            childOverlay.className = `child-component-highlight-depth-${colorIndex}`;
            childOverlay.style.top = `${descendantRect.top}px`;
            childOverlay.style.left = `${descendantRect.left}px`;
            childOverlay.style.width = `${descendantRect.width}px`;
            childOverlay.style.height = `${descendantRect.height}px`;

            document.body.appendChild(childOverlay);
            childOverlays.push(childOverlay);
        });
    };

    // Use the fast path for scroll, full rebuild for element changes
    const updateOverlayPosition = () => {
        createChildOverlays();
    };

    const moveHandler = (e) => {
        // Prevent the panel from being selected
        const panel = document.getElementById('component-capture-panel');
        if (panel && panel.contains(e.target)) {
            overlay.style.display = 'none';
            childOverlays.forEach(el => el.style.display = 'none');
            return;
        }

        overlay.style.display = 'none';
        childOverlays.forEach(el => el.style.display = 'none');

        const el = document.elementFromPoint(e.clientX, e.clientY);

        overlay.style.display = '';
        childOverlays.forEach(el => el.style.display = '');

        if (!el) return;

        // If keyboard navigating, only resume mouse tracking if user moves to a different element
        if (isKeyboardNavigating) {
            if (el !== currentTarget && !currentTarget.contains(el) && !el.contains(currentTarget)) {
                // User moved mouse to a completely different element, resume mouse tracking
                isKeyboardNavigating = false;
            } else {
                // Still in keyboard navigation mode, ignore mouse movement
                return;
            }
        }

        if (el === currentTarget) return;
        currentTarget = el;

        updateOverlayPosition();
    };

    const scrollHandler = () => {
        // Cancel any pending RAF to avoid stacking
        if (scrollRAFId) {
            cancelAnimationFrame(scrollRAFId);
        }

        // Use requestAnimationFrame for smooth, throttled updates
        // Only update positions, don't recreate child elements
        scrollRAFId = requestAnimationFrame(() => {
            updateOverlayPositionsOnly();
            scrollRAFId = null;
        });
    };

    const clickHandler = async (e) => {
        e.preventDefault();
        e.stopPropagation();
        cleanup();

        if (!currentTarget) {
            console.log("No element selected.");
            onCaptureComplete(null);
            return;
        }

        console.log("✅ CAPTURED ELEMENT:", currentTarget);
        console.log("📸 Starting full element capture...");

        // Hide overlays
        overlay.style.display = 'none';
        childOverlays.forEach(el => el.style.display = 'none');

        try {
            const dataUrl = await captureFullElement(currentTarget);

            const blueprint = await createComponentBlueprint(currentTarget, dataUrl);
            console.log("✨ Component Blueprint Created ✨");
            onCaptureComplete(blueprint);
        } catch (err) {
            console.error("Capture failed:", err);
            onCaptureComplete(null);
        } finally {
            // Restore overlays (though we're likely done)
            overlay.style.display = '';
            childOverlays.forEach(el => el.style.display = '');
        }
    };

    /**
     * Captures the element using Chrome DevTools Protocol (CDP) for true native node screenshot.
     * This uses chrome.debugger API to capture the exact rendered element from the browser.
     */
    async function captureFullElement(element) {
        console.log("📸 Using CDP for native node screenshot...");

        // Check if the target element itself is fixed/sticky
        const targetStyle = window.getComputedStyle(element);
        const isTargetFixed = targetStyle.position === 'fixed' || targetStyle.position === 'sticky';

        // For fixed/sticky elements: just hide OTHER fixed elements, don't modify the target
        // For normal elements: hide all external fixed elements
        const modifiedElements = handleFixedElements(element, isTargetFixed);
        console.log(`🔧 Modified ${modifiedElements.length} fixed/sticky elements`);

        // Track if we forced visibility
        let forcedVisibility = null;

        try {
            // Only scroll if the target is NOT a fixed/sticky element
            // Fixed/sticky elements are always visible in the viewport by design
            if (!isTargetFixed) {
                element.scrollIntoView({ block: 'center', behavior: 'instant' });
                console.log("📜 Scrolled element into view");
            } else {
                console.log("📌 Target is fixed/sticky - skipping scroll");
            }

            // Wait for render, fonts, and animations to complete
            // Step 1: Wait for browser to paint
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

            // Step 2: Wait for fonts to load
            if (document.fonts && document.fonts.ready) {
                await document.fonts.ready;
                console.log("✅ Fonts loaded");
            }

            // Step 3: Wait for animations (Framer sites have complex transitions)
            // Increased from 100ms to 500ms for animation-heavy sites
            await new Promise(r => setTimeout(r, 2000));

            // Step 4: Force another paint cycle
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

            // Get bounding box (for fixed elements, this is already in viewport coords)
            let rect = element.getBoundingClientRect();

            // Check if element is hidden (has 0 dimensions)
            // This commonly happens with responsive 'hidden-*' classes (Framer, Webflow, etc.)
            if (rect.width === 0 || rect.height === 0) {
                console.warn("⚠️ Element has 0 dimensions - attempting to force visibility...");

                // Try to force the element visible
                forcedVisibility = forceElementVisible(element);

                // Wait for reflow
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                await new Promise(r => setTimeout(r, 50));

                // Get rect again
                rect = element.getBoundingClientRect();

                if (rect.width === 0 || rect.height === 0) {
                    throw new Error("Element is hidden and cannot be captured. Try selecting a visible element or resizing your browser window.");
                }

                console.log("✅ Forced element visible");
            }

            const devicePixelRatio = window.devicePixelRatio || 1;

            // IMPORTANT: getBoundingClientRect() returns VIEWPORT-relative coordinates
            // But CDP with captureBeyondViewport:true expects PAGE-relative coordinates
            // We need to add scroll offset to convert viewport coords to page coords
            const scrollX = window.scrollX || window.pageXOffset || 0;
            const scrollY = window.scrollY || window.pageYOffset || 0;

            // Calculate clip region for CDP screenshot - convert to PAGE coordinates
            const clip = {
                x: rect.left + scrollX,  // Viewport X + horizontal scroll = Page X
                y: rect.top + scrollY,   // Viewport Y + vertical scroll = Page Y
                width: rect.width,
                height: rect.height,
                scale: 1
            };

            console.log(`📏 Element viewport bounds: ${rect.width}x${rect.height} at (${rect.left}, ${rect.top})`);
            console.log(`📍 Page scroll offset: (${scrollX}, ${scrollY})`);
            console.log(`📐 Final page coords for CDP: (${clip.x}, ${clip.y})`);

            // Send message to background script to take CDP screenshot
            const dataUrl = await new Promise((resolve, reject) => {
                chrome.runtime.sendMessage(
                    {
                        action: "takeCDPScreenshot",
                        clip: clip,
                        devicePixelRatio: devicePixelRatio
                    },
                    (response) => {
                        if (chrome.runtime.lastError) {
                            reject(new Error(chrome.runtime.lastError.message));
                        } else if (response?.error) {
                            reject(new Error(response.error));
                        } else if (response?.dataUrl) {
                            resolve(response.dataUrl);
                        } else {
                            reject(new Error("No screenshot data received"));
                        }
                    }
                );
            });

            console.log("✅ CDP screenshot captured successfully");
            return dataUrl;

        } catch (error) {
            console.error("❌ CDP screenshot failed:", error);
            console.log("🔄 Falling back to tab capture...");
            return await captureViaTabScreenshot(element);
        } finally {
            // Restore forced visibility if we modified it
            if (forcedVisibility) {
                restoreForcedVisibility(forcedVisibility);
                console.log("👁️ Restored original visibility");
            }
            // Always restore modified elements
            restoreModifiedElements(modifiedElements);
            console.log(`👁️ Restored ${modifiedElements.length} fixed/sticky elements`);
        }
    }

    /**
     * Handle fixed/sticky elements for screenshot capture.
     * - If isTargetFixed=true: DON'T touch the target, just hide OTHER fixed elements
     * - If isTargetFixed=false: hide external fixed elements, reposition internal ones
     * Returns an array of modified elements with their original styles for restoration.
     */
    function handleFixedElements(targetElement, isTargetFixed = false) {
        const modifiedElements = [];
        const allElements = document.querySelectorAll('*');
        const viewportHeight = window.innerHeight;

        for (const el of allElements) {
            // Skip ancestors of the target (they contain the target, so we need them as-is)
            if (el.contains(targetElement) && el !== targetElement) continue;

            const style = window.getComputedStyle(el);
            const position = style.position;

            // Check if it's fixed or sticky
            if ((position === 'fixed' || position === 'sticky') &&
                style.display !== 'none' &&
                style.visibility !== 'hidden') {

                const rect = el.getBoundingClientRect();

                // Skip if it has no visible dimensions
                if (rect.width === 0 || rect.height === 0) continue;

                // Skip very large elements (likely background overlays we need)
                if (rect.height > viewportHeight * 0.8 && rect.width > window.innerWidth * 0.8) continue;

                // Check if this element is part of what we're capturing
                const isPartOfSelection = (el === targetElement || targetElement.contains(el));

                if (isPartOfSelection) {
                    // If target itself is fixed/sticky, leave it completely alone!
                    // It will be captured as-is at its current viewport position
                    if (isTargetFixed) {
                        console.log(`📌 Keeping fixed element as-is: ${el.tagName}.${el.className}`);
                        continue; // Don't modify it at all
                    }

                    // For non-fixed targets that contain fixed children,
                    // convert children to relative positioning
                    modifiedElements.push({
                        element: el,
                        action: 'reposition',
                        originalPosition: el.style.position,
                        originalTop: el.style.top,
                        originalLeft: el.style.left,
                        originalRight: el.style.right,
                        originalBottom: el.style.bottom,
                        originalZIndex: el.style.zIndex
                    });

                    el.style.position = 'relative';
                    el.style.top = 'auto';
                    el.style.left = 'auto';
                    el.style.right = 'auto';
                    el.style.bottom = 'auto';
                    el.style.zIndex = 'auto';

                    console.log(`📍 Repositioned (fixed→relative): ${el.tagName}.${el.className}`);
                } else {
                    // Hide elements that are NOT part of the selection
                    modifiedElements.push({
                        element: el,
                        action: 'hide',
                        originalVisibility: el.style.visibility
                    });

                    el.style.visibility = 'hidden';
                    console.log(`🙈 Hidden: ${el.tagName}.${el.className}`);
                }
            }
        }

        return modifiedElements;
    }

    /**
     * Restore previously modified elements to their original state.
     */
    function restoreModifiedElements(modifiedElements) {
        for (const item of modifiedElements) {
            if (item.action === 'hide') {
                item.element.style.visibility = item.originalVisibility;
            } else if (item.action === 'reposition') {
                item.element.style.position = item.originalPosition;
                item.element.style.top = item.originalTop;
                item.element.style.left = item.originalLeft;
                item.element.style.right = item.originalRight;
                item.element.style.bottom = item.originalBottom;
                item.element.style.zIndex = item.originalZIndex;
            }
        }
    }

    /**
     * Force an element to be visible by overriding display/visibility styles.
     * Returns an object with the original styles for restoration.
     */
    function forceElementVisible(element) {
        const originalStyles = {
            element: element,
            display: element.style.display,
            visibility: element.style.visibility,
            opacity: element.style.opacity,
            width: element.style.width,
            height: element.style.height,
            position: element.style.position,
            overflow: element.style.overflow
        };

        // Force the element to be visible
        element.style.display = 'block';
        element.style.visibility = 'visible';
        element.style.opacity = '1';

        // Also try to force dimensions if they're set to 0
        if (element.offsetWidth === 0) {
            element.style.width = 'auto';
        }
        if (element.offsetHeight === 0) {
            element.style.height = 'auto';
        }

        // Also force visibility on parent chain (if any are hidden)
        let parent = element.parentElement;
        const parentOverrides = [];
        while (parent && parent !== document.body) {
            const parentStyle = window.getComputedStyle(parent);
            if (parentStyle.display === 'none' || parentStyle.visibility === 'hidden') {
                parentOverrides.push({
                    element: parent,
                    display: parent.style.display,
                    visibility: parent.style.visibility
                });
                parent.style.display = 'block';
                parent.style.visibility = 'visible';
            }
            parent = parent.parentElement;
        }

        originalStyles.parentOverrides = parentOverrides;
        return originalStyles;
    }

    /**
     * Restore the original visibility after forcing an element visible.
     */
    function restoreForcedVisibility(originalStyles) {
        const element = originalStyles.element;

        // Restore element's own styles
        if (element) {
            element.style.display = originalStyles.display;
            element.style.visibility = originalStyles.visibility;
            element.style.opacity = originalStyles.opacity;
            element.style.width = originalStyles.width;
            element.style.height = originalStyles.height;
            element.style.position = originalStyles.position;
            element.style.overflow = originalStyles.overflow;
        }

        // Restore parent chain
        if (originalStyles.parentOverrides) {
            for (const override of originalStyles.parentOverrides) {
                override.element.style.display = override.display;
                override.element.style.visibility = override.visibility;
            }
        }
    }

    /**
     * Fallback: Capture using captureVisibleTab + crop if CDP fails.
     */
    async function captureViaTabScreenshot(element) {
        // Scroll element into view
        element.scrollIntoView({ block: 'start', behavior: 'instant' });
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

        // Take screenshot via background
        const dataUrl = await new Promise((resolve) => {
            chrome.runtime.sendMessage({ action: "takeScreenshot" }, (response) => {
                resolve(response?.dataUrl);
            });
        });

        if (!dataUrl) {
            throw new Error("Tab screenshot failed");
        }

        // Crop to element bounds
        const updatedRect = element.getBoundingClientRect();
        const deviceRatio = window.devicePixelRatio;

        const canvas = document.createElement('canvas');
        canvas.width = updatedRect.width;
        canvas.height = updatedRect.height;
        const ctx = canvas.getContext('2d');

        await new Promise(resolve => {
            const img = new Image();
            img.onload = () => {
                ctx.drawImage(
                    img,
                    updatedRect.left * deviceRatio,
                    updatedRect.top * deviceRatio,
                    updatedRect.width * deviceRatio,
                    updatedRect.height * deviceRatio,
                    0, 0,
                    updatedRect.width,
                    updatedRect.height
                );
                resolve();
            };
            img.src = dataUrl;
        });

        return canvas.toDataURL('image/webp', 0.8);
    }



    const keydownHandler = (e) => {
        if (e.key === "Escape") {
            console.log("Selection cancelled by user.");
            cleanup();
            onCaptureComplete(null); // Signal that capture was cancelled
        } else if (e.key === 'Enter') {
            // Confirm selection with Enter key - trigger the same logic as click
            e.preventDefault();
            clickHandler(e);
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            // Select parent element
            if (currentTarget && currentTarget.parentElement && currentTarget.parentElement !== document.body) {
                isKeyboardNavigating = true; // Prevent mouse from overriding selection
                currentTarget = currentTarget.parentElement;
                updateOverlayPosition();
                console.log("↑ Selected parent:", currentTarget.tagName, currentTarget.className);
            }
        } else if (e.key === 'ArrowDown') {
            e.preventDefault();
            // Select first child element
            if (currentTarget && currentTarget.firstElementChild) {
                isKeyboardNavigating = true; // Prevent mouse from overriding selection
                currentTarget = currentTarget.firstElementChild;
                updateOverlayPosition();
                console.log("↓ Selected child:", currentTarget.tagName, currentTarget.className);
            }
        }
    };

    function cleanup() {
        document.removeEventListener("mousemove", moveHandler, true);
        document.removeEventListener("click", clickHandler, true);
        document.removeEventListener("keydown", keydownHandler, true);
        document.removeEventListener("scroll", scrollHandler, true);
        if (overlay) overlay.remove();
        childOverlays.forEach(el => el.remove());
        childOverlays = [];
    }

    document.addEventListener("mousemove", moveHandler, true);
    document.addEventListener("click", clickHandler, true);
    document.addEventListener("keydown", keydownHandler, true);
    document.addEventListener("scroll", scrollHandler, true);
}

