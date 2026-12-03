/**
 * MediaHostPane —— 图传（媒体托管）配置：S3 兼容对象存储 或 本地目录两种模式。
 */
import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { MediaHostConfig, MediaHostTestResult } from "@/types/api";

export default function MediaHostPane() {
  const [config, setConfig] = useState<MediaHostConfig | null>(null);
  const [form, setForm] = useState<Partial<MediaHostConfig>>({});
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<MediaHostTestResult | null>(null);

  const reload = async () => {
    const res = await api.getMediaHost();
    setConfig(res.config);
    setForm(res.config);
  };

  useEffect(() => {
    reload();
  }, []);

  if (!config) {
    return <div className="kino-hint-text">加载中…</div>;
  }

  const save = async () => {
    setSaving(true);
    try {
      const res = await api.updateMediaHost(form);
      setConfig(res.config);
      setForm(res.config);
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const runTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testMediaHost();
      setTestResult(res);
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setTesting(false);
    }
  };

  const provider = form.provider || "s3";

  return (
    <div>
      <div className="kino-section-title" style={{ marginTop: 0 }}>
        图传配置
      </div>
      <div className="kino-hint-text" style={{ marginBottom: 14 }}>
        文生图 / 图生视频等上游接口只认「公网可访问」的图片/视频地址，图传负责把本地素材换成公网 URL。
      </div>

      <div className="kino-form-group">
        <label
          style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}
        >
          <input
            type="checkbox"
            checked={!!form.enabled}
            onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
          />
          启用图传
        </label>
      </div>

      <div className="kino-form-group">
        <label className="kino-form-label">存储方式</label>
        <div className="kino-radio-row">
          <div
            className={`kino-radio-pill ${provider === "s3" ? "active" : ""}`}
            onClick={() => setForm({ ...form, provider: "s3" })}
          >
            S3 兼容对象存储
          </div>
          <div
            className={`kino-radio-pill ${provider === "local" ? "active" : ""}`}
            onClick={() => setForm({ ...form, provider: "local" })}
          >
            本地目录
          </div>
        </div>
      </div>

      {provider === "s3" ? (
        <>
          <div className="kino-form-group">
            <label className="kino-form-label">Endpoint</label>
            <input
              className="kino-input"
              value={form.endpoint || ""}
              onChange={(e) => setForm({ ...form, endpoint: e.target.value })}
              placeholder="https://xxx.r2.cloudflarestorage.com"
            />
          </div>
          <div className="kino-form-group">
            <label className="kino-form-label">Bucket</label>
            <input
              className="kino-input"
              value={form.bucket || ""}
              onChange={(e) => setForm({ ...form, bucket: e.target.value })}
            />
          </div>
          <div className="kino-form-group">
            <label className="kino-form-label">Access Key</label>
            <input
              className="kino-input"
              type="password"
              value={form.access_key || ""}
              onChange={(e) => setForm({ ...form, access_key: e.target.value })}
              placeholder={config.has_access_key ? "留空表示不修改" : ""}
            />
          </div>
          <div className="kino-form-group">
            <label className="kino-form-label">Secret Key</label>
            <input
              className="kino-input"
              type="password"
              value={form.secret_key || ""}
              onChange={(e) => setForm({ ...form, secret_key: e.target.value })}
              placeholder={config.has_secret ? "留空表示不修改" : ""}
            />
          </div>
        </>
      ) : (
        <div className="kino-form-group">
          <label className="kino-form-label">公网地址前缀</label>
          <input
            className="kino-input"
            value={form.public_base_url || ""}
            onChange={(e) => setForm({ ...form, public_base_url: e.target.value })}
            placeholder="https://your-domain.com"
          />
          <div className="kino-hint-text">
            本地目录模式会落盘到 output/media_host/，需要你自己用反向代理把该目录暴露到公网域名。
          </div>
        </div>
      )}

      <div className="kino-form-group">
        <label className="kino-form-label">路径前缀</label>
        <input
          className="kino-input"
          value={form.path_prefix || ""}
          onChange={(e) => setForm({ ...form, path_prefix: e.target.value })}
        />
      </div>

      <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
        <button className="kino-btn kino-btn-primary" onClick={save} disabled={saving}>
          保存配置
        </button>
        <button className="kino-btn" onClick={runTest} disabled={testing}>
          {testing ? <Loader2 size={13} className="kino-spin" /> : null}
          连接测试
        </button>
      </div>

      {testResult && (
        <div style={{ marginTop: 14 }}>
          {testResult.steps.map((step, idx) => (
            <div
              key={idx}
              style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 0", fontSize: 12.5 }}
            >
              {step.ok ? (
                <CheckCircle2 size={14} color="var(--success)" />
              ) : (
                <XCircle size={14} color="var(--danger)" />
              )}
              <span>{step.name}</span>
              <span className="kino-hint-text" style={{ margin: 0 }}>
                {step.detail}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
