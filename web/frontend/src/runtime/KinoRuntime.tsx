/**
 * KinoRuntime —— 把后端 WebSocket 聊天协议桥接到 assistant-ui 的 Thread 模型。
 *
 * 设计说明（重要，便于日后维护）：
 * - 使用 assistant-ui 的 `useExternalStoreRuntime`：我们完全自己持有消息状态（一个
 *   KinoMessage[] 数组），assistant-ui 只负责把它渲染成 Thread/Message/Composer UI，
 *   以及把用户输入、取消操作回调给我们。
 * - 每一轮「用户消息 -> 可能多次工具调用 -> 最终文本」在后端 chat_manager.py 里会产生
 *   多条 OpenAI 格式消息（多个 assistant+tool_calls，最后一个纯文本 assistant），
 *   但在 UI 上我们希望展示为「一个助手气泡 + 气泡内多张工具卡片 + 最终文字」，
 *   所以这里用一个可变的「草稿」助手消息（isDone=false）在流式阶段持续原地更新，
 *   直到收到 `done`/`error` 才 finalize。
 * - 工具调用在 assistant-ui 内部表现为消息 content 里的 "tool-call" 内容块
 *   （ToolCallContentPart）。生成的图片/视频/音频（后端的 `media` 事件）也复用
 *   "tool-call" 内容块，toolName 固定为 "kino.media"，由 ChatThread.tsx 识别并渲染
 *   成媒体卡片，而不是文字卡片。
 *
 * ⚠️ 已知风险（npm install 后请留意）：
 * assistant-ui 的 `useExternalStoreRuntime` / `ThreadMessageLike` / `AppendMessage`
 * 的具体字段在不同版本间有过调整（例如 content part 的 "status" 字段、tool-call 的
 * "isError" 字段命名）。这里按 0.7.x 公开文档的典型用法编写，如果 TypeScript 报类型
 * 不匹配，通常只需要微调 toThreadMessageLike() 里 content part 的字段名，核心的状态流
 * 转逻辑（事件 -> state）不需要改。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  useExternalStoreRuntime,
  type AppendMessage,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import { api, wsUrl } from "@/lib/api";
import type {
  ChatHistoryMessage,
  MediaItem,
  ServerEvent,
  TaskRecord,
} from "@/types/api";

// ==================== 内部消息模型 ====================

export interface KinoToolEvent {
  id: string;
  name: string;
  args: Record<string, unknown>;
  status: "running" | "success" | "error";
  error?: string;
}

export interface KinoUserMessage {
  id: string;
  role: "user";
  text: string;
  createdAt: Date;
}

export interface KinoAssistantMessage {
  id: string;
  role: "assistant";
  text: string;
  toolEvents: KinoToolEvent[];
  media: MediaItem[];
  createdAt: Date;
  isDone: boolean;
  isError: boolean;
}

export type KinoMessage = KinoUserMessage | KinoAssistantMessage;

let idCounter = 0;
function nextId(prefix: string): string {
  idCounter += 1;
  return `${prefix}_${Date.now()}_${idCounter}`;
}

function emptyAssistant(): KinoAssistantMessage {
  return {
    id: nextId("asst"),
    role: "assistant",
    text: "",
    toolEvents: [],
    media: [],
    createdAt: new Date(),
    isDone: false,
    isError: false,
  };
}

// ==================== 历史消息重放（会话切换 / 刷新页面） ====================

/** 从工具结果 JSON 文本中提取媒体项，逻辑对应 web/chat_manager.py 里 _run_agent_loop 的媒体探测。 */
function extractMediaFromToolResult(toolName: string, rawContent: string): MediaItem[] {
  const items: MediaItem[] = [];
  let parsed: any;
  try {
    parsed = JSON.parse(rawContent);
  } catch {
    return items;
  }
  const data = parsed?.data;
  if (!data || typeof data !== "object") return items;

  if (Array.isArray(data.images)) {
    for (const url of data.images) {
      if (typeof url === "string" && url) items.push({ type: "image", url });
    }
  }
  if (typeof data.video_url === "string" && data.video_url) {
    items.push({ type: "video", url: data.video_url });
  }
  if (typeof data.audio_path === "string" && data.audio_path) {
    let clean = data.audio_path.replace(/\\/g, "/");
    const idx = clean.indexOf("output/");
    if (idx >= 0) clean = clean.slice(idx + "output/".length);
    items.push({ type: "audio", url: `/output/${clean}` });
  }
  if (toolName === "ffmpeg_compose" && typeof data.file_path === "string" && data.file_path) {
    let clean = data.file_path.replace(/\\/g, "/");
    const idx = clean.indexOf("output/");
    if (idx >= 0) clean = clean.slice(idx + "output/".length);
    const ext = clean.split(".").pop()?.toLowerCase() || "";
    if (["mp4", "mov", "avi", "mkv", "webm"].includes(ext)) {
      items.push({ type: "video", url: `/output/${clean}` });
    } else if (["mp3", "wav", "aac", "flac", "ogg", "m4a"].includes(ext)) {
      items.push({ type: "audio", url: `/output/${clean}` });
    }
  }
  return items;
}

/** 把后端持久化的 OpenAI 风格历史消息，还原成 KinoMessage[]（用于打开会话/刷新页面）。 */
export function historyToKinoMessages(history: ChatHistoryMessage[]): KinoMessage[] {
  const result: KinoMessage[] = [];
  let draft: KinoAssistantMessage | null = null;

  const flushDraft = () => {
    if (draft) {
      draft.isDone = true;
      result.push(draft);
      draft = null;
    }
  };

  for (const msg of history) {
    if (msg.role === "user") {
      flushDraft();
      const text = typeof msg.content === "string" ? msg.content : "";
      result.push({ id: nextId("user"), role: "user", text, createdAt: new Date() });
      continue;
    }
    if (msg.role === "assistant" && msg.tool_calls && msg.tool_calls.length > 0) {
      if (!draft) draft = emptyAssistant();
      for (const tc of msg.tool_calls) {
        let args: Record<string, unknown> = {};
        try {
          args = JSON.parse(tc.function.arguments || "{}");
        } catch {
          args = {};
        }
        draft.toolEvents.push({
          id: tc.id,
          name: tc.function.name,
          args,
          status: "running",
        });
      }
      continue;
    }
    if (msg.role === "tool") {
      if (!draft) continue;
      const rawContent =
        typeof msg.content === "string" ? msg.content : JSON.stringify(msg.content ?? {});
      const event = draft.toolEvents.find((e) => e.id === msg.tool_call_id);
      if (event) {
        let parsed: any;
        try {
          parsed = JSON.parse(rawContent);
        } catch {
          parsed = { success: false };
        }
        event.status = parsed?.success ? "success" : "error";
        if (parsed?.error) event.error = String(parsed.error);
        const media = extractMediaFromToolResult(event.name, rawContent);
        if (media.length) draft.media.push(...media);
      }
      continue;
    }
    if (msg.role === "assistant" && !msg.tool_calls) {
      if (!draft) draft = emptyAssistant();
      draft.text = typeof msg.content === "string" ? msg.content : draft.text;
      flushDraft();
      continue;
    }
  }
  flushDraft();
  return result;
}

// ==================== assistant-ui 消息格式转换 ====================

function toThreadMessageLike(m: KinoMessage): ThreadMessageLike {
  if (m.role === "user") {
    return {
      id: m.id,
      role: "user",
      createdAt: m.createdAt,
      content: [{ type: "text", text: m.text }],
    };
  }

  const parts: ThreadMessageLike["content"] = [] as any;
  if (m.text) {
    (parts as any[]).push({ type: "text", text: m.text });
  }
  for (const te of m.toolEvents) {
    (parts as any[]).push({
      type: "tool-call",
      toolCallId: te.id,
      toolName: te.name,
      args: te.args,
      argsText: JSON.stringify(te.args ?? {}),
      isError: te.status === "error",
      result:
        te.status === "running"
          ? undefined
          : { success: te.status === "success", error: te.error },
    });
  }
  m.media.forEach((mi, idx) => {
    (parts as any[]).push({
      type: "tool-call",
      toolCallId: `media_${m.id}_${idx}`,
      toolName: "kino.media",
      args: mi,
      argsText: JSON.stringify(mi),
      result: { ok: true },
    });
  });
  if ((parts as any[]).length === 0) {
    (parts as any[]).push({ type: "text", text: m.isDone ? "" : "…" });
  }

  return {
    id: m.id,
    role: "assistant",
    createdAt: m.createdAt,
    content: parts,
    status: m.isDone
      ? { type: "complete", reason: m.isError ? "unknown" : "stop" }
      : { type: "running" },
  } as ThreadMessageLike;
}

// ==================== 主 Hook ====================

export interface KinoRuntimeHandle {
  runtime: ReturnType<typeof useExternalStoreRuntime>;
  connected: boolean;
  task: TaskRecord | null;
  infoMessage: string | null;
}

export function useKinoRuntime(sessionId: string | null): KinoRuntimeHandle {
  const [messages, setMessages] = useState<KinoMessage[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const [connected, setConnected] = useState(false);
  const [task, setTask] = useState<TaskRecord | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // 更新/创建「草稿」助手消息（流式阶段的最后一条 assistant 消息）
  const updateDraft = useCallback(
    (updater: (draft: KinoAssistantMessage) => KinoAssistantMessage) => {
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last && last.role === "assistant" && !last.isDone) {
          const updated = updater({ ...last, toolEvents: [...last.toolEvents], media: [...last.media] });
          return [...prev.slice(0, -1), updated];
        }
        const fresh = updater(emptyAssistant());
        return [...prev, fresh];
      });
    },
    []
  );

  const handleServerEvent = useCallback(
    (event: ServerEvent) => {
      switch (event.type) {
        case "token": {
          updateDraft((d) => ({ ...d, text: d.text + event.content }));
          break;
        }
        case "tool_call": {
          updateDraft((d) => ({
            ...d,
            toolEvents: [
              ...d.toolEvents,
              { id: nextId("tool"), name: event.name, args: event.arguments, status: "running" },
            ],
          }));
          break;
        }
        case "tool_result": {
          updateDraft((d) => {
            const events = [...d.toolEvents];
            for (let i = events.length - 1; i >= 0; i--) {
              if (events[i].name === event.name && events[i].status === "running") {
                events[i] = {
                  ...events[i],
                  status: event.success ? "success" : "error",
                  error: event.data?.error,
                };
                break;
              }
            }
            return { ...d, toolEvents: events };
          });
          break;
        }
        case "media": {
          updateDraft((d) => ({ ...d, media: [...d.media, ...event.items] }));
          break;
        }
        case "task_status": {
          setTask(event.task);
          break;
        }
        case "done": {
          setIsRunning(false);
          updateDraft((d) => ({ ...d, text: event.content || d.text, isDone: true }));
          break;
        }
        case "error": {
          setIsRunning(false);
          updateDraft((d) => ({
            ...d,
            text: d.text || `出错了：${event.message}`,
            isDone: true,
            isError: true,
          }));
          break;
        }
        case "user_echo": {
          // 单客户端场景下我们已经在 onNew 中乐观添加过用户消息，这里不重复添加。
          break;
        }
        case "info": {
          setInfoMessage(event.message);
          break;
        }
        case "replay": {
          setIsRunning(event.running);
          if (event.running) {
            setMessages((prev) => {
              const withoutTrailingDraft =
                prev.length && prev[prev.length - 1].role === "assistant" && !(prev[prev.length - 1] as KinoAssistantMessage).isDone
                  ? prev.slice(0, -1)
                  : prev;
              const draft: KinoAssistantMessage = {
                id: nextId("asst"),
                role: "assistant",
                text: event.content,
                toolEvents: event.tool_events.map((te) => ({
                  id: nextId("tool"),
                  name: te.name,
                  args: te.arguments,
                  status: te.success === null ? "running" : te.success ? "success" : "error",
                  error: te.error,
                })),
                media: event.media_items,
                createdAt: new Date(),
                isDone: false,
                isError: false,
              };
              return [...withoutTrailingDraft, draft];
            });
          }
          if (event.task) setTask(event.task);
          break;
        }
      }
    },
    [updateDraft]
  );

  // 加载历史消息（切换会话 / 首次打开）
  useEffect(() => {
    if (!sessionId) {
      setMessages([]);
      return;
    }
    let cancelled = false;
    api
      .getSession(sessionId)
      .then(({ session }) => {
        if (cancelled) return;
        setMessages(historyToKinoMessages(session.messages));
      })
      .catch(() => {
        if (!cancelled) setMessages([]);
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // 建立 WebSocket 连接
  useEffect(() => {
    if (!sessionId) return;
    const socket = new WebSocket(wsUrl(`/ws/chat/${sessionId}`));
    wsRef.current = socket;

    socket.onopen = () => {
      setConnected(true);
      socket.send(JSON.stringify({ type: "sync" }));
    };
    socket.onclose = () => setConnected(false);
    socket.onerror = () => setConnected(false);
    socket.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as ServerEvent;
        handleServerEvent(data);
      } catch {
        /* 忽略无法解析的消息（如心跳 pong） */
      }
    };

    return () => {
      socket.close();
      if (wsRef.current === socket) wsRef.current = null;
    };
  }, [sessionId, handleServerEvent]);

  const onNew = useCallback(
    async (msg: AppendMessage) => {
      const text = msg.content
        .filter((c): c is { type: "text"; text: string } => c.type === "text")
        .map((c) => c.text)
        .join("\n")
        .trim();
      if (!text) return;

      setMessages((prev) => [
        ...prev,
        { id: nextId("user"), role: "user", text, createdAt: new Date() },
      ]);
      setIsRunning(true);

      const socket = wsRef.current;
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ content: text }));
      } else {
        // 连接未就绪：等待一次性重连后发送（简单重试，最多等待 3 秒）
        const start = Date.now();
        const trySend = () => {
          if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ content: text }));
          } else if (Date.now() - start < 3000) {
            setTimeout(trySend, 200);
          }
        };
        trySend();
      }
    },
    []
  );

  const onCancel = useCallback(async () => {
    wsRef.current?.send(JSON.stringify({ type: "stop" }));
  }, []);

  const threadMessages = useMemo(() => messages.map(toThreadMessageLike), [messages]);

  const runtime = useExternalStoreRuntime({
    isRunning,
    messages: threadMessages,
    convertMessage: (m: ThreadMessageLike) => m,
    onNew,
    onCancel,
  });

  return { runtime, connected, task, infoMessage };
}
