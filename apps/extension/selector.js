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

async function createComponentBlueprint(element, screenshotDataUrl) {
    const rootBlueprint = buildNodeBlueprint(element);

    let formattedSpec = null;
    try {
        const converterSrc = chrome.runtime.getURL('jsx-converter.js');
        const converter = await import(converterSrc);
        formattedSpec = converter.generateComponentOutput(element, 'CapturedComponent');
        console.log("✨ GENERATED TEXT SPEC ✨");
        console.log(formattedSpec);

        // Auto-copy to clipboard for user convenience
        try {
            await navigator.clipboard.writeText(formattedSpec);
            console.log("📋 Text Spec copied to clipboard!");
        } catch (clipErr) {
            console.warn("Could not copy to clipboard:", clipErr);
        }

    } catch (e) {
        console.error("Failed to generate text spec:", e);
    }

    return {
        // html: element.outerHTML,
        // ...rootBlueprint,
        screenshot: screenshotDataUrl,
        formattedSpec: formattedSpec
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

    // Helper function to update overlay position based on currentTarget
    const updateOverlayPosition = () => {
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

        if (!el || el === currentTarget) return;
        currentTarget = el;

        updateOverlayPosition();
    };

    const scrollHandler = () => {
        // Update overlay position when user scrolls
        updateOverlayPosition();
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
     * Captures the full scrollable content of an element by scrolling and stitching.
     */
    async function captureFullElement(element) {
        const rect = element.getBoundingClientRect();
        const originalScrollTop = window.scrollY;
        const originalElementScroll = element.scrollTop;

        const isBody = element.tagName === 'BODY' || element.tagName === 'HTML';

        // Check if the element itself is the scroll container
        // Heuristic: scrollHeight > clientHeight (significantly) AND overflow style allows it
        const overflowY = window.getComputedStyle(element).overflowY;
        const isElementScrollable = !isBody &&
            (element.scrollHeight > element.clientHeight + 50) &&
            (overflowY === 'auto' || overflowY === 'scroll');

        const totalWidth = isBody ? document.documentElement.scrollWidth : element.scrollWidth;
        const totalHeight = isBody ? document.documentElement.scrollHeight : element.scrollHeight;

        console.log(`📜 Capture Mode: ${isElementScrollable ? 'ELEMENT SCROLL' : 'WINDOW SCROLL'}`);
        console.log(`📏 Dims: ${totalWidth}x${totalHeight}`);

        // OPTIMIZATION: Use 1x scale for final image
        const deviceRatio = window.devicePixelRatio;
        const outputRatio = 1;

        const canvas = document.createElement('canvas');
        canvas.width = rect.width * outputRatio;
        canvas.height = totalHeight * outputRatio;
        const ctx = canvas.getContext('2d');

        let currentY = 0;

        // Helper to handle fixed/sticky elements
        let fixedElements = [];

        const findFixedElements = () => {
            fixedElements = [];
            const allElements = document.querySelectorAll('*');
            const viewportHeight = window.innerHeight;

            for (const el of allElements) {
                // Don't hide the captured element itself
                if (el === element) continue;

                // CRITICAL FIX: Do NOT exclude children of the captured element.
                // If we capture `body`, `nav` is a child, and we MUST hide it.
                // Only exclude ANCESTORS.
                if (el.contains(element)) continue;

                const style = window.getComputedStyle(el);
                const pos = style.position;

                if ((pos === 'fixed' || pos === 'sticky') && style.display !== 'none' && style.visibility !== 'hidden') {
                    const rect = el.getBoundingClientRect();
                    // Heuristic: If it covers > 50% of screen height, assume it's a background or critical layer.
                    if (rect.height > viewportHeight * 0.5) {
                        continue;
                    }

                    fixedElements.push({
                        el: el,
                        originalVisibility: el.style.visibility
                    });
                }
            }
        };

        const hideFixed = () => {
            fixedElements.forEach(item => {
                item.el.style.visibility = 'hidden';
            });
        };

        const showFixed = () => {
            fixedElements.forEach(item => {
                item.el.style.visibility = item.originalVisibility;
            });
        };

        // Initialize identification
        findFixedElements();

        // Calculate viewport height (or element visible height)
        // If element scroll, step size is clientHeight. If window scroll, step is innerHeight.
        const stepHeight = isElementScrollable ? element.clientHeight : window.innerHeight;

        try {
            while (currentY < totalHeight) {

                // Smart Hiding: Show fixed headers at the top (Y=0), hide them as we scroll down
                if (currentY === 0) {
                    showFixed();
                } else {
                    hideFixed();
                }

                if (isElementScrollable) {
                    // Scroll the ELEMENT
                    element.scrollTo(0, currentY);
                } else {
                    // Scroll the WINDOW
                    // We calculate absolute position to try and align, but simplest is just scroll window by chunks
                    // If body, just scroll. If element, scroll window such that element chunk is visible?
                    // Simple approach: Just scroll window linearly.
                    window.scrollTo(0, currentY);
                }

                // Wait for scroll/render (Double RAF ensures we wait for the next paint)
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

                // Capture visible tab
                const chunkDataUrl = await new Promise((resolve) => {
                    chrome.runtime.sendMessage({ action: "takeScreenshot" }, (response) => {
                        resolve(response?.dataUrl); // Resolve undefined if fail, handle below
                    });
                });

                if (chunkDataUrl) {
                    await new Promise(resolve => {
                        const img = new Image();
                        img.onload = () => {
                            if (isElementScrollable) {
                                // Case A: Element Scroll
                                // The element stays in fixed position on screen (rect)
                                // Content inside moves.
                                // We capture the viewport. The "visible" part of our element is `rect`.
                                // We act as if we are scanning the element content.

                                // However, we need to respect if `rect` is partially off-screen?
                                // Assuming user selected a main container that is mostly visible.
                                const currentRect = element.getBoundingClientRect();

                                // Crop the visible area of the element from the screenshot
                                const sx = currentRect.left * deviceRatio;
                                const sy = currentRect.top * deviceRatio;
                                const sW = currentRect.width * deviceRatio;
                                const sH = currentRect.height * deviceRatio;

                                // Destination:
                                // We are at `currentY` inside the element content.
                                // Draw at dx=0, dy=currentY
                                ctx.drawImage(img, sx, sy, sW, sH, 0, currentY * outputRatio, sW / deviceRatio, sH / deviceRatio);
                            }
                            else if (isBody) {
                                // Case B: Body Scroll
                                ctx.drawImage(img,
                                    0, 0, img.width, img.height,
                                    0, currentY * outputRatio, img.width / deviceRatio, img.height / deviceRatio
                                );
                            }
                            else {
                                // Case C: Element inside Window Scroll
                                // We scrolled window to `currentY` (roughly).
                                const currentRect = element.getBoundingClientRect();

                                // Intersection with Viewport
                                const visibleTop = Math.max(0, currentRect.top);
                                const visibleBottom = Math.min(window.innerHeight, currentRect.bottom);
                                const visibleHeight = visibleBottom - visibleTop;

                                if (visibleHeight > 0) {
                                    // Source
                                    const sx = currentRect.left * deviceRatio;
                                    const sy = visibleTop * deviceRatio;
                                    const sW = currentRect.width * deviceRatio;
                                    const sH = visibleHeight * deviceRatio;

                                    // Dest
                                    // We need to calculate where this slice belongs in the total element height
                                    // Absolute absoluteTop of element in doc
                                    // We can just rely on accumulation? No, safer to calculate offset
                                    // Let's use simplified accumulation logic if possible, but intersection is safest.

                                    // Fix: accurate DY
                                    // relative Y of this slice in element = (window.scrollY + visibleTop) - (originalScrollTop + rect.top)?
                                    // Tricky if window scroll changed relative to element.

                                    // Fallback: Just assume we marched down correctly?
                                    // Better: dy = (currentY + (visibleTop - currentRect.top)) ??
                                    // Actually let's assume `absoluteTop` logic:

                                    // We are at `window.scrollY`. 
                                    // This image corresponds to document Y = `window.scrollY`.
                                    // Element starts at `absoluteTop`.
                                    // So this image slice corresponds to Element Y = `window.scrollY + visibleTop - absoluteTop`.

                                    const absoluteTop = rect.top + originalScrollTop; // Calculated at start
                                    const elementOffsetY = (window.scrollY + visibleTop) - absoluteTop;

                                    if (elementOffsetY >= 0) {
                                        ctx.drawImage(img, sx, sy, sW, sH, 0, elementOffsetY * outputRatio, sW / deviceRatio, sH / deviceRatio);
                                    }
                                }
                            }
                            resolve();
                        };
                        img.src = chunkDataUrl;
                    });
                }

                currentY += stepHeight;
            }
        } finally {
            // Always restore state
            if (isElementScrollable) element.scrollTo(0, originalElementScroll);
            window.scrollTo(0, originalScrollTop);
            showFixed();
        }

        // Return WebP
        return canvas.toDataURL('image/webp', 0.8);
    }

    function cropScreenshot(dataUrl, rect) {
        return new Promise((resolve) => {
            const img = new Image();
            img.onload = () => {
                const canvas = document.createElement('canvas');
                // Optimization: Force 1x output scale
                const deviceRatio = window.devicePixelRatio;
                const outputRatio = 1;

                canvas.width = rect.width * outputRatio;
                canvas.height = rect.height * outputRatio;

                const ctx = canvas.getContext('2d');

                // Draw: scale down from device pixels to 1x pixels
                ctx.drawImage(
                    img,
                    rect.left * deviceRatio, rect.top * deviceRatio, rect.width * deviceRatio, rect.height * deviceRatio,
                    0, 0, rect.width * outputRatio, rect.height * outputRatio
                );

                // Optimization: WebP 0.8
                resolve(canvas.toDataURL('image/webp', 0.8));
            };
            img.src = dataUrl;
        });
    }

    const keydownHandler = (e) => {
        if (e.key === "Escape") {
            console.log("Selection cancelled by user.");
            cleanup();
            onCaptureComplete(null); // Signal that capture was cancelled
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            // Select parent element
            if (currentTarget && currentTarget.parentElement && currentTarget.parentElement !== document.body) {
                currentTarget = currentTarget.parentElement;
                updateOverlayPosition();
                console.log("↑ Selected parent:", currentTarget.tagName, currentTarget.className);
            }
        } else if (e.key === 'ArrowDown') {
            e.preventDefault();
            // Select first child element
            if (currentTarget && currentTarget.firstElementChild) {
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

