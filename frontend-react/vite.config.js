import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

function serveStaticAlias(server) {
  server.middlewares.use((request, _response, next) => {
    if (request.url?.startsWith("/static/")) request.url = request.url.slice(7);
    next();
  });
}

export default defineConfig({
  plugins: [react(), {
    name: "static-public-alias",
    configureServer: serveStaticAlias,
    configurePreviewServer: serveStaticAlias,
  }],
  envDir: "..",
  server: {
    port: 5173,
    host: "0.0.0.0",
  },
});
