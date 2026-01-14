import {
  type RouteConfig,
  index,
  route,
  layout,
} from "@react-router/dev/routes";
import { ADMIN_BASE_SEGMENT } from "./lib/admin-path";

export default [
  // All routes wrapped in a layout that shows the announcement banner
  layout("routes/_layout.tsx", [
    index("routes/home.tsx"),
    route("editor", "routes/editor.tsx"),
    route(`${ADMIN_BASE_SEGMENT}`, "routes/admin.tsx"),
    route(`${ADMIN_BASE_SEGMENT}/scrapes`, "routes/admin.scrapes.tsx"),
    route(
      `${ADMIN_BASE_SEGMENT}/clone-monitor/:runId`,
      "routes/admin.clone-monitor.$runId.tsx",
    ),
    route(`${ADMIN_BASE_SEGMENT}/templates`, "routes/admin.templates.tsx"),
    route(
      `${ADMIN_BASE_SEGMENT}/templates/preview/:id`,
      "routes/admin.templates.preview.tsx",
    ),
    route(`${ADMIN_BASE_SEGMENT}/components`, "routes/admin.components.tsx"),
    route(
      `${ADMIN_BASE_SEGMENT}/components/preview/:id`,
      "routes/admin.components.preview.tsx",
    ),
    route("settings", "routes/settings.tsx"),
    route("login", "routes/login.tsx"),
    route("extension-success", "routes/extension-success.tsx"),
    route("pricing", "routes/pricing.tsx"),
    route("billing", "routes/billing.tsx"),
    route("terms", "routes/terms.tsx"),
    route("privacy", "routes/privacy.tsx"),
    route("help", "routes/help.tsx"),
  ]),
  // API routes outside the layout (no banner needed)
  route("api/auth/*", "routes/api.auth.$.ts"),
  route("api/generate", "routes/api.generate.ts"),
  route(
    "api/admin/template-scrapes/*",
    "routes/api.admin.template-scrapes.$.ts",
  ),
  route("api/admin/library/*", "routes/api.admin.library.$.ts"),

  // Catch-all 404 route
  route("*", "routes/not-found.tsx"),
] satisfies RouteConfig;
