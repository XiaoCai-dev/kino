/**
 * ProjectModelsPane —— 项目模型：文本/图片/视频/语音四类，每类一个下拉选择渠道下的具体模型。
 */
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { ModelCategory, SettingsResponse } from "@/types/api";

interface ProjectModelsPaneProps {
  settings: SettingsResponse | null;
  onReload: () => void;
}

const CATEGORY_ORDER: ModelCategory[] = ["llm", "image", "video", "tts"];

export default function ProjectModelsPane({ settings, onReload }: ProjectModelsPaneProps) {
  const [savingCat, setSavingCat] = useState<ModelCategory | null>(null);

  const options = useMemo(() => {
    if (!settings) return {} as Record<ModelCategory, Array<{ value: string; channelId: string; model: string; label: string }>>;
    const result: Record<string, Array<{ value: string; channelId: string; model: string; label: string }>> = {};
    for (const cat of CATEGORY_ORDER) {
      const list: Array<{ value: string; channelId: string; model: string; label: string }> = [];
      for (const channel of settings.channels) {
        for (const m of channel.models) {
          list.push({
            value: `${channel.id}::${m.model}`,
            channelId: channel.id,
            model: m.model,
            label: `${channel.name} · ${m.model}`,
          });
        }
      }
      result[cat] = list;
    }
    return result as Record<ModelCategory, typeof result.llm>;
  }, [settings]);

  if (!settings) {
    return <div className="kino-hint-text">加载中…</div>;
  }

  const currentValue = (cat: ModelCategory): string => {
    const catData = settings.categories[cat];
    const active = catData?.configs.find((c) => c.id === catData.active_id);
    if (!active) return "";
    return `${active.channel_id}::${active.model}`;
  };

  const onChange = async (cat: ModelCategory, value: string) => {
    if (!value) return;
    const [channelId, model] = value.split("::");
    setSavingCat(cat);
    try {
      await api.setProjectModel(cat, channelId, model);
      onReload();
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setSavingCat(null);
    }
  };

  return (
    <div>
      <div className="kino-section-title" style={{ marginTop: 0 }}>
        项目模型
      </div>
      <div className="kino-hint-text" style={{ marginBottom: 14 }}>
        为文本、图片、视频、语音四类能力分别选择要使用的渠道与模型。需要先在「渠道」里添加供应商并拉取模型。
      </div>
      {CATEGORY_ORDER.map((cat) => (
        <div className="kino-form-group" key={cat}>
          <label className="kino-form-label">{settings.labels[cat]}</label>
          <select
            className="kino-select"
            value={currentValue(cat)}
            disabled={savingCat === cat}
            onChange={(e) => onChange(cat, e.target.value)}
          >
            <option value="">未选择</option>
            {(options[cat] || []).map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      ))}
    </div>
  );
}
