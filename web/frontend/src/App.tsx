/**
 * App —— 应用总入口：侧边栏 + 主内容区（聊天/项目/技能）+ 素材面板 + 设置弹窗。
 */
import { useCallback, useEffect, useState } from "react";
import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { Image as ImageIcon, Wifi, WifiOff } from "lucide-react";
import Sidebar, { type ViewKind } from "@/components/Sidebar";
import ChatThread from "@/components/ChatThread";
import MaterialsPanel from "@/components/MaterialsPanel";
import ProjectLibraryView from "@/components/ProjectLibraryView";
import SkillsView from "@/components/SkillsView";
import SettingsModal from "@/components/SettingsModal";
import { useKinoRuntime } from "@/runtime/KinoRuntime";
import { api } from "@/lib/api";
import type { ChatSessionSummary } from "@/types/api";

export default function App() {
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [view, setView] = useState<ViewKind>("chat");
  const [showMaterials, setShowMaterials] = useState(true);
  const [showSettings, setShowSettings] = useState(false);

  const reloadSessions = useCallback(async () => {
    try {
      const res = await api.listSessions();
      setSessions(res.sessions);
      return res.sessions;
    } catch {
      return [];
    }
  }, []);

  useEffect(() => {
    reloadSessions().then((list) => {
      if (list.length > 0 && !activeSessionId) {
        setActiveSessionId(list[0].id);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleNewSession = useCallback(async () => {
    const { session } = await api.createSession();
    setActiveSessionId(session.id);
    setView("chat");
    await reloadSessions();
  }, [reloadSessions]);

  const handleSelectSession = useCallback((id: string) => {
    setActiveSessionId(id);
    setView("chat");
  }, []);

  const handleDeleteSession = useCallback(
    async (id: string) => {
      if (!confirm("删除这个对话？素材与生成内容也会一并清理。")) return;
      await api.deleteSession(id);
      const list = await reloadSessions();
      if (activeSessionId === id) {
        setActiveSessionId(list[0]?.id ?? null);
      }
    },
    [activeSessionId, reloadSessions]
  );

  const { runtime, connected, task } = useKinoRuntime(view === "chat" ? activeSessionId : null);

  const activeSession = sessions.find((s) => s.id === activeSessionId);

  return (
    <div className="kino-app">
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        view={view}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
        onChangeView={setView}
        onOpenSettings={() => setShowSettings(true)}
      />

      <div className="kino-main">
        <div className="kino-topbar">
          <span className="kino-topbar-title">
            {view === "chat" && (activeSession?.title || "新对话")}
            {view === "project" && "项目"}
            {view === "skills" && "技能"}
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {view === "chat" && activeSessionId && (
              <>
                <span
                  title={connected ? "已连接" : "未连接"}
                  style={{ color: connected ? "var(--success)" : "var(--text-tertiary)", display: "flex" }}
                >
                  {connected ? <Wifi size={14} /> : <WifiOff size={14} />}
                </span>
                {task && task.status !== "completed" && task.status !== "failed" && (
                  <span className="kino-hint-text" style={{ margin: 0 }}>
                    {task.status === "generating"
                      ? "素材生成中…"
                      : task.status === "composing"
                      ? "合成中…"
                      : "处理中…"}
                  </span>
                )}
                <button
                  className="kino-icon-btn"
                  onClick={() => setShowMaterials((v) => !v)}
                  title="素材库"
                >
                  <ImageIcon size={16} />
                </button>
              </>
            )}
          </div>
        </div>

        {view === "chat" && activeSessionId && (
          <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
            <AssistantRuntimeProvider runtime={runtime}>
              <ChatThread />
            </AssistantRuntimeProvider>
            {showMaterials && (
              <MaterialsPanel sessionId={activeSessionId} onClose={() => setShowMaterials(false)} />
            )}
          </div>
        )}
        {view === "chat" && !activeSessionId && (
          <div className="kino-empty-state" style={{ flex: 1 }}>
            <div>还没有对话，点击左侧「新建对话」开始创作</div>
          </div>
        )}
        {view === "project" && <ProjectLibraryView />}
        {view === "skills" && <SkillsView />}
      </div>

      {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
    </div>
  );
}
