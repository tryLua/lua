# PostHog Tracking Guide

## Current Implementation

### ✅ Automatic Tracking Enabled

1. **Session Recordings** - Records user sessions with privacy protections
2. **Page Views** - Tracks every page navigation
3. **User Identification** - Identifies users after login
4. **Click Tracking** - Captures clicks on buttons and links

### 🔒 Privacy Features

- All input fields are masked by default
- Elements with `data-private` attribute are masked
- Only identified users create profiles
- Cross-origin iframes are not recorded

## How to Add Custom Event Tracking

### 1. Import the helpers

```typescript
import { trackEvent, setUserProperties } from "~/lib/posthog";
```

### 2. Track Key Events

#### Website Generation
```typescript
// When user starts generation
trackEvent("generation_started", {
  prompt_length: prompt.length,
  has_image: !!imageFile,
});

// When generation completes (STREAMING NOTE)
// If generation is streamed (SSE/EventSource), the server action may return
// immediately and completion must be tracked client-side when the stream emits
// its terminal event (e.g. "complete"/"completed").
trackEvent("generation_completed", {
  job_id: jobId,
  project_id: projectId,
  duration_ms: 8500,
});

// When generation fails
trackEvent("generation_failed", {
  error: errorMessage,
  duration_seconds: 3.2,
});
```

#### User Actions
```typescript
// Editor opened
trackEvent("editor_opened", {
  project_id: projectId,
  from_page: "home",
});

// Code copied
trackEvent("code_copied", {
  file_type: "tsx",
  lines_count: 150,
});

// Component captured (extension)
trackEvent("component_captured", {
  component_type: "button",
  website_url: currentUrl,
});
```

#### Subscription Events
```typescript
// Upgrade initiated
trackEvent("upgrade_clicked", {
  current_plan: "free",
  target_plan: "pro",
  from_page: "billing",
});

// Payment completed
trackEvent("payment_completed", {
  plan: "pro",
  amount: 20,
  currency: "USD",
});

// Credits purchased
trackEvent("credits_purchased", {
  amount: 100,
  price: 10,
});
```

#### Feature Usage
```typescript
// Settings changed
trackEvent("settings_updated", {
  setting: "theme",
  value: "dark",
});

// Export/Download
trackEvent("project_downloaded", {
  format: "zip",
  file_count: 25,
  size_kb: 450,
});
```

### 3. Update User Properties

```typescript
// After user upgrades
setUserProperties({
  plan: "pro",
  subscription_status: "active",
  subscription_started_at: new Date().toISOString(),
});

// After credits purchase
setUserProperties({
  total_credits: 500,
  credits_last_purchased: new Date().toISOString(),
});

// Track usage
setUserProperties({
  total_generations: 15,
  last_generation_at: new Date().toISOString(),
});
```

## View Analytics in PostHog Dashboard

### 1. **Live Events**
Go to: Product Analytics → Live Events
- See events in real-time
- Filter by user, event type, or properties

### 2. **Session Recordings**
Go to: Session Replay → Recordings
- Watch user sessions
- See exactly what users do
- Filter by:
  - Duration
  - Events triggered
  - User properties
  - Error occurrences

### 3. **Insights** (Create Custom Reports)
Go to: Product Analytics → Insights
- **Trends**: Track event counts over time
- **Funnels**: Analyze conversion flows (e.g., Landing → Signup → Generate → Upgrade)
- **Retention**: See how many users come back
- **Path Analysis**: Visualize user journeys

### 4. **Dashboards**
Go to: Dashboards → New Dashboard

Create dashboards for:
- **Growth Metrics**: Signups, activations, conversions
- **Product Usage**: Generations, editor opens, exports
- **Revenue**: Upgrades, payments, MRR
- **User Health**: Active users, retention, churn

## Example Implementations

### In Generation Route
```typescript
// apps/web/app/routes/api.generate.ts
import { trackEvent } from "~/lib/posthog";

export async function action({ request }: ActionFunctionArgs) {
  const startTime = Date.now();
  
  try {
    // ... generation logic

    // For streaming responses, do NOT track generation_completed here.
    // Track it client-side when the SSE stream finishes.
    return json({ success: true });
  } catch (error) {
    trackEvent("generation_failed", {
      duration_seconds: (Date.now() - startTime) / 1000,
      error: error.message,
    });
    
    throw error;
  }
}
```

### In Streaming Client (recommended for completion)
```typescript
// apps/web/app/components/editor/hooks/use-chat.ts
import { trackEvent } from "~/lib/posthog";

// ...inside the SSE terminal event handler ("complete"/"completed")
trackEvent("generation_completed", {
  job_id: jobId,
  project_id: projectId,
  duration_ms: Date.now() - startedAtMs,
});
```

### In Billing Route
```typescript
// apps/web/app/routes/billing.tsx
import { trackEvent, setUserProperties } from "~/lib/posthog";

const handleUpgrade = async () => {
  trackEvent("upgrade_clicked", {
    from_page: "billing",
    plan: "pro",
  });
  
  // After successful payment
  setUserProperties({
    plan: "pro",
    subscription_started_at: new Date().toISOString(),
  });
  
  trackEvent("payment_completed", {
    plan: "pro",
    amount: 20,
  });
};
```

## Key Metrics to Track

1. **Activation Rate**: % of users who generate their first website
2. **Time to First Generation**: How long after signup
3. **Generation Success Rate**: % of successful generations
4. **Upgrade Conversion**: Free → Pro conversion rate
5. **Feature Adoption**: % of users using editor, extension, etc.
6. **Retention**: D1, D7, D30 retention rates
7. **Revenue Metrics**: MRR, ARPU, LTV

## PostHog Features You Should Enable

### In Dashboard Settings:

1. **Surveys** - Get user feedback in-app
2. **Feature Flags** - A/B test new features
3. **Experiments** - Run controlled experiments
4. **Heatmaps** - See where users click (part of session replay)
5. **Network Performance** - Track API performance
6. **Console Logs** - Capture JavaScript errors

### Enable Alerts:

Set up alerts in PostHog for:
- Spike in errors/failures
- Drop in signups or conversions
- Unusual user behavior
- Performance degradation

## Privacy Compliance

Current implementation is:
- ✅ GDPR compliant
- ✅ CCPA compliant
- ✅ Masks sensitive data
- ✅ Allows user opt-out

To add cookie consent:
1. Use PostHog's opt-out feature
2. Add a cookie banner
3. Let users control tracking preferences
