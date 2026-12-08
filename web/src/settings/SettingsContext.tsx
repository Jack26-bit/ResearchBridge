import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  clearStoredToken,
  getStoredConfig,
  saveConfig,
  type ApiConfig,
} from "../api/client";

export type ThemeMode = "light" | "dark" | "system";

const THEME_KEY = "researchbridge.theme";
const MOTION_KEY = "researchbridge.reducedMotion";

function readTheme(): ThemeMode {
  try {
    const raw = window.localStorage.getItem(THEME_KEY);
    if (raw === "light" || raw === "dark" || raw === "system") {
      return raw;
    }
  } catch {
    // ignore storage errors
  }
  return "light";
}

function readReducedMotion(): boolean {
  try {
    return window.localStorage.getItem(MOTION_KEY) === "true";
  } catch {
    return false;
  }
}

interface SettingsContextValue {
  token: string;
  baseUrl: string;
  hasToken: boolean;
  theme: ThemeMode;
  reducedMotion: boolean;
  update: (values: { token?: string; baseUrl?: string }) => void;
  setTheme: (theme: ThemeMode) => void;
  setReducedMotion: (reduced: boolean) => void;
  clearToken: () => void;
}

const SettingsContext = createContext<SettingsContextValue | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<ApiConfig>(() => getStoredConfig());
  const [theme, setThemeState] = useState<ThemeMode>(() => readTheme());
  const [reducedMotion, setReducedMotionState] = useState<boolean>(() => readReducedMotion());

  useEffect(() => {
    if (theme === "system") {
      delete document.documentElement.dataset.theme;
    } else {
      document.documentElement.dataset.theme = theme;
    }
    try {
      window.localStorage.setItem(THEME_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.reducedMotion = reducedMotion ? "true" : "false";
    try {
      window.localStorage.setItem(MOTION_KEY, String(reducedMotion));
    } catch {
      // ignore
    }
  }, [reducedMotion]);

  const update = useCallback((values: { token?: string; baseUrl?: string }) => {
    saveConfig(values);
    setConfig((current) => ({
      token: values.token !== undefined ? values.token : current.token,
      baseUrl:
        values.baseUrl !== undefined
          ? values.baseUrl.replace(/\/+$/, "")
          : current.baseUrl,
    }));
  }, []);

  const clearToken = useCallback(() => {
    clearStoredToken();
    setConfig((current) => ({ ...current, token: "" }));
  }, []);

  const value = useMemo<SettingsContextValue>(
    () => ({
      token: config.token,
      baseUrl: config.baseUrl,
      hasToken: Boolean(config.token),
      theme,
      reducedMotion,
      update,
      setTheme: setThemeState,
      setReducedMotion: setReducedMotionState,
      clearToken,
    }),
    [config, theme, reducedMotion, update, clearToken],
  );

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): SettingsContextValue {
  const context = useContext(SettingsContext);
  if (context === null) {
    throw new Error("useSettings must be used inside SettingsProvider");
  }
  return context;
}
