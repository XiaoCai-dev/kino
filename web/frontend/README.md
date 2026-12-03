# Kino 前端（React + Vite + assistant-ui）

这是 Kino 项目的全新前端，用 React + Vite + [assistant-ui](https://github.com/assistant-ui/assistant-ui)
完整重写了 `web/static/index.html`（原生 HTML/CSS/JS 版本）的全部功能：聊天（流式 token、
工具调用卡片、媒体预览、停止生成）、会话侧边栏、素材库、项目（原「视频库」）、技能库、设置
（外观、渠道、项目模型、图传）。

**旧版 `web/static/` 没有被删除或修改**，两套前端并存，方便你对比和随时回退。

## 目录结构

```
web/frontend/
├── package.json
├── vite.config.ts        # /api、/ws、/uploads、/output 代理到后端 8000 端口
├── tsconfig.json
├── index.html
├── src/
│   ├── main.tsx
│   ├── App.tsx
│   ├── runtime/KinoRuntime.tsx       # WebSocket <-> assistant-ui 桥接（核心）
│   ├── lib/api.ts                    # REST API 封装
│   ├── theme/ThemeProvider.tsx       # 外观（浅/深/跟随系统）+ 语言，localStorage 持久化
│   ├── components/
│   │   ├── Sidebar.tsx
│   │   ├── ChatThread.tsx
│   │   ├── MaterialsPanel.tsx
│   │   ├── ProjectLibraryView.tsx    # 原「视频库」，改名为「项目」
│   │   ├── SkillsView.tsx
│   │   ├── SettingsModal.tsx
│   │   └── settings/
│   │       ├── AppearancePane.tsx
│   │       ├── ChannelsPane.tsx      # 添加供应商用「单一 select + optgroup」，不是卡片网格
│   │       ├── ProjectModelsPane.tsx
│   │       └── MediaHostPane.tsx
│   ├── styles/theme.css              # 从旧版迁移的 CSS 变量与配色，去 Apple 风格
│   └── types/api.ts                  # 后端接口类型定义
└── README.md（本文件）
```

## 你需要在本地执行的命令

> ⚠️ 本项目是在没有终端访问权限的环境里用文件读写工具编写出来的，**从未被 `npm install`
> 或编译验证过**。请按下面步骤在你自己的电脑上跑起来，并留意「已知风险」一节。

```bash
# 1. 安装依赖
cd web/frontend
npm install

# 2. 启动开发服务器（默认跑在 5173 端口，自动代理 /api 和 /ws 到 127.0.0.1:8000）
#    先在另一个终端把后端跑起来：uvicorn web.app:app --reload --port 8000
npm run dev

# 如果后端跑在别的端口/主机，可以临时覆盖代理目标：
# KINO_BACKEND_TARGET=http://127.0.0.1:9000 npm run dev

# 3. 构建生产版本（产出到 web/frontend/dist/）
npm run build
```

构建完成后，访问开发服务器打印出的地址（通常是 `http://localhost:5173`）即可看到新版界面。

## 如何让 FastAPI 在生产环境托管构建产物

**没有改动 `web/app.py`**，因为不确定在你的环境里加一行 `StaticFiles mount` 是否会和现有
`/static`、`/output`、`/uploads` 挂载产生路径冲突（尤其是根路径 `/` 现在由
`@app.get("/")` 返回 `web/static/index.html`）。建议你自己评估后，参考下面的写法手动加到
`web/app.py` 里（建议放在所有 `/api`、`/ws` 路由注册完毕之后，避免遮蔽 API 路由）：

```python
# 生产环境：把 Vite 构建产物挂载到根路径，并把旧的 "/" 路由改成可选的开发回退
FRONTEND_DIST = WEB_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount(
        "/app",  # 推荐挂到 /app 这种独立路径，不要直接顶替根路径 "/"
        StaticFiles(directory=str(FRONTEND_DIST), html=True),
        name="frontend",
    )
```

如果你确认要让新前端直接接管根路径 `/`（取代旧的 `index()` 路由返回
`web/static/index.html`），需要：
1. 把现有 `@app.get("/")` 路由删掉或改名；
2. 确保 Vite 构建产物里的静态资源路径（`/assets/...`）不会和现有 `/static`、`/uploads`、
   `/output` 挂载冲突；
3. 用 `StaticFiles(..., html=True)` 挂载到 `/`，并放在**所有** `/api/*`、`/ws/*` 路由
   注册之后（FastAPI 路由匹配按注册顺序，SPA 的 catch-all 必须最后注册，否则会抢占 API 请求）。

这些改动涉及现有路由行为，所以本次没有直接动 `web/app.py`，留给你确认后再改。

## 核心设计：KinoRuntime 是如何桥接 WebSocket 协议的

`src/runtime/KinoRuntime.tsx` 里的 `useKinoRuntime(sessionId)`：

1. 用一个纯 React state（`KinoMessage[]`）作为「单一数据源」，通过 assistant-ui 的
   `useExternalStoreRuntime` 把它渲染成 Thread/Message/Composer。assistant-ui 本身不维护
   任何消息状态，只是状态到 UI 的投影。
2. 连接 `/ws/chat/{session_id}`，收到：
   - `token` → 追加到当前「草稿」assistant 消息的文本；
   - `tool_call` / `tool_result` → 在草稿消息里维护一个 `toolEvents` 列表（运行中/成功/失败），
     渲染为气泡内的工具卡片；
   - `media` → 追加到草稿消息的 `media` 列表，渲染为图片/视频/音频预览卡片；
   - `done` / `error` → 结束当前草稿，标记为已完成消息；
   - `task_status` → 更新顶部任务状态提示（生成中/合成中）；
   - `replay` → 断线重连时用于恢复「正在进行」的任务的当前状态。
3. 工具调用与媒体预览都通过 assistant-ui 的 "tool-call" content part 渲染（`toolName` 为
   真实工具名，或固定值 `"kino.media"` 表示媒体预览卡片），在 `ChatThread.tsx` 的
   `MessagePrimitive.Content` 的 `tools.Fallback` 里统一识别渲染，不用针对每个工具单独注册组件。
4. 历史消息（切换会话 / 刷新页面）通过 `historyToKinoMessages()` 把后端持久化的 OpenAI 风格
   消息（`assistant.tool_calls` + 对应 `tool` 消息）重新分组还原成同样的 `KinoMessage[]` 结构，
   和实时流式产生的结构保持一致，渲染代码完全复用。
5. 发送消息走乐观更新：`onNew` 立即把用户消息加入本地状态，然后通过 WebSocket 发送
   `{ content: "..." }`；停止生成对应 `onCancel`，发送 `{ type: "stop" }`。

## 已知风险 / 你装好依赖后需要留意的地方

1. **assistant-ui 的具体 API 签名**：本项目基于 assistant-ui `^0.7.x` 公开文档里
   `useExternalStoreRuntime` + `ThreadPrimitive` / `ComposerPrimitive` / `MessagePrimitive`
   的典型用法编写。不同版本之间，`ThreadMessageLike` 的字段（例如 assistant 消息的 `status`
   类型、tool-call content part 的 `isError`/`result` 字段名）、`MessagePrimitive.Content`
   的 `components` 入参形状（`Text` / `tools.Fallback`）都有过调整。`npm install` 后如果
   `npm run build` 报类型错误，基本都集中在：
   - `src/runtime/KinoRuntime.tsx` 里 `toThreadMessageLike()` 函数，content part 的字段名；
   - `src/components/ChatThread.tsx` 里 `MessagePrimitive.Content` 的 `components` prop。
   核心的「事件 → state」状态流转逻辑不受影响，调整范围很小。
2. **图标库版本**：用了 `lucide-react`，版本号写的是示例值，`npm install` 时 npm 会自动解析
   到满足 semver 范围的最新版本，一般不需要手动改。
3. **assistant-ui 默认样式表**：本项目完全用自定义 CSS（`src/styles/theme.css`）复刻旧版
   配色和「去 Apple 风格」的视觉（小圆角、少阴影、system-ui/PingFang SC 字体栈），没有引入
   assistant-ui 官方默认样式表，也没有引入 Tailwind。如果你发现某些 primitive 组件默认带了
   意料之外的内联样式/类名，通常是因为 assistant-ui 某些版本的 primitive 会注入少量默认
   data-attribute 样式，可以在 `theme.css` 里针对那个 class 加规则覆盖。
4. **多标签页 / 断线重连的用户消息去重**：当前实现里，发送消息时前端会「乐观」地立即把用户
   消息加入界面，同时忽略服务端回传的 `user_echo` 事件（避免重复显示）。如果你需要支持
   同一会话多个浏览器标签页同时收发消息，`user_echo` 需要用来同步其它标签页，目前这部分
   简化处理了，可以在 `KinoRuntime.tsx` 的 `"user_echo"` case 里扩展。
5. **技能导入（zip / GitHub URL）**：后端有 `/api/skills/import`（zip 上传）和
   `/api/skills/import-url`（GitHub 仓库导入）两个接口，当前 `SkillsView.tsx` 只接了
   新建/编辑/启停/删除，没有做导入 UI（因为这是次要路径）。`api.ts` 里已经封装了
   `importSkillFromUrl`，如需要导入 zip，再加一个 `<input type="file">` + 对应的
   `api.importSkillPackage`（目前 `lib/api.ts` 还没封装这个，需要你自己补一个
   `multipart/form-data` 请求，参照 `uploadMaterial` 的写法）。
6. **项目库的生成链路可视化**：`LibraryItem.generation_chain` 字段已经在类型里定义好，
   但 `ProjectLibraryView.tsx` 目前只展示卡片网格，没有做「点击查看完整生成链路」的详情视图。
   如果需要，可以新增一个详情弹窗，调用 `GET /api/library/{item_id}` 拿完整数据（这个接口
   `lib/api.ts` 里还没封装，按 `getSession` 的写法加一个即可）。

## 和后端的接口契约（仅供核对）

全部路径来自对 `web/app.py`、`web/chat_manager.py`、`core/config_manager.py`、
`core/media_host.py`、`core/skill_manager.py`、`core/library_manager.py` 的实际阅读，
详见 `src/types/api.ts` 顶部注释与各字段类型。核心几个：

- 会话：`POST/GET/DELETE /api/chat/sessions`、`GET /api/chat/sessions/{id}`
- 素材：`POST/GET /api/chat/sessions/{id}/materials`、
  `DELETE .../materials/{category}/{filename}`、
  `GET .../materials/preview/{category}/{filename}`
- 聊天 WebSocket：`ws(s)://.../ws/chat/{session_id}`，客户端发
  `{content}` / `{type:"stop"}` / `{type:"sync"}`，服务端推
  `token/tool_call/tool_result/media/done/error/user_echo/info/task_status/replay`
- 模型与设置：`GET /api/models`、`GET /api/settings`（含 `provider_catalog`）、
  渠道 CRUD `/api/channels*`、项目模型 `PUT /api/project-models/{category}`
- 图传：`GET/PUT /api/media-host`、`POST /api/media-host/test`
- 技能：`GET/POST /api/skills`、`PUT/DELETE /api/skills/{id}`、
  `POST /api/skills/{id}/toggle`
- 项目库（原视频库）：`GET /api/library`、`DELETE /api/library`
