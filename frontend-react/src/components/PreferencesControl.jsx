import { useEffect, useId, useRef, useState } from "react";

const languageLabels = {
  vi: { short: "VI", name: "Tiếng Việt" },
  en: { short: "EN", name: "English" },
};

function GlobeIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18" />
    </svg>
  );
}

function ThemeIcon({ theme }) {
  return theme === "dark" ? (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M20 15.2A8.6 8.6 0 0 1 8.8 4 8.7 8.7 0 1 0 20 15.2Z" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

export default function PreferencesControl({ language, setLanguage, theme, toggleTheme }) {
  const [languageOpen, setLanguageOpen] = useState(false);
  const pickerRef = useRef(null);
  const triggerRef = useRef(null);
  const menuRef = useRef(null);
  const pickerId = useId();
  const isEnglish = language === "en";
  const themeLabel = theme === "dark"
    ? (isEnglish ? "Switch to light mode" : "Chuyển sang chế độ sáng")
    : (isEnglish ? "Switch to dark mode" : "Chuyển sang chế độ tối");

  useEffect(() => {
    if (!languageOpen) return;
    menuRef.current?.querySelector('[aria-selected="true"]')?.focus();
    const closeOutside = (event) => {
      if (!pickerRef.current?.contains(event.target)) setLanguageOpen(false);
    };
    const closeOnEscape = (event) => {
      if (event.key === "Escape") {
        setLanguageOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [languageOpen]);

  function moveOption(event) {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const options = Array.from(menuRef.current.querySelectorAll('[role="option"]'));
    const current = options.indexOf(document.activeElement);
    const next = event.key === "Home" ? 0 : event.key === "End" ? options.length - 1
      : (current + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
    options[next]?.focus();
  }

  return (
    <div className="preference-controls" aria-label={isEnglish ? "Display preferences" : "Tùy chọn hiển thị"}>
      <div className="language-picker" ref={pickerRef} onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setLanguageOpen(false);
      }}>
      <button className="language-control" type="button" ref={triggerRef}
        id={`${pickerId}-trigger`} aria-haspopup="listbox" aria-expanded={languageOpen}
        aria-controls={languageOpen ? `${pickerId}-options` : undefined}
        aria-label={isEnglish ? "Choose language" : "Chọn ngôn ngữ"}
        onClick={() => setLanguageOpen((open) => !open)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setLanguageOpen(true);
          }
        }}>
        <GlobeIcon />
        <span className="language-current">{languageLabels[language]?.short || "VI"}</span>
        <svg className="language-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="m8 10 4 4 4-4" /></svg>
      </button>
      {languageOpen && (
        <div className="language-menu" id={`${pickerId}-options`} role="listbox"
          aria-labelledby={`${pickerId}-trigger`} ref={menuRef} onKeyDown={moveOption}>
          {Object.entries(languageLabels).map(([value, item]) => (
            <button key={value} type="button" role="option" aria-selected={value === language}
              lang={value} onClick={() => {
                setLanguage(value);
                setLanguageOpen(false);
                triggerRef.current?.focus();
              }}>
              <span>{item.name}</span><span className="language-option-check" aria-hidden="true">{value === language ? "✓" : ""}</span>
            </button>
          ))}
        </div>
      )}
      </div>

      <button className="theme-control" type="button" onClick={toggleTheme} aria-label={themeLabel} title={themeLabel}>
        <span className="theme-control-track"><span className="theme-control-thumb"><ThemeIcon theme={theme} /></span></span>
        <span>{theme === "dark" ? (isEnglish ? "Dark" : "Tối") : (isEnglish ? "Light" : "Sáng")}</span>
      </button>
    </div>
  );
}
