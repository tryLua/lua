import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("editor", "routes/editor.tsx"),
  route("join", "routes/join.tsx"),
  route("login", "routes/login.tsx"),
  route("api/auth/*", "routes/api.auth.$.ts"),
  route("api/generate", "routes/api.generate.ts"),
] satisfies RouteConfig;
