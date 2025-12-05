import { reactRouter } from "@react-router/dev/vite";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";
import tsconfigPaths from "vite-tsconfig-paths";

export default defineConfig({
  plugins: [tailwindcss(), reactRouter(), tsconfigPaths()],
  server: {
    proxy: {
      // Proxy API requests to Python backend in development
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        // Don't proxy /api/auth/* - those are handled by Better Auth locally
        bypass: (req) => {
          if (req.url?.startsWith("/api/auth")) {
            return req.url; // Don't proxy, let React Router handle it
          }
          return undefined; // Proxy everything else
        },
      },
    },
  },
});
