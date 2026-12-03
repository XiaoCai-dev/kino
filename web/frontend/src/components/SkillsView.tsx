/**
 * SkillsView —— 技能库视图：技能卡片列表 + 新建/编辑技能表单。
 */
import { useEffect, useState } from "react";
import { Lock, Plus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Skill, SkillInputDef } from "@/types/api";

interface EditState {
  id?: string;
  title: string;
  name: string;
  description: string;
  prompt: string;
  tools: string;
  inputs: SkillInputDef[];
}

function emptyEdit(): EditState {
  return { title: "", name: "", description: "", prompt: "", tools: "", inputs: [] };
}

export default function SkillsView() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [editing, setEditing] = useState<EditState | null>(null);
  const [saving, setSaving] = useState(false);

  const reload = async () => {
    try {
      const res = await api.listSkills();
      setSkills(res.skills);
    } catch {
      setSkills([]);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  const toggle = async (skill: Skill) => {
    await api.toggleSkill(skill.id, !skill.enabled);
    await reload();
  };

  const remove = async (skill: Skill) => {
    if (skill.builtin) return;
    if (!confirm(`删除技能「${skill.title}」？`)) return;
    try {
      await api.deleteSkill(skill.id);
      await reload();
    } catch (e) {
      alert((e as Error).message);
    }
  };

  const openEdit = (skill?: Skill) => {
    if (skill) {
      setEditing({
        id: skill.id,
        title: skill.title,
        name: skill.name,
        description: skill.description,
        prompt: skill.prompt,
        tools: (skill.tools || []).join(", "),
        inputs: skill.inputs || [],
      });
    } else {
      setEditing(emptyEdit());
    }
  };

  const addInputField = () => {
    if (!editing) return;
    setEditing({
      ...editing,
      inputs: [...editing.inputs, { name: "", description: "", required: true }],
    });
  };

  const save = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      const payload = {
        title: editing.title,
        name: editing.name || editing.title,
        description: editing.description,
        prompt: editing.prompt,
        tools: editing.tools
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        inputs: editing.inputs.filter((i) => i.name),
      };
      if (editing.id) {
        await api.updateSkill(editing.id, payload);
      } else {
        await api.createSkill(payload);
      }
      setEditing(null);
      await reload();
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="kino-view">
      <div className="kino-view-header">
        <div className="kino-view-title">技能</div>
        <button className="kino-btn kino-btn-primary" onClick={() => openEdit()}>
          <Plus size={14} />
          新建技能
        </button>
      </div>

      <div className="kino-skill-grid">
        {skills.map((skill) => (
          <div className="kino-skill-card" key={skill.id}>
            <div className="head">
              <span className="title">{skill.title}</span>
              <button
                className={`kino-switch ${skill.enabled ? "on" : ""}`}
                onClick={() => toggle(skill)}
                aria-label="启用/禁用"
              >
                <span className="knob" />
              </button>
            </div>
            <div className="desc">{skill.description}</div>
            <div className="tags">
              {skill.builtin && (
                <span className="kino-tag">
                  <Lock size={10} style={{ marginRight: 2, verticalAlign: -1 }} />
                  内置
                </span>
              )}
              {(skill.tools || []).slice(0, 3).map((t) => (
                <span className="kino-tag" key={t}>
                  {t}
                </span>
              ))}
            </div>
            <div className="kino-inline-actions" style={{ marginTop: 6 }}>
              <button className="kino-btn" onClick={() => openEdit(skill)}>
                {skill.builtin ? "查看" : "编辑"}
              </button>
              {!skill.builtin && (
                <button className="kino-btn kino-btn-danger" onClick={() => remove(skill)}>
                  <Trash2 size={13} />
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {editing && (
        <div className="kino-modal-overlay" onClick={() => setEditing(null)}>
          <div
            className="kino-modal"
            style={{ width: 560, flexDirection: "column" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="kino-modal-content-head">
              <span>{editing.id ? "编辑技能" : "新建技能"}</span>
              <button className="kino-icon-btn" onClick={() => setEditing(null)}>
                <X size={16} />
              </button>
            </div>
            <div className="kino-modal-content-body">
              <div className="kino-form-group">
                <label className="kino-form-label">技能名称</label>
                <input
                  className="kino-input"
                  value={editing.title}
                  onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                  disabled={!!editing.id}
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">描述</label>
                <input
                  className="kino-input"
                  value={editing.description}
                  onChange={(e) => setEditing({ ...editing, description: e.target.value })}
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">Prompt 模板（用 {"{参数名}"} 占位）</label>
                <textarea
                  className="kino-input"
                  style={{ width: "100%", minHeight: 120, fontFamily: "var(--font-mono)" }}
                  value={editing.prompt}
                  onChange={(e) => setEditing({ ...editing, prompt: e.target.value })}
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">建议使用的工具（逗号分隔）</label>
                <input
                  className="kino-input"
                  value={editing.tools}
                  onChange={(e) => setEditing({ ...editing, tools: e.target.value })}
                />
              </div>
              <div className="kino-form-group">
                <label className="kino-form-label">输入参数</label>
                {editing.inputs.map((inp, idx) => (
                  <div key={idx} style={{ display: "flex", gap: 6, marginBottom: 6 }}>
                    <input
                      className="kino-input"
                      style={{ flex: 1 }}
                      placeholder="参数名"
                      value={inp.name}
                      onChange={(e) => {
                        const inputs = [...editing.inputs];
                        inputs[idx] = { ...inp, name: e.target.value };
                        setEditing({ ...editing, inputs });
                      }}
                    />
                    <input
                      className="kino-input"
                      style={{ flex: 2 }}
                      placeholder="说明"
                      value={inp.description}
                      onChange={(e) => {
                        const inputs = [...editing.inputs];
                        inputs[idx] = { ...inp, description: e.target.value };
                        setEditing({ ...editing, inputs });
                      }}
                    />
                  </div>
                ))}
                <button className="kino-btn" onClick={addInputField}>
                  <Plus size={13} />
                  添加参数
                </button>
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
              <button className="kino-btn" onClick={() => setEditing(null)}>
                取消
              </button>
              <button className="kino-btn kino-btn-primary" onClick={save} disabled={saving}>
                保存
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
