import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const api = ["health","instruments","scenarios","state","conditions","chart","footprint","signals","journal","decisions","decision-at","trades","positions","orders","equity","configs","profile","bot","replay","analyses","analysis-quality","models","backtests","compare-exits","imports","datasets","macro","feeds","latency","gex","exports","prep","channels"];
export default defineConfig({
  plugins: [react()],
  build: { target: "es2022", assetsInlineLimit: 0, chunkSizeWarningLimit: 900 },
  server: { proxy: { ...Object.fromEntries(api.map((p) => [`/${p}`, "http://127.0.0.1:8230"])), "/stream": { target: "ws://127.0.0.1:8230", ws: true } } }
});
