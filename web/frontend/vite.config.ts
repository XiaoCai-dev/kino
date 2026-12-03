import { defineConfig } from "vite";
import path from "node:path";
import react from "@vitejs/plugin-react";

// Kino 前端 Vite 配置
// 开发模式下把 /api 与 /ws 请求代理到本地 FastAPI 后端（默认 8000 端口）。
// 如果你的后端跑在别的端口，改这里的 target 即可，不需要改任何业务代码。
const BACKEND_TARGET = process.env.KINO_BACKEND_TARGET || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: BACKEND_TARGET,
        changeOrigin: true,
      },
      "/ws": {
        target: BACKEND_TARGET,
        ws: true,
        changeOrigin: true,
      },
      // 后端静态托管的上传素材 / 生成输出，前端直接通过相对路径引用
      "/uploads": {
        target: BACKEND_TARGET,
        changeOrigin: true,
      },
      "/output": {
        target: BACKEND_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
