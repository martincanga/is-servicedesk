import { defineConfig } from "astro/config";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
    output: "static",
    devToolbar: { enabled: false },
    redirects: { "/": "/incidents" },
    vite: {
        plugins: [tailwindcss()],
        server: { proxy: { "/api": { target: "http://localhost:5000", changeOrigin: true } } },
    },
});
