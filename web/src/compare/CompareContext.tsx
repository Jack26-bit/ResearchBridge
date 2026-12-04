import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export interface CompareSelection {
  paper_id: string;
  title: string;
  year?: number | null;
}

export type CompareToggleResult = "added" | "removed" | "full";

interface CompareContextValue {
  items: CompareSelection[];
  max: number;
  has: (paperId: string) => boolean;
  add: (item: CompareSelection) => CompareToggleResult;
  remove: (paperId: string) => void;
  toggle: (item: CompareSelection) => CompareToggleResult;
  clear: () => void;
}

const STORAGE_KEY = "researchbridge.compare";
const MAX_COMPARE = 6;

const CompareContext = createContext<CompareContextValue | null>(null);

function loadSelection(): CompareSelection[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .filter(
        (item): item is CompareSelection =>
          item !== null &&
          typeof item === "object" &&
          typeof (item as CompareSelection).paper_id === "string" &&
          typeof (item as CompareSelection).title === "string",
      )
      .slice(0, MAX_COMPARE);
  } catch {
    return [];
  }
}

export function CompareProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CompareSelection[]>(loadSelection);

  useEffect(() => {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      // Storage can be unavailable in private windows; the in-memory tray still works.
    }
  }, [items]);

  const has = useCallback(
    (paperId: string) => items.some((item) => item.paper_id === paperId),
    [items],
  );

  const add = useCallback(
    (item: CompareSelection): CompareToggleResult => {
      if (items.some((current) => current.paper_id === item.paper_id)) {
        return "added";
      }
      if (items.length >= MAX_COMPARE) {
        return "full";
      }
      setItems([...items, item]);
      return "added";
    },
    [items],
  );

  const remove = useCallback((paperId: string) => {
    setItems((current) => current.filter((item) => item.paper_id !== paperId));
  }, []);

  const toggle = useCallback(
    (item: CompareSelection): CompareToggleResult => {
      if (items.some((current) => current.paper_id === item.paper_id)) {
        setItems(items.filter((current) => current.paper_id !== item.paper_id));
        return "removed";
      }
      if (items.length >= MAX_COMPARE) {
        return "full";
      }
      setItems([...items, item]);
      return "added";
    },
    [items],
  );

  const clear = useCallback(() => setItems([]), []);

  const value = useMemo<CompareContextValue>(
    () => ({
      items,
      max: MAX_COMPARE,
      has,
      add,
      remove,
      toggle,
      clear,
    }),
    [items, has, add, remove, toggle, clear],
  );

  return <CompareContext.Provider value={value}>{children}</CompareContext.Provider>;
}

export function useCompare(): CompareContextValue {
  const context = useContext(CompareContext);
  if (context === null) {
    throw new Error("useCompare must be used inside CompareProvider");
  }
  return context;
}
