import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("editor", "routes/editor.tsx"),
  route("admin/scrapes", "routes/admin.scrapes.tsx"),
  route("admin/clone-monitor/:runId", "routes/admin.clone-monitor.$runId.tsx"),
  route("admin/templates", "routes/admin.templates.tsx"),
  route("admin/templates/preview/:id", "routes/admin.templates.preview.tsx"),
  route("admin/components", "routes/admin.components.tsx"),
  route("admin/components/preview/:id", "routes/admin.components.preview.tsx"),
  route("settings", "routes/settings.tsx"),
  route("login", "routes/login.tsx"),
  route("extension-success", "routes/extension-success.tsx"),
  route("api/auth/*", "routes/api.auth.$.ts"),
  route("api/generate", "routes/api.generate.ts"),
  route(
    "api/admin/template-scrapes/*",
    "routes/api.admin.template-scrapes.$.ts",
  ),
  route("api/admin/library/*", "routes/api.admin.library.$.ts"),
  route("pricing", "routes/pricing.tsx"),
  route("billing", "routes/billing.tsx"),
  route("terms", "routes/terms.tsx"),
  route("privacy", "routes/privacy.tsx"),
  route("help", "routes/help.tsx"),
] satisfies RouteConfig;
