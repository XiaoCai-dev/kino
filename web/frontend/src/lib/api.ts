/**
 * 统一封装对 Kino 后端 REST API 的调用。
 * 所有路径与 web/app.py 中定义的路由一一对应。
 */
import type {
  AllModelsResponse,
  ChannelModelRef,
  ChatSessionDetail,
  ChatSessionSummary,
  LibraryResponse,
  MaterialCategory,
  MediaHostConfig,
  MediaHostTestResult,
  ModelCategory,
  SessionMaterialsResponse,
  SettingsResponse,
  Skill,
  UploadMaterialResponse,
} from "@/types/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, {
    headers:
      init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json", ...(init.headers || {}) }
        : init?.headers,
    ...init,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const data = await resp.json();
      detail = data?.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail || `请求失败: ${resp.status}`);
  }
  return (await resp.json()) as T;
}

const json = (body: unknown) => JSON.stringify(body);

// ---------- 会话 ----------

export const api = {
  // 会话
  listSessions: () =>
    request<{ success: boolean; sessions: ChatSessionSummary[] }>("/api/chat/sessions"),
  createSession: (title = "") =>
    request<{ success: boolean; session: ChatSessionDetail }>("/api/chat/sessions", {
      method: "POST",
      body: json({ title }),
    }),
  getSession: (sessionId: string) =>
    request<{ success: boolean; session: ChatSessionDetail }>(
      `/api/chat/sessions/${sessionId}`
    ),
  deleteSession: (sessionId: string) =>
    request<{ success: boolean }>(`/api/chat/sessions/${sessionId}`, { method: "DELETE" }),

  // 素材
  listMaterials: (sessionId: string, category?: MaterialCategory) =>
    request<SessionMaterialsResponse>(
      `/api/chat/sessions/${sessionId}/materials${category ? `?category=${category}` : ""}`
    ),
  uploadMaterial: async (sessionId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<UploadMaterialResponse>(`/api/chat/sessions/${sessionId}/materials`, {
      method: "POST",
      body: form,
    });
  },
  deleteMaterial: (sessionId: string, category: string, filename: string) =>
    request<{ success: boolean; message: string }>(
      `/api/chat/sessions/${sessionId}/materials/${category}/${encodeURIComponent(filename)}`,
      { method: "DELETE" }
    ),
  materialPreviewUrl: (sessionId: string, category: string, filename: string) =>
    `/api/chat/sessions/${sessionId}/materials/preview/${category}/${encodeURIComponent(
      filename
    )}`,

  // 模型 / 渠道 / 设置
  getModels: () => request<AllModelsResponse>("/api/models"),
  getSettings: () => request<SettingsResponse>("/api/settings"),
  addChannel: (data: { name: string; provider: string; base_url: string; api_key?: string; protocol?: string }) =>
    request<{ success: boolean; channel: unknown }>("/api/channels", {
      method: "POST",
      body: json(data),
    }),
  updateChannel: (
    channelId: string,
    data: Partial<{ name: string; provider: string; base_url: string; api_key: string; protocol: string }>
  ) =>
    request<{ success: boolean; channel: unknown }>(`/api/channels/${channelId}`, {
      method: "PUT",
      body: json(data),
    }),
  deleteChannel: (channelId: string) =>
    request<{ success: boolean }>(`/api/channels/${channelId}`, { method: "DELETE" }),
  fetchChannelModels: (channelId: string) =>
    request<{ success: boolean; models: string[] }>(`/api/channels/${channelId}/fetch-models`, {
      method: "POST",
    }),
  addChannelModels: (channelId: string, models: string[]) =>
    request<{ success: boolean; added: ChannelModelRef[] }>(
      `/api/channels/${channelId}/models`,
      { method: "POST", body: json({ models }) }
    ),
  removeChannelModel: (channelId: string, modelId: string) =>
    request<{ success: boolean }>(`/api/channels/${channelId}/models/${modelId}`, {
      method: "DELETE",
    }),
  setProjectModel: (category: ModelCategory, channelId: string, model: string) =>
    request<{ success: boolean; config: unknown }>(`/api/project-models/${category}`, {
      method: "PUT",
      body: json({ channel_id: channelId, model }),
    }),

  // 图传
  getMediaHost: () => request<{ success: boolean; config: MediaHostConfig }>("/api/media-host"),
  updateMediaHost: (data: Partial<MediaHostConfig>) =>
    request<{ success: boolean; config: MediaHostConfig }>("/api/media-host", {
      method: "PUT",
      body: json(data),
    }),
  testMediaHost: () =>
    request<MediaHostTestResult>("/api/media-host/test", { method: "POST" }),

  // 技能
  listSkills: (enabledOnly = false) =>
    request<{ success: boolean; skills: Skill[] }>(
      `/api/skills${enabledOnly ? "?enabled_only=true" : ""}`
    ),
  createSkill: (data: Partial<Skill>) =>
    request<{ success: boolean; skill: Skill }>("/api/skills", {
      method: "POST",
      body: json(data),
    }),
  updateSkill: (skillId: string, data: Partial<Skill>) =>
    request<{ success: boolean; skill: Skill }>(`/api/skills/${skillId}`, {
      method: "PUT",
      body: json(data),
    }),
  deleteSkill: (skillId: string) =>
    request<{ success: boolean }>(`/api/skills/${skillId}`, { method: "DELETE" }),
  toggleSkill: (skillId: string, enabled: boolean) =>
    request<{ success: boolean; skill: Skill }>(`/api/skills/${skillId}/toggle`, {
      method: "POST",
      body: json({ enabled }),
    }),
  importSkillFromUrl: (url: string) =>
    request<{ success: boolean; skill: Skill }>("/api/skills/import-url", {
      method: "POST",
      body: json({ url }),
    }),

  // 项目库（原视频库）
  getLibrary: (params: { type?: string; status?: string; q?: string; session_id?: string } = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => v && qs.set(k, v));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<LibraryResponse>(`/api/library${suffix}`);
  },
  deleteLibraryItems: (itemIds: string[]) =>
    request<{ success: boolean; deleted: string[]; failed: unknown[] }>("/api/library", {
      method: "DELETE",
      body: json({ item_ids: itemIds }),
    }),

  health: () => request<{ status: string; service: string; version: string }>("/api/health"),
};

export function wsUrl(path: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}
