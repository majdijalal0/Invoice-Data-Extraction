import { useEffect, useState } from "react";

import {
  DEFAULT_LOCALE,
  LOCALE_STORAGE_KEY,
  dictionaries,
  isLocale,
  type Dictionary,
  type Locale,
} from "../i18n";

function readStoredLocale(): Locale {
  if (typeof window === "undefined") {
    return DEFAULT_LOCALE;
  }

  try {
    const stored = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    return isLocale(stored) ? stored : DEFAULT_LOCALE;
  } catch {
    return DEFAULT_LOCALE;
  }
}

export interface LocaleController {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: Dictionary;
}

export function useLocale(): LocaleController {
  const [locale, setLocaleState] = useState<Locale>(readStoredLocale);

  const setLocale = (next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem(LOCALE_STORAGE_KEY, next);
    } catch {
      // Storage can be unavailable; the in-memory locale still works.
    }
  };

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = dictionaries[locale].app.name;
  }, [locale]);

  return {
    locale,
    setLocale,
    t: dictionaries[locale],
  };
}
