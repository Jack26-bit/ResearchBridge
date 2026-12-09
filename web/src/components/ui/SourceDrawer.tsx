import { X } from "@phosphor-icons/react";
import * as Dialog from "@radix-ui/react-dialog";
import { motion } from "motion/react";
import type { Evidence } from "../../api/types";
import { Button } from "./Button";
import { ProvenanceMark } from "./ProvenanceMark";

function splitByExcerpt(passage: string, excerpt: string): [string, string, string] {
  if (!excerpt) {
    return [passage, "", ""];
  }
  const idx = passage.toLowerCase().indexOf(excerpt.toLowerCase());
  if (idx === -1) {
    return [passage, "", ""];
  }
  return [
    passage.slice(0, idx),
    passage.slice(idx, idx + excerpt.length),
    passage.slice(idx + excerpt.length),
  ];
}

export function SourceDrawer({
  open,
  onOpenChange,
  evidence,
  passageText,
  paperTitle,
  sourceUrl,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  evidence: Evidence | null;
  passageText?: string;
  paperTitle?: string;
  sourceUrl?: string | null;
}) {
  if (!evidence) {
    return null;
  }
  const fullText = passageText || evidence.excerpt;
  const [before, match, after] = splitByExcerpt(fullText, evidence.excerpt);

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="rb-drawer-overlay" />
        <Dialog.Content asChild>
          <motion.aside
            className="rb-drawer"
            initial={{ x: "100%", opacity: 0.6 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: "100%", opacity: 0.6 }}
            transition={{ duration: 0.26, ease: [0.2, 0, 0, 1] }}
            aria-label="Source passage"
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
              <div>
                <Dialog.Title style={{ margin: 0, fontFamily: "var(--font-reading)", fontSize: 20 }}>
                  {paperTitle ?? "Source passage"}
                </Dialog.Title>
                <Dialog.Description className="rb-small-caps muted" style={{ marginTop: 4 }}>
                  {evidence.section}
                  {evidence.page !== null && evidence.page !== undefined ? ` · Page ${evidence.page}` : ""}
                  {" · "}
                  <span className="rb-mono">{evidence.chunk_id.slice(0, 8)}</span>
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <Button variant="quiet" size="sm" aria-label="Close source drawer">
                  <X size={18} weight="light" aria-hidden="true" />
                </Button>
              </Dialog.Close>
            </div>

            <div style={{ marginTop: 12 }}>
              <ProvenanceMark provenance={evidence.provenance} />
            </div>

            <div className="rb-drawer__page">
              {match ? (
                <>
                  {before}
                  <mark className="rb-highlighter" style={{ position: "relative" }}>
                    {match}
                    <motion.svg
                      aria-hidden="true"
                      viewBox="0 0 100 6"
                      preserveAspectRatio="none"
                      style={{
                        position: "absolute",
                        left: 0,
                        bottom: -2,
                        width: "100%",
                        height: 5,
                        pointerEvents: "none",
                      }}
                    >
                      <motion.path
                        d="M0 3 Q 25 1, 50 3 T 100 3"
                        fill="none"
                        stroke="var(--brass)"
                        strokeWidth="2.5"
                        initial={{ pathLength: 0 }}
                        animate={{ pathLength: 1 }}
                        transition={{ duration: 0.55, ease: [0.2, 0, 0, 1] }}
                      />
                    </motion.svg>
                  </mark>
                  {after}
                </>
              ) : (
                <p style={{ margin: 0 }}>{fullText}</p>
              )}
            </div>

            {sourceUrl ? (
              <div style={{ marginTop: 16 }}>
                <a href={sourceUrl} target="_blank" rel="noreferrer noopener" className="rb-btn rb-btn--secondary rb-btn--sm">
                  Open original source
                </a>
              </div>
            ) : null}
          </motion.aside>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
