import {
  createContext,
  useCallback,
  useContext,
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

interface SettingsContextValue {
  token: string;
  baseUrl: string;
  hasToken: boolean;
  update: (values: { token?: string; baseUrl?: string }) => void;
  clearToken: () => void;
}

const SettingsContext = createContext<SettingsContextValue | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<ApiConfig>(() => getStoredConfig());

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
      update,
      clearToken,
    }),
    [config, update, clearToken],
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
