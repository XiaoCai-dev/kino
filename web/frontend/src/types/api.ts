/**
 * Kino 后端 REST / WebSocket 接口类型定义。
 *
 * 字段与路径均对照 web/app.py、web/chat_manager.py、core/config_manager.py、
 * core/media_host.py、core/skill_manager.py、core/library_manager.py 的实际实现整理，
 * 不是凭空臆造。如后端字段变化，优先改这里，前端其余代码通过类型联动发现问题。
 */

// ==================== 聊天会话 ====================

export interface ChatSessionSummary {
  id: string;
  title: string;
  messages_count: number;
  materials_count: number;
}

/** 历史消息（后端 OpenAI-ish 消息格式，不含 system） */
export interface ChatHistoryMessage {
  role: "user" | "assistant" | "tool";
  content: string | ChatMultimodalPart[] | null;
  tool_calls?: Array<{
    id: string;
    type: "function";
    function: { name: string; arguments: string };
  }>;
  tool_call_id?: string;
}

export interface ChatMultimodalPart {
  type: "text" | "image_url";
  text?: string;
  image_url?: { url: string };
}

export interface ChatSessionDetail {
  id: string;
  title: string;
  messages: ChatHistoryMessage[];
  materials_count: number;
}

// ==================== WebSocket 消息协议（/ws/chat/{session_id}） ====================

export type ServerEvent =
  | { type: "token"; content: string }
  | { type: "tool_call"; name: string; arguments: Record<string, unknown> }
  | {
      type: "tool_result";
      name: string;
      success: boolean;
      data?: { success?: boolean; error?: string };
    }
  | { type: "media"; items: MediaItem[] }
  | { type: "done"; content: string }
  | { type: "error"; message: string }
  | { type: "user_echo"; content: string }
  | { type: "info"; message: string }
  | { type: "task_status"; task: TaskRecord }
  | {
      type: "replay";
      running: boolean;
      content: string;
      tool_events: ReplayToolEvent[];
      media_items: MediaItem[];
      task: TaskRecord | null;
    };

export interface ReplayToolEvent {
  name: string;
  arguments: Record<string, unknown>;
  success: boolean | null;
  error?: string;
}

export interface MediaItem {
  type: "image" | "video" | "audio";
  url: string;
}

export type ClientMessage =
  | { content: string }
  | { type: "stop" }
  | { type: "sync" };

// ==================== 任务系统 ====================

export type TaskStatus =
  | "pending"
  | "running"
  | "generating"
  | "composing"
  | "completed"
  | "failed";

export interface TaskRecord {
  id: string;
  session_id: string;
  title: string;
  request: string;
  status: TaskStatus;
  error?: string;
  result?: string;
  assets?: Array<{ type: string; url: string; tool: string }>;
  created_at?: string;
  updated_at?: string;
}

// ==================== 素材 ====================

export type MaterialCategory = "images" | "videos" | "text" | "other";

export interface MaterialFile {
  name: string;
  size: number;
  path: string;
  category?: MaterialCategory;
}

export interface SessionMaterialsResponse {
  success: boolean;
  session_id: string;
  materials: Record<MaterialCategory, MaterialFile[]>;
  total: number;
}

export interface UploadMaterialResponse {
  success: boolean;
  filename: string;
  category: MaterialCategory;
  path: string;
  url: string;
  public_url: string;
  size: number;
  session_id: string;
}

// ==================== 模型 / 渠道 / 设置 ====================

export const MODEL_CATEGORIES = ["llm", "image", "video", "tts"] as const;
export type ModelCategory = (typeof MODEL_CATEGORIES)[number];

export interface ModelConfigItem {
  id: string;
  name: string;
  provider: string;
  channel_id?: string;
  channel_name?: string;
  api_key?: string;
  api_key_masked?: boolean;
  base_url?: string;
  model?: string;
  [key: string]: unknown;
}

export interface ModelCategoryData {
  active_id: string | null;
  configs: ModelConfigItem[];
}

export type AllModelsResponse = Record<ModelCategory, ModelCategoryData>;

export interface ChannelModelRef {
  id: string;
  model: string;
  added_at: string;
}

export interface Channel {
  id: string;
  name: string;
  provider: string;
  provider_label: string;
  protocol: string;
  protocol_label: string;
  base_url: string;
  api_key: string;
  has_key: boolean;
  models: ChannelModelRef[];
  created_at: string;
}

export interface ProviderCatalogEntry {
  id: string;
  label: string;
  group: string;
  protocol: string;
  base_url: string;
  categories: ModelCategory[];
  category_names: string[];
  hint: string;
}

export interface ProviderCatalog {
  groups: Array<{ key: string; label: string }>;
  providers: ProviderCatalogEntry[];
  protocols: Array<{ value: string; label: string }>;
  legacy_map: Record<string, string>;
}

export interface SettingsResponse {
  channels: Channel[];
  categories: Record<ModelCategory, ModelCategoryData>;
  labels: Record<ModelCategory, string>;
  provider_catalog: ProviderCatalog;
}

// ==================== 图传 / 媒体托管 ====================

export type MediaHostProvider = "s3" | "local";

export interface MediaHostConfig {
  enabled: boolean;
  provider: MediaHostProvider;
  endpoint: string;
  region: string;
  bucket: string;
  access_key: string;
  secret_key: string;
  public_base_url: string;
  path_prefix: string;
  path_style: boolean;
  url_ttl: number;
  max_upload_mb: number;
  has_secret: boolean;
  has_access_key: boolean;
  ready: boolean;
  missing: string[];
  providers: MediaHostProvider[];
  last_test?: Record<string, unknown>;
}

export interface MediaHostTestStep {
  name: string;
  ok: boolean;
  detail: string;
}

export interface MediaHostTestResult {
  success: boolean;
  ok: boolean;
  steps: MediaHostTestStep[];
}

// ==================== 技能 ====================

export interface SkillInputDef {
  name: string;
  description: string;
  required: boolean;
}

export interface SkillOutputDef {
  name: string;
  description: string;
}

export interface Skill {
  id: string;
  name: string;
  title: string;
  description: string;
  builtin: boolean;
  source?: string;
  enabled: boolean;
  inputs: SkillInputDef[];
  outputs: SkillOutputDef[];
  prompt: string;
  tools: string[];
  created_at: string;
  updated_at: string;
}

// ==================== 项目库（原“视频库”） ====================

export type LibraryItemType = "video" | "image" | "audio";
export type LibraryItemStatus = "generating" | "completed" | "failed";

export interface LibraryChainStep {
  step: string;
  label?: string;
  [key: string]: unknown;
}

export interface LibraryItem {
  id: string;
  session_id: string;
  session_title: string;
  title: string;
  type: LibraryItemType;
  file_path: string;
  thumbnail: string;
  status: LibraryItemStatus;
  created_at: string;
  model?: string;
  generation_params?: Record<string, unknown>;
  generation_chain?: LibraryChainStep[];
}

export interface LibraryGroup {
  session_id: string;
  session_title: string;
  items: LibraryItem[];
}

export interface LibraryResponse {
  items: LibraryItem[];
  groups: LibraryGroup[];
  total: number;
}
