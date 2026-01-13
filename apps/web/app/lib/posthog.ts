import posthog from "posthog-js";

// Initialize PostHog only if API key is provided
const posthogKey = import.meta.env.VITE_POSTHOG_KEY;
const posthogHost =
  import.meta.env.VITE_POSTHOG_HOST || "https://us.i.posthog.com";

const isPostHogEnabled =
  typeof window !== "undefined" &&
  typeof posthogKey === "string" &&
  posthogKey.length;

if (isPostHogEnabled) {
  posthog.init(posthogKey, {
    api_host: posthogHost,
    person_profiles: "identified_only", // Only create profiles for identified users
    capture_pageview: false, // We'll manually capture pageviews in root
    capture_pageleave: true,
    autocapture: {
      dom_event_allowlist: ["click"], // Only capture clicks
      element_allowlist: ["button", "a"], // Only capture buttons and links
    },
    session_recording: {
      maskAllInputs: true, // Mask all input fields for privacy
      maskTextSelector: "[data-private]", // Mask elements with data-private attribute
      recordCrossOriginIframes: false,
    },
    disable_session_recording: false, // Enable session recording
  });
}

export { posthog };

// Helper to identify users (call this after login)
export function identifyUser(userId: string, traits?: Record<string, unknown>) {
  if (isPostHogEnabled) {
    posthog.identify(userId, traits);
  }
}

// Helper to reset user (call this after logout)
export function resetUser() {
  if (isPostHogEnabled) {
    posthog.reset();
  }
}

// Helper to track custom events
export function trackEvent(
  eventName: string,
  properties?: Record<string, unknown>,
) {
  if (isPostHogEnabled) {
    posthog.capture(eventName, properties);
  }
}

// Helper to set user properties (update existing user)
export function setUserProperties(properties: Record<string, unknown>) {
  if (isPostHogEnabled) {
    posthog.setPersonProperties(properties);
  }
}

// Helper to track page views with custom properties
export function trackPageView(properties?: Record<string, unknown>) {
  if (isPostHogEnabled) {
    posthog.capture("$pageview", properties);
  }
}
