import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("editor", "routes/editor.tsx"),
  route("settings", "routes/settings.tsx"),
  route("join", "routes/join.tsx"),
  route("login", "routes/login.tsx"),
  route("extension-success", "routes/extension-success.tsx"),
  route("api/auth/*", "routes/api.auth.$.ts"),
  route("api/generate", "routes/api.generate.ts"),
] satisfies RouteConfig;
