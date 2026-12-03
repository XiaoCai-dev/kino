/**
 * ChatThread —— 基于 assistant-ui 的 primitive 组件搭建的聊天界面。
 *
 * 使用 ThreadPrimitive / ComposerPrimitive / MessagePrimitive 这一组底层 primitive，
 * 而不是直接用高层封装好的 <Thread />，是为了完全掌控气泡样式、工具卡片渲染、
 * 媒体预览卡片的展现方式，贴合旧版 web/static/index.html 的视觉语言。
 *
 * ⚠️ 版本风险提示：MessagePrimitive.Content 的 `components` 入参形状
 * （Text / tools.Fallback 等）在 assistant-ui 不同版本间可能略有出入。
 * 如果 `npm run build` 时 TypeScript 在这里报类型错误，通常只需要对照
 * node_modules/@assistant-ui/react 里 MessagePrimitive 的类型定义调整
 * components 对象的 key 名，核心渲染逻辑（ToolCard / MediaCard）不需要改。
 */
import { useState } from "react";
import {
  ThreadPrimitive,
  ComposerPrimitive,
  MessagePrimitive,
  type ToolCallContentPartComponent,
} from "@assistant-ui/react";
import {
  ArrowUp,
  Bot,
  CheckCircle2,
  Loader2,
  Square,
  User,
  XCircle,
} from "lucide-react";

const TOOL_LABELS: Record<string, string> = {
  generate_image: "生成图片",
  generate_video: "生成视频",
  text_to_speech: "文字转语音",
  extract_last_frame: "提取末帧",
  download_file: "下载文件",
  ffmpeg_compose: "合成视频",
  list_materials: "查看素材库",
  bash: "执行命令",
};

function ToolStatusBadge({ status }: { status: boolean | undefined | null }) {
  if (status === undefined) {
    return (
      <span className="kino-tool-status running">
        <Loader2 size={11} className="kino-spin" /> 执行中
      </span>
    );
  }
  if (status) {
    return (
      <span className="kino-tool-status success">
        <CheckCircle2 size={11} /> 完成
      </span>
    );
  }
  return (
    <span className="kino-tool-status error">
      <XCircle size={11} /> 失败
    </span>
  );
}

function MediaCard({ item }: { item: { type: string; url: string } }) {
  return (
    <div className="kino-media-card">
      {item.type === "image" && <img src={item.url} alt="生成图片" loading="lazy" />}
      {item.type === "video" && <video src={item.url} controls preload="metadata" />}
      {item.type === "audio" && <audio src={item.url} controls />}
    </div>
  );
}

/** 工具调用 / 媒体预览的统一渲染入口（作为 MessagePrimitive.Content 的 tools.Fallback 使用）。 */
const ToolFallback: ToolCallContentPartComponent = ({ toolName, args, result }) => {
  if (toolName === "kino.media") {
    return (
      <div className="kino-media-grid">
        <MediaCard item={args as { type: string; url: string }} />
      </div>
    );
  }
  const label = TOOL_LABELS[toolName] || toolName;
  const r = result as { success?: boolean; error?: string } | undefined;
  return (
    <div className="kino-tool-card">
      <div className="kino-tool-card-head">
        <span className="name">{label}</span>
        <ToolStatusBadge status={r?.success} />
      </div>
      <div className="kino-tool-card-body">
        {JSON.stringify(args, null, 2)}
        {r?.error ? `\n错误：${r.error}` : ""}
      </div>
    </div>
  );
};

function UserMessage() {
  return (
    <div className="kino-message-row user">
      <MessagePrimitive.Root>
        <div className="kino-message-bubble">
          <MessagePrimitive.Content />
        </div>
      </MessagePrimitive.Root>
      <div className="kino-message-avatar">
        <User size={14} />
      </div>
    </div>
  );
}

function AssistantMessage() {
  return (
    <div className="kino-message-row assistant">
      <div className="kino-message-avatar">
        <Bot size={14} />
      </div>
      <MessagePrimitive.Root>
        <div className="kino-message-bubble">
          <MessagePrimitive.Content
            components={{
              Text: ({ text }) => <span>{text}</span>,
              tools: { Fallback: ToolFallback },
            }}
          />
        </div>
      </MessagePrimitive.Root>
    </div>
  );
}

function Composer() {
  return (
    <div className="kino-composer-wrap">
      <ComposerPrimitive.Root className="kino-composer">
        <ComposerPrimitive.Input
          placeholder="给 Kino 发消息，描述你想要的视频创意…"
          rows={1}
          autoFocus
        />
        <ThreadPrimitive.If running={false}>
          <ComposerPrimitive.Send asChild>
            <button className="kino-composer-send" aria-label="发送">
              <ArrowUp size={16} />
            </button>
          </ComposerPrimitive.Send>
        </ThreadPrimitive.If>
        <ThreadPrimitive.If running>
          <ComposerPrimitive.Cancel asChild>
            <button className="kino-composer-stop" aria-label="停止生成">
              <Square size={13} fill="currentColor" />
            </button>
          </ComposerPrimitive.Cancel>
        </ThreadPrimitive.If>
      </ComposerPrimitive.Root>
      <div className="kino-composer-hint">Kino 会基于会话素材库创作，Enter 发送 · Shift+Enter 换行</div>
    </div>
  );
}

export default function ChatThread() {
  const [showEmptyHint] = useState(true);
  return (
    <ThreadPrimitive.Root className="kino-thread-root">
      <ThreadPrimitive.Viewport className="kino-thread-viewport">
        <ThreadPrimitive.Empty>
          {showEmptyHint && (
            <div className="kino-thread-empty">
              <Bot size={28} />
              <div>描述你的创意，Kino 会帮你分镜、生成素材并合成视频</div>
            </div>
          )}
        </ThreadPrimitive.Empty>
        <ThreadPrimitive.Messages
          components={{
            UserMessage,
            AssistantMessage,
          }}
        />
      </ThreadPrimitive.Viewport>
      <Composer />
    </ThreadPrimitive.Root>
  );
}
