/**
 * SettingsModal —— 设置弹窗：外观 / 渠道 / 项目模型 / 图传 四个 tab。
 */
import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";
import type { SettingsResponse } from "@/types/api";
import AppearancePane from "./settings/AppearancePane";
import ChannelsPane from "./settings/ChannelsPane";
import ProjectModelsPane from "./settings/ProjectModelsPane";
import MediaHostPane from "./settings/MediaHostPane";

type TabKey = "appearance" | "channels" | "project-models" | "media-host";

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: "appearance", label: "外观" },
  { key: "channels", label: "渠道" },
  { key: "project-models", label: "项目模型" },
  { key: "media-host", label: "图传" },
];

interface SettingsModalProps {
  onClose: () => void;
}

export default function SettingsModal({ onClose }: SettingsModalProps) {
  const [tab, setTab] = useState<TabKey>("appearance");
  const [settings, setSettings] = useState<SettingsResponse | null>(null);

  const reload = async () => {
    try {
      const res = await api.getSettings();
      setSettings(res);
    } catch {
      setSettings(null);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  return (
    <div className="kino-modal-overlay" onClick={onClose}>
      <div className="kino-modal" onClick={(e) => e.stopPropagation()}>
        <div className="kino-modal-tabs">
          {TABS.map((t) => (
            <button
              key={t.key}
              className={`kino-modal-tab ${tab === t.key ? "active" : ""}`}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="kino-modal-content">
          <div className="kino-modal-content-head">
            <span>{TABS.find((t) => t.key === tab)?.label}</span>
            <button className="kino-icon-btn" onClick={onClose}>
              <X size={16} />
            </button>
          </div>
          <div className="kino-modal-content-body">
            {tab === "appearance" && <AppearancePane />}
            {tab === "channels" && <ChannelsPane settings={settings} onReload={reload} />}
            {tab === "project-models" && (
              <ProjectModelsPane settings={settings} onReload={reload} />
            )}
            {tab === "media-host" && <MediaHostPane />}
          </div>
        </div>
      </div>
    </div>
  );
}
