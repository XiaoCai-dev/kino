import { useTheme } from "@/theme/ThemeProvider";

export default function AppearancePane() {
  const { themeMode, setThemeMode, lang, setLang } = useTheme();

  return (
    <div>
      <div className="kino-section-title">主题</div>
      <div className="kino-radio-row">
        {(["light", "dark", "system"] as const).map((mode) => (
          <div
            key={mode}
            className={`kino-radio-pill ${themeMode === mode ? "active" : ""}`}
            onClick={() => setThemeMode(mode)}
          >
            {mode === "light" ? "浅色" : mode === "dark" ? "深色" : "跟随系统"}
          </div>
        ))}
      </div>

      <div className="kino-section-title">语言</div>
      <div className="kino-radio-row">
        {(["zh", "en"] as const).map((l) => (
          <div
            key={l}
            className={`kino-radio-pill ${lang === l ? "active" : ""}`}
            onClick={() => setLang(l)}
          >
            {l === "zh" ? "简体中文" : "English"}
          </div>
        ))}
      </div>
      <div className="kino-hint-text">
        外观与语言设置保存在本地浏览器（localStorage: themeMode / lang），切换后立即生效。
      </div>
    </div>
  );
}
