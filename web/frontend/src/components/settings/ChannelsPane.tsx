/**
 * ChannelsPane —— 渠道配置列表 + 添加供应商。
 *
 * 用户明确要求过：添加供应商时必须用【单一下拉选择框 select + optgroup 分组】，
 * 不能做成卡片网格。这里严格遵循这个交互：provider_catalog.groups 对应 <optgroup>，
 * provider_catalog.providers 按 group 分桶后作为 <option>。
 */
import { useEffect, useState } from "react";
import { Plus, RefreshCw, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Channel, ProviderCatalog, SettingsResponse } from "@/types/api";

interface ChannelsPaneProps {
  settings: SettingsResponse | null;
  onReload: () => void;
}

interface NewChannelForm {
  providerId: string;
  name: string;
  baseUrl: string;
  apiKey: string;
  protocol: string;
}

function initialForm(catalog: ProviderCatalog | undefined): NewChannelForm {
  const first = catalog?.providers[0];
  return {
    providerId: first?.id || "",
    name: first?.label || "",
    baseUrl: first?.base_url || "",
    apiKey: "",
    protocol: first?.protocol === "custom" ? "openai" : "",
  };
}

export default function ChannelsPane({ settings, onReload }: ChannelsPaneProps) {
  const catalog = settings?.provider_catalog;
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState<NewChannelForm>(() => initialForm(catalog));
  const [saving, setSaving] = useState(false);
  const [modelPickerFor, setModelPickerFor] = useState<Channel | null>(null);
  const [upstreamModels, setUpstreamModels] = useState<string[]>([]);
  const [selectedModels, setSelectedModels] = useState<Set<string>>(new Set());
  const [fetchingModels, setFetchingModels] = useState(false);

  useEffect(() => {
    setForm(initialForm(catalog));
  }, [catalog]);

  if (!settings || !catalog) {
    return <div className="kino-hint-text">加载中…</div>;
  }

  const providerById = (id: string) => catalog.providers.find((p) => p.id === id);

  const onProviderChange = (id: string) => {
    const spec = providerById(id);
    setForm({
      providerId: id,
      name: spec?.label || "",
      baseUrl: spec?.base_url || "",
      apiKey: "",
      protocol: spec?.protocol === "custom" ? "openai" : "",
    });
  };

  const submitAdd = async () => {
    setSaving(true);
    try {
      await api.addChannel({
        name: form.name,
        provider: form.providerId,
        base_url: form.baseUrl,
        api_key: form.apiKey,
        protocol: form.protocol,
      });
      setShowAdd(false);
      onReload();
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const removeChannel = async (channel: Channel) => {
    if (!confirm(`删除渠道「${channel.name}」？`)) return;
    try {
      await api.deleteChannel(channel.id);
      onReload();
    } catch (e) {
      alert((e as Error).message);
    }
  };

  const openModelPicker = async (channel: Channel) => {
    setModelPickerFor(channel);
    setSelectedModels(new Set());
    setUpstreamModels([]);
    setFetchingModels(true);
    try {
      const res = await api.fetchChannelModels(channel.id);
      setUpstreamModels(res.models);
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setFetchingModels(false);
    }
  };

  const confirmAddModels = async () => {
    if (!modelPickerFor || selectedModels.size === 0) return;
    try {
      await api.addChannelModels(modelPickerFor.id, Array.from(selectedModels));
      setModelPickerFor(null);
      onReload();
    } catch (e) {
      alert((e as Error).message);
    }
  };

  const selectedSpec = providerById(form.providerId);

  return (
    <div>
      <div className="kino-view-header" style={{ marginBottom: 10 }}>
        <div className="kino-section-title" style={{ margin: 0 }}>
          模型渠道
        </div>
        <button className="kino-btn kino-btn-primary" onClick={() => setShowAdd(true)}>
          <Plus size={14} />
          添加供应商
        </button>
      </div>

      {settings.channels.length === 0 && (
        <div className="kino-hint-text">还没有配置渠道，点击「添加供应商」开始。</div>
      )}

      {settings.channels.map((channel) => (
        <div className="kino-channel-row" key={channel.id}>
          <div className="info">
            <div className="name">{channel.name}</div>
            <div className="sub">
              {channel.provider_label} · {channel.base_url} · 模型 {channel.models.length} 个
            </div>
          </div>
          <div className="kino-inline-actions">
            <button className="kino-btn" onClick={() => openModelPicker(channel)}>
              管理模型
            </button>
            <button className="kino-btn kino-btn-danger" onClick={() => removeChannel(channel)}>
              <Trash2 size={13} />
            </button>
          </div>
        </div>
      ))}

      {showAdd && (
        <div className="kino-modal-overlay" onClick={() => setShowAdd(false)}>
          <div
            className="kino-modal"
            style={{ width: 480, flexDirection: "column" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="kino-modal-content-head">
              <span>添加供应商</span>
              <button className="kino-icon-btn" onClick={() => setShowAdd(false)}>
                <X size={16} />
              </button>
            </div>
            <div className="kino-modal-content-body">
              <div className="kino-form-group">
                <label className="kino-form-label">选择供应商</label>
                {/* 关键交互：单一 select + optgroup 分组，不做卡片网格 */}
                <select
                  className="kino-select"
                  value={form.providerId}
                  onChange={(e) => onProviderChange(e.target.value)}
                >
                  {catalog.groups.map((group) => (
                    <optgroup key={group.key} label={group.label}>
                      {catalog.providers
                        .filter((p) => p.group === group.key)
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.label}
                            {p.category_names.length ? ` (${p.category_names.join("/")})` : ""}
                          </option>
                        ))}
                    </optgroup>
                  ))}
                </select>
                {selectedSpec?.hint && <div className="kino-hint-text">{selectedSpec.hint}</div>}
              </div>

              {selectedSpec?.protocol === "custom" && (
                <div className="kino-form-group">
                  <label className="kino-form-label">协议</label>
                  <select
                    className="kino-select"
                    value={form.protocol}
                    onChange={(e) => setForm({ ...form, protocol: e.target.value })}
                  >
                    {catalog.protocols.map((p) => (
                      <option key={p.value} value={p.value}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="kino-form-group">
                <label className="kino-form-label">渠道名称</label>
                <input
                  className="kino-input"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">Base URL</label>
                <input
                  className="kino-input"
                  value={form.baseUrl}
                  onChange={(e) => setForm({ ...form, baseUrl: e.target.value })}
                  placeholder="https://..."
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">API Key</label>
                <input
                  className="kino-input"
                  type="password"
                  value={form.apiKey}
                  onChange={(e) => setForm({ ...form, apiKey: e.target.value })}
                />
              </div>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "flex-end",
                gap: 8,
                padding: "12px 18px",
                borderTop: "1px solid var(--border)",
              }}
            >
              <button className="kino-btn" onClick={() => setShowAdd(false)}>
                取消
              </button>
              <button className="kino-btn kino-btn-primary" onClick={submitAdd} disabled={saving}>
                保存
              </button>
            </div>
          </div>
        </div>
      )}

      {modelPickerFor && (
        <div className="kino-modal-overlay" onClick={() => setModelPickerFor(null)}>
          <div
            className="kino-modal"
            style={{ width: 440, flexDirection: "column" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="kino-modal-content-head">
              <span>{modelPickerFor.name} · 模型库</span>
              <button className="kino-icon-btn" onClick={() => setModelPickerFor(null)}>
                <X size={16} />
              </button>
            </div>
            <div className="kino-modal-content-body">
              {fetchingModels && <div className="kino-hint-text">正在拉取上游模型列表…</div>}
              {!fetchingModels && upstreamModels.length === 0 && (
                <div className="kino-hint-text">未能拉取到模型列表，可稍后重试。</div>
              )}
              {upstreamModels.map((m) => (
                <label
                  key={m}
                  style={{ display: "flex", gap: 8, alignItems: "center", padding: "4px 0" }}
                >
                  <input
                    type="checkbox"
                    checked={selectedModels.has(m)}
                    onChange={(e) => {
                      const next = new Set(selectedModels);
                      if (e.target.checked) next.add(m);
                      else next.delete(m);
                      setSelectedModels(next);
                    }}
                  />
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 12.5 }}>{m}</span>
                </label>
              ))}
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                gap: 8,
                padding: "12px 18px",
                borderTop: "1px solid var(--border)",
              }}
            >
              <button className="kino-btn" onClick={() => openModelPicker(modelPickerFor)}>
                <RefreshCw size={13} />
                重新拉取
              </button>
              <button className="kino-btn kino-btn-primary" onClick={confirmAddModels}>
                添加所选（{selectedModels.size}）
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
