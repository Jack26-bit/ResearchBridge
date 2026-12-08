import { MagnifyingGlass } from "@phosphor-icons/react";
import * as Dialog from "@radix-ui/react-dialog";
import { useEffect, useState } from "react";

export interface CommandItem {
  id: string;
  label: string;
  hint?: string;
  onSelect: () => void;
}

export function CommandBar({
  open,
  onOpenChange,
  items,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  items: CommandItem[];
}) {
  const [query, setQuery] = useState("");

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpenChange(!open);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onOpenChange]);

  const filtered = items.filter((item) =>
    item.label.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="rb-cmd-overlay" />
        <Dialog.Content className="rb-cmd-dialog" aria-label="Command palette">
          <Dialog.Title className="rb-skip-link">Command palette</Dialog.Title>
          <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 14px" }}>
            <MagnifyingGlass size={18} weight="light" aria-hidden="true" />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Jump to page, paper, or action…"
              style={{
                flex: 1,
                border: "none",
                outline: "none",
                background: "transparent",
                color: "var(--ink)",
                fontFamily: "var(--font-ui)",
                fontSize: 15,
              }}
            />
            <span className="rb-mono muted" style={{ fontSize: 11 }}>
              ESC
            </span>
          </div>
          <div className="rb-cmd-list">
            {filtered.length === 0 ? (
              <div className="muted" style={{ padding: "16px 14px", fontSize: 13 }}>
                No matching commands.
              </div>
            ) : (
              filtered.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="rb-cmd-item"
                  onClick={() => {
                    onOpenChange(false);
                    setQuery("");
                    item.onSelect();
                  }}
                >
                  <span>{item.label}</span>
                  {item.hint ? (
                    <span className="rb-mono muted" style={{ fontSize: 11 }}>
                      {item.hint}
                    </span>
                  ) : null}
                </button>
              ))
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
