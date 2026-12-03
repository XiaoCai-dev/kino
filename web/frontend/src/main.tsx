import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { ThemeProvider } from "./theme/ThemeProvider";
import "./styles/theme.css";
// 注意：本项目完全使用自定义 CSS（theme.css）还原旧版配色，不依赖 assistant-ui 官方默认样式表，
// 因此这里不导入 @assistant-ui/react 的内置样式文件，避免因版本不同路径不一致导致构建失败。
// 如果后续想叠加官方默认样式做对比，可自行尝试 import "@assistant-ui/react/styles/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </React.StrictMode>
);
