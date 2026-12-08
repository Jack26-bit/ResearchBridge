import * as Tooltip from "@radix-ui/react-tooltip";
import { motion } from "motion/react";
import type { Evidence, ExtractedField } from "../../api/types";
import { humanize } from "../../lib/format";
import { ReferenceNumeral } from "./Sidenote";

export interface MatrixRow {
  paperId: string;
  title: string;
  cells: Record<string, ExtractedField>;
}

export function ComparisonMatrix({
  aspects,
  rows,
  onSelectEvidence,
}: {
  aspects: string[];
  rows: MatrixRow[];
  onSelectEvidence?: (evidence: Evidence, paperTitle: string) => void;
}) {
  let refCounter = 0;

  return (
    <Tooltip.Provider delayDuration={200}>
      <div className="rb-table-wrap">
        <table className="rb-table">
          <thead>
            <tr>
              <th className="rb-table__sticky">Paper</th>
              {aspects.map((aspect) => (
                <th key={aspect}>{humanize(aspect)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <motion.tr
                key={row.paperId}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  duration: 0.22,
                  delay: Math.min(rowIndex * 0.03, 0.24),
                  ease: [0.2, 0, 0, 1],
                }}
              >
                <td className="rb-table__sticky">{row.title}</td>
                {aspects.map((aspect) => {
                  const cell = row.cells[aspect];
                  if (!cell || cell.status === "not_reported" || cell.value === null) {
                    return (
                      <td key={aspect}>
                        <Tooltip.Root>
                          <Tooltip.Trigger asChild>
                            <span className="rb-not-reported" tabIndex={0} aria-label="Not reported">
                              —
                            </span>
                          </Tooltip.Trigger>
                          <Tooltip.Portal>
                            <Tooltip.Content
                              sideOffset={4}
                              style={{
                                zIndex: 90,
                                background: "var(--surface-raised)",
                                border: "1px solid var(--rule-strong)",
                                padding: "6px 10px",
                                borderRadius: "var(--radius-sm)",
                                fontSize: 12,
                                color: "var(--ink)",
                                boxShadow: "var(--shadow-overlay)",
                              }}
                            >
                              Not reported in the indexed text
                            </Tooltip.Content>
                          </Tooltip.Portal>
                        </Tooltip.Root>
                      </td>
                    );
                  }
                  const firstEv = cell.evidence[0];
                  const num = firstEv ? ++refCounter : null;
                  const text =
                    typeof cell.value === "string"
                      ? cell.value
                      : JSON.stringify(cell.value);
                  return (
                    <td key={aspect}>
                      <span>{text}</span>
                      {firstEv && num !== null ? (
                        <ReferenceNumeral
                          index={num}
                          onSelect={() => onSelectEvidence?.(firstEv, row.title)}
                        />
                      ) : null}
                    </td>
                  );
                })}
              </motion.tr>
            ))}
          </tbody>
        </table>
      </div>
    </Tooltip.Provider>
  );
}
