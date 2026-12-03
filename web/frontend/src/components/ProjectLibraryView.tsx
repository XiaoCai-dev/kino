/**
 * ProjectLibraryView —— 原「视频库」，现改名为「项目」。
 * 按会话（项目）分组展示生成的图片/视频/音频内容，支持类型/状态/关键词筛选与删除。
 */
import { useEffect, useMemo, useState } from "react";
import { Film, Image as ImageIcon, Music, Search, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { LibraryItem, LibraryItemType, LibraryResponse } from "@/types/api";

const TYPE_LABELS: Record<LibraryItemType, string> = {
  video: "视频",
  image: "图片",
  audio: "音频",
};

function ItemIcon({ type }: { type: LibraryItemType }) {
  if (type === "video") return <Film size={13} />;
  if (type === "audio") return <Music size={13} />;
  return <ImageIcon size={13} />;
}

export default function ProjectLibraryView() {
  const [data, setData] = useState<LibraryResponse | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const reload = async () => {
    try {
      const res = await api.getLibrary({ type: typeFilter, status: statusFilter, q: query });
      setData(res);
    } catch {
      setData(null);
    }
  };

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typeFilter, statusFilter]);

  const onSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    reload();
  };

  const toggleSelect = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const deleteSelected = async () => {
    if (selected.size === 0) return;
    await api.deleteLibraryItems(Array.from(selected));
    setSelected(new Set());
    await reload();
  };

  const groups = useMemo(() => data?.groups ?? [], [data]);

  const renderThumb = (item: LibraryItem) => {
    const src = item.thumbnail || item.file_path;
    if (item.type === "image") {
      return <img className="thumb" src={src} alt={item.title} loading="lazy" />;
    }
    if (item.type === "video") {
      return <video className="thumb" src={item.file_path} muted preload="metadata" />;
    }
    return (
      <div
        className="thumb"
        style={{ display: "flex", alignItems: "center", justifyContent: "center" }}
      >
        <Music size={28} color="var(--text-tertiary)" />
      </div>
    );
  };

  return (
    <div className="kino-view">
      <div className="kino-view-header">
        <div className="kino-view-title">项目</div>
        {selected.size > 0 && (
          <button className="kino-btn kino-btn-danger" onClick={deleteSelected}>
            <Trash2 size={14} />
            删除所选（{selected.size}）
          </button>
        )}
      </div>

      <div className="kino-filter-row">
        <select
          className="kino-select"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
        >
          <option value="">全部类型</option>
          <option value="video">视频</option>
          <option value="image">图片</option>
          <option value="audio">音频</option>
        </select>
        <select
          className="kino-select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="generating">生成中</option>
          <option value="completed">已完成</option>
          <option value="failed">失败</option>
        </select>
        <form onSubmit={onSearchSubmit} style={{ display: "flex", gap: 6, flex: 1 }}>
          <input
            className="kino-input"
            style={{ flex: 1 }}
            placeholder="搜索标题或项目名"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="kino-btn" type="submit">
            <Search size={14} />
          </button>
        </form>
      </div>

      {groups.length === 0 && (
        <div className="kino-empty-state">
          <Film size={30} />
          <div>暂无生成内容，去对话里创作一个视频吧</div>
        </div>
      )}

      {groups.map((group) => (
        <div className="kino-project-group" key={group.session_id}>
          <div className="kino-project-group-title">
            {group.session_title || "未分组"} · {group.items.length}
          </div>
          <div className="kino-project-grid">
            {group.items.map((item) => (
              <div
                className="kino-project-card"
                key={item.id}
                onClick={() => toggleSelect(item.id)}
                style={{
                  outline: selected.has(item.id) ? "2px solid var(--accent)" : "none",
                }}
              >
                <span className="kino-badge">
                  <ItemIcon type={item.type} /> {TYPE_LABELS[item.type]}
                </span>
                {renderThumb(item)}
                <div className="meta">
                  <div className="title">{item.title}</div>
                  <div className="sub">
                    {item.status === "completed"
                      ? "已完成"
                      : item.status === "generating"
                      ? "生成中"
                      : "失败"}
                    {item.model ? ` · ${item.model}` : ""}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
