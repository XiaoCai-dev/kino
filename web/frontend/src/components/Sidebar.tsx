/**
 * Sidebar —— 新建对话、会话列表、项目（原「视频库」）、技能、设置入口。
 * 图标统一使用 lucide-react（线性风格，等同旧版使用的 tabler 风格图标），不使用 emoji。
 */
import {
  FolderKanban,
  MessageSquarePlus,
  Moon,
  Settings,
  Sparkles,
  Sun,
  Trash2,
} from "lucide-react";
import type { ChatSessionSummary } from "@/types/api";
import { useTheme } from "@/theme/ThemeProvider";

export type ViewKind = "chat" | "project" | "skills";

interface SidebarProps {
  sessions: ChatSessionSummary[];
  activeSessionId: string | null;
  view: ViewKind;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string) => void;
  onChangeView: (view: ViewKind) => void;
  onOpenSettings: () => void;
}

export default function Sidebar({
  sessions,
  activeSessionId,
  view,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onChangeView,
  onOpenSettings,
}: SidebarProps) {
  const { resolvedTheme, themeMode, setThemeMode } = useTheme();

  const toggleQuickTheme = () => {
    setThemeMode(resolvedTheme === "dark" ? "light" : "dark");
  };

  return (
    <aside className="kino-sidebar">
      <div className="kino-sidebar-brand">
        <span className="dot" />
        Kino
      </div>

      <button className="kino-nav-btn" onClick={onNewSession}>
        <MessageSquarePlus size={16} />
        新建对话
      </button>
      <button
        className={`kino-nav-btn ${view === "project" ? "active" : ""}`}
        onClick={() => onChangeView("project")}
      >
        <FolderKanban size={16} />
        项目
      </button>
      <button
        className={`kino-nav-btn ${view === "skills" ? "active" : ""}`}
        onClick={() => onChangeView("skills")}
      >
        <Sparkles size={16} />
        技能
      </button>

      <div className="kino-sidebar-divider" />
      <div className="kino-sidebar-section-title">对话</div>
      <div className="kino-session-list">
        {sessions.map((s) => (
          <div
            key={s.id}
            className={`kino-session-item ${view === "chat" && activeSessionId === s.id ? "active" : ""}`}
            onClick={() => onSelectSession(s.id)}
          >
            <span className="title">{s.title || "新对话"}</span>
            <button
              className="delete-btn"
              title="删除对话"
              onClick={(e) => {
                e.stopPropagation();
                onDeleteSession(s.id);
              }}
            >
              <Trash2 size={13} />
            </button>
          </div>
        ))}
        {sessions.length === 0 && (
          <div className="kino-sidebar-section-title" style={{ padding: "6px 10px" }}>
            暂无对话
          </div>
        )}
      </div>

      <div className="kino-sidebar-footer">
        <button className="kino-nav-btn" onClick={toggleQuickTheme}>
          {resolvedTheme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
          {resolvedTheme === "dark" ? "浅色模式" : "深色模式"}
        </button>
        <button className="kino-nav-btn" onClick={onOpenSettings}>
          <Settings size={16} />
          设置
        </button>
      </div>
    </aside>
  );
}
