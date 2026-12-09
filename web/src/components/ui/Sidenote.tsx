import { X } from "@phosphor-icons/react";
import * as Dialog from "@radix-ui/react-dialog";
import type { Evidence } from "../../api/types";
import { Button } from "./Button";

export function ReferenceNumeral({
  index,
  active,
  onHover,
  onSelect,
  label,
}: {
  index: number;
  active?: boolean;
  onHover?: (index: number | null) => void;
  onSelect?: (index: number) => void;
  label?: string;
}) {
  return (
    <button
      type="button"
      className="rb-ref-numeral"
      data-active={active ? "true" : "false"}
      aria-label={label ?? `Evidence reference ${index}`}
      onMouseEnter={() => onHover?.(index)}
      onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(index)}
      onBlur={() => onHover?.(null)}
      onClick={() => onSelect?.(index)}
    >
      {index}
    </button>
  );
}

export function Sidenote({
  index,
  evidence,
  active,
  onHover,
  onViewInPaper,
}: {
  index: number;
  evidence: Evidence;
  active?: boolean;
  onHover?: (index: number | null) => void;
  onViewInPaper?: (evidence: Evidence) => void;
}) {
  const pageLabel =
    evidence.page !== null && evidence.page !== undefined ? ` · p. ${evidence.page}` : "";
  return (
    <aside
      className="rb-sidenote"
      data-active={active ? "true" : "false"}
      aria-label={`Sidenote ${index}`}
      onMouseEnter={() => onHover?.(index)}
      onMouseLeave={() => onHover?.(null)}
    >
      <div>
        <span className="rb-sidenote__num">[{index}]</span>
        <span className="rb-sidenote__loc">
          {evidence.section}
          {pageLabel}
        </span>
      </div>
      <p className="rb-sidenote__excerpt">“{evidence.excerpt}”</p>
      {onViewInPaper ? (
        <button
          type="button"
          className="rb-sidenote__action"
          onClick={() => onViewInPaper(evidence)}
        >
          View in paper
        </button>
      ) : null}
    </aside>
  );
}

export function SidenoteSheet({
  open,
  onOpenChange,
  index,
  evidence,
  onViewInPaper,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  index: number | null;
  evidence: Evidence | null;
  onViewInPaper?: (evidence: Evidence) => void;
}) {
  if (!evidence || index === null) {
    return null;
  }
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="rb-cmd-overlay" />
        <Dialog.Content
          style={{
            position: "fixed",
            left: 0,
            right: 0,
            bottom: 0,
            zIndex: 85,
            background: "var(--surface-raised)",
            borderTop: "1px solid var(--rule-strong)",
            padding: "20px",
            boxShadow: "var(--shadow-overlay)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <Dialog.Title className="rb-small-caps" style={{ margin: 0 }}>
              Reference [{index}] · {evidence.section}
              {evidence.page ? ` · p. ${evidence.page}` : ""}
            </Dialog.Title>
            <Dialog.Close asChild>
              <Button variant="quiet" size="sm" aria-label="Close evidence">
                <X size={16} weight="light" aria-hidden="true" />
              </Button>
            </Dialog.Close>
          </div>
          <p className="rb-sidenote__excerpt" style={{ fontSize: 16, margin: "12px 0" }}>
            “{evidence.excerpt}”
          </p>
          {onViewInPaper ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                onOpenChange(false);
                onViewInPaper(evidence);
              }}
            >
              View in paper
            </Button>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
