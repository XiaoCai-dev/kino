/**
 * MaterialsPanel —— 当前会话的素材库：上传、预览、删除。
 */
import { useEffect, useRef, useState } from "react";
import { FileText, Image as ImageIcon, Trash2, Upload, Video, X } from "lucide-react";
import { api } from "@/lib/api";
import type { MaterialCategory, MaterialFile, SessionMaterialsResponse } from "@/types/api";

const CATEGORY_LABELS: Record<MaterialCategory, string> = {
  images: "图片",
  videos: "视频",
  text: "文本",
  other: "其他",
};

interface MaterialsPanelProps {
  sessionId: string;
  onClose: () => void;
}

export default function MaterialsPanel({ sessionId, onClose }: MaterialsPanelProps) {
  const [data, setData] = useState<SessionMaterialsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const reload = async () => {
    setLoading(true);
    try {
      const res = await api.listMaterials(sessionId);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    for (const file of Array.from(files)) {
      try {
        await api.uploadMaterial(sessionId, file);
      } catch (e) {
        console.error("素材上传失败", e);
      }
    }
    await reload();
  };

  const handleDelete = async (category: MaterialCategory, filename: string) => {
    try {
      await api.deleteMaterial(sessionId, category, filename);
      await reload();
    } catch (e) {
      console.error("素材删除失败", e);
    }
  };

  const renderThumb = (category: MaterialCategory, file: MaterialFile) => {
    const previewUrl = api.materialPreviewUrl(sessionId, category, file.name);
    return (
      <div className="kino-material-thumb" key={file.name} title={file.name}>
        {category === "images" && <img src={previewUrl} alt={file.name} loading="lazy" />}
        {category === "videos" && <video src={previewUrl} muted />}
        {(category === "text" || category === "other") && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "100%",
              color: "var(--text-tertiary)",
            }}
          >
            <FileText size={18} />
          </div>
        )}
        <button
          className="remove"
          onClick={(e) => {
            e.stopPropagation();
            handleDelete(category, file.name);
          }}
          title="删除"
        >
          <Trash2 size={11} />
        </button>
      </div>
    );
  };

  const categories: MaterialCategory[] = ["images", "videos", "text", "other"];

  return (
    <div className="kino-materials-panel">
      <div className="kino-materials-head">
        <span>
          <ImageIcon size={14} style={{ marginRight: 6, verticalAlign: -2 }} />
          素材库
        </span>
        <button className="kino-icon-btn" onClick={onClose} title="收起">
          <X size={15} />
        </button>
      </div>
      <div className="kino-materials-body">
        {loading && !data && <div className="kino-hint-text">加载中…</div>}
        {data &&
          categories.map((cat) => {
            const files = data.materials[cat] || [];
            if (files.length === 0) return null;
            return (
              <div className="kino-materials-group" key={cat}>
                <div className="kino-materials-group-title">
                  {CATEGORY_LABELS[cat]} · {files.length}
                </div>
                {cat === "images" || cat === "videos" ? (
                  <div className="kino-materials-grid">
                    {files.map((f) => renderThumb(cat, f))}
                  </div>
                ) : (
                  files.map((f) => (
                    <div className="kino-material-file" key={f.name}>
                      <FileText size={13} />
                      <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis" }}>
                        {f.name}
                      </span>
                      <button
                        className="kino-icon-btn"
                        style={{ width: 20, height: 20 }}
                        onClick={() => handleDelete(cat, f.name)}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            );
          })}
        {data && data.total === 0 && (
          <div className="kino-hint-text" style={{ textAlign: "center", padding: "30px 0" }}>
            <Video size={22} style={{ marginBottom: 8, opacity: 0.5 }} />
            <div>暂无素材，上传图片/视频/文本供 Kino 参考创作</div>
          </div>
        )}
      </div>
      <div className="kino-materials-upload">
        <input
          ref={fileInputRef}
          type="file"
          multiple
          style={{ display: "none" }}
          onChange={(e) => handleFiles(e.target.files)}
        />
        <div
          className="kino-upload-zone"
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            handleFiles(e.dataTransfer.files);
          }}
        >
          <Upload size={16} style={{ marginBottom: 4 }} />
          <div>点击或拖拽上传素材</div>
        </div>
      </div>
    </div>
  );
}
