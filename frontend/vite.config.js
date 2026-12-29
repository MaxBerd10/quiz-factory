import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The build goes straight into Django's static folder, so running the project needs no Node.
export default defineConfig({
  plugins: [react()],
  base: "/static/factory/app/",
  build: {
    outDir: "../factory/static/factory/app",
    emptyOutDir: true,
    rollupOptions: { output: { entryFileNames: "app.js", assetFileNames: "app[extname]", chunkFileNames: "app-[name].js" } },
  },
  server: { proxy: { "/api": "http://localhost:8000" } },
});
