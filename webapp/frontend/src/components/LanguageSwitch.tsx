import type { Locale } from "../i18n";

interface LanguageSwitchProps {
  locale: Locale;
  onChange: (locale: Locale) => void;
  label: string;
  labels: Record<Locale, string>;
  names: Record<Locale, string>;
}

const LOCALES: Locale[] = ["fr", "en"];

export function LanguageSwitch({
  locale,
  onChange,
  label,
  labels,
  names,
}: LanguageSwitchProps) {
  return (
    <div
      role="group"
      aria-label={label}
      className="inline-flex items-center gap-0.5 rounded-sm border border-rule bg-paper p-0.5"
    >
      {LOCALES.map((value) => {
        const active = value === locale;

        return (
          <button
            key={value}
            type="button"
            onClick={() => onChange(value)}
            aria-pressed={active}
            aria-label={names[value]}
            className={[
              "min-h-7 rounded-sm px-2.5 text-[11px] font-medium uppercase tracking-[0.12em]",
              "transition-colors duration-[var(--transition-fast)]",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
              active
                ? "bg-ink text-paper-raised"
                : "text-ink-muted hover:bg-paper-sunken hover:text-ink",
            ].join(" ")}
          >
            {labels[value]}
          </button>
        );
      })}
    </div>
  );
}
