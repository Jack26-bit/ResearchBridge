import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getLibrary } from "../api/client";
import { Button } from "../components/ui/Button";
import { ProvenanceMark } from "../components/ui/ProvenanceMark";
import { ReferenceNumeral } from "../components/ui/Sidenote";
import { useSettings } from "../settings/SettingsContext";

const FALLBACK_TITLE = "Attention Is All You Need";
const FALLBACK_CALL = "arXiv:1706.03762";
const FALLBACK_ABSTRACT =
  "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks that include an encoder and a decoder. We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence and convolutions entirely. On the WMT 2014 English-to-German translation task, the big Transformer model establishes a new single-model state-of-the-art BLEU score of 28.4.";

const TRANSCRIPT_EXCERPT = `> opencode mcp list
✓ researchbridge  connected

{"search":{"status":"ok","results":2,"warnings":["SOURCE_UNAVAILABLE"]},
 "summary":{"status":"ok","fields":6,"found":6},
 "scope":{"status":"ok","items":1},
 "suggest_improvements":{"status":"ok","count":1},
 "compare":{"status":"ok","papers":2,"cells":4}}`;

export function LandingPage() {
  const { hasToken, reducedMotion } = useSettings();
  const [paperTitle, setPaperTitle] = useState(FALLBACK_TITLE);
  const [callNumber, setCallNumber] = useState(FALLBACK_CALL);
  const [abstractText, setAbstractText] = useState(FALLBACK_ABSTRACT);
  const [activeRef, setActiveRef] = useState<number | null>(null);

  useEffect(() => {
    if (!hasToken) {
      return;
    }
    const controller = new AbortController();
    getLibrary(controller.signal)
      .then(({ envelope }) => {
        const first = envelope.data?.items.find((item) => item.paper.abstract)?.paper;
        if (first && first.abstract) {
          setPaperTitle(first.title);
          setCallNumber(
            first.arxiv_id
              ? `arXiv:${first.arxiv_id}`
              : first.doi
                ? `doi:${first.doi}`
                : first.id.slice(0, 8),
          );
          setAbstractText(first.abstract);
        }
      })
      .catch(() => {
        // Keep seeded fallback abstract when API is unreachable
      });
    return () => controller.abort();
  }, [hasToken]);

  const sentences = abstractText
    .split(/(?<=\.)\s+/)
    .filter((s) => s.trim().length > 0)
    .slice(0, 3);
  const restText = abstractText
    .split(/(?<=\.)\s+/)
    .slice(3)
    .join(" ");

  const immediate = reducedMotion;

  return (
    <div className="rb-stack rb-stack--lg" style={{ gap: 56 }}>
      {/* Hero */}
      <section style={{ paddingTop: 12, maxWidth: "74ch" }}>
        <div className="rb-small-caps muted" style={{ marginBottom: 10 }}>
          MCP Research Intelligence
        </div>
        <h1 className="rb-display">
          Scientific reading with every claim footnoted to its passage.
        </h1>
        <p className="rb-reading muted" style={{ marginTop: 16, marginBottom: 24 }}>
          ResearchBridge gives AI coding agents and researchers one shared library over REST and
          MCP, separating what authors published from what the model suggested.
        </p>
        <div className="rb-row">
          <Link to="/library" className="rb-btn rb-btn--primary">
            Open the library
          </Link>
          <Link to="/connect" className="rb-btn rb-btn--secondary">
            Connect your agent
          </Link>
        </div>
      </section>

      {/* Signature Evidence-Trail Hero */}
      <section
        aria-label="Evidence trail demonstration"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: 24,
          padding: 28,
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
        }}
      >
        <div>
          <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <span className="rb-small-caps muted">Excerpted Page · {paperTitle}</span>
            <span className="rb-mono muted" style={{ fontSize: 12 }}>
              {callNumber}
            </span>
          </div>
          <p className="rb-reading" style={{ margin: 0, fontSize: 17 }}>
            {sentences.map((sentence, idx) => {
              const num = idx + 1;
              const isHighlighted = activeRef === num;
              return (
                <span key={num}>
                  <motion.span
                    initial={immediate ? { opacity: 1 } : { backgroundColor: "transparent" }}
                    animate={{
                      backgroundColor: isHighlighted
                        ? "var(--brass-soft)"
                        : "var(--highlight-stroke)",
                    }}
                    transition={
                      immediate
                        ? { duration: 0 }
                        : { delay: 0.35 + idx * 0.55, duration: 0.45, ease: [0.2, 0, 0, 1] }
                    }
                    style={{ padding: "1px 2px" }}
                  >
                    {sentence}
                  </motion.span>{" "}
                </span>
              );
            })}
            {restText}
          </p>
        </div>

        <div
          style={{
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            gap: 16,
            borderLeft: "1px solid var(--rule)",
            paddingLeft: 24,
          }}
        >
          <div>
            <div className="rb-small-caps muted" style={{ marginBottom: 6 }}>
              Question
            </div>
            <div style={{ fontWeight: 500, fontSize: 15 }}>
              What architecture and benchmark result does this paper report?
            </div>
          </div>

          <motion.div
            initial={immediate ? { opacity: 1, y: 0 } : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={
              immediate ? { duration: 0 } : { delay: 1.6, duration: 0.45, ease: [0.2, 0, 0, 1] }
            }
            style={{
              padding: 16,
              background: "var(--bg)",
              border: "1px solid var(--rule-strong)",
              borderRadius: "var(--radius-paper)",
            }}
          >
            <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <ProvenanceMark provenance="published" />
              <span className="rb-mono muted" style={{ fontSize: 11 }}>
                Verified in chunk
              </span>
            </div>
            <p style={{ fontFamily: "var(--font-reading)", margin: "0 0 10px", fontSize: 16 }}>
              {sentences[0] ? (
                <>
                  {sentences[0]}
                  <ReferenceNumeral
                    index={1}
                    active={activeRef === 1}
                    onHover={setActiveRef}
                    onSelect={() => setActiveRef(1)}
                  />
                </>
              ) : null}{" "}
              {sentences[1] ? (
                <>
                  {sentences[1]}
                  <ReferenceNumeral
                    index={2}
                    active={activeRef === 2}
                    onHover={setActiveRef}
                    onSelect={() => setActiveRef(2)}
                  />
                </>
              ) : null}{" "}
              {sentences[2] ? (
                <>
                  {sentences[2]}
                  <ReferenceNumeral
                    index={3}
                    active={activeRef === 3}
                    onHover={setActiveRef}
                    onSelect={() => setActiveRef(3)}
                  />
                </>
              ) : null}
            </p>
            <div className="rb-small-caps muted">
              Hover a numeral to trace the supporting line in the abstract.
            </div>
          </motion.div>
        </div>
      </section>

      {/* How it works — typeset horizontal sequence */}
      <section aria-label="How it works" className="rb-stack">
        <div className="rb-small-caps muted">Workflow</div>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
            gap: 24,
            borderTop: "1px solid var(--rule)",
            borderBottom: "1px solid var(--rule)",
            padding: "24px 0",
          }}
        >
          {[
            {
              num: "01",
              title: "Find",
              body: "Query arXiv, OpenAlex, Semantic Scholar, and Crossref together, deduplicated by DOI or arXiv id.",
            },
            {
              num: "02",
              title: "Read with evidence",
              body: "Every summary, result, and answer carries an excerpt verified against its indexed chunk, or returns not_reported.",
            },
            {
              num: "03",
              title: "Act in your editor",
              body: "Connect Antigravity, OpenCode, or Claude Code over MCP to compare papers and map future work to allowlisted project files.",
            },
          ].map((step) => (
            <div key={step.num}>
              <div className="rb-mono" style={{ fontSize: 12, color: "var(--oxblood)" }}>
                {step.num}
              </div>
              <h2
                style={{
                  fontFamily: "var(--font-reading)",
                  fontSize: 22,
                  margin: "6px 0 8px",
                }}
              >
                {step.title}
              </h2>
              <p className="muted" style={{ margin: 0, fontSize: 14, lineHeight: 1.55 }}>
                {step.body}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Real MCP Transcript + Verified Clients */}
      <section
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: 28,
          alignItems: "start",
        }}
      >
        <div
          style={{
            background: "#1B1914",
            color: "#ECE6D8",
            border: "1px solid #34302A",
            borderRadius: "var(--radius-paper)",
            padding: 20,
          }}
        >
          <div className="rb-small-caps" style={{ color: "#A9A193", marginBottom: 10 }}>
            Verified MCP Session Transcript (docs/clients.md)
          </div>
          <pre
            className="rb-mono"
            style={{
              margin: 0,
              fontSize: 12.5,
              lineHeight: 1.55,
              overflowX: "auto",
              whiteSpace: "pre-wrap",
            }}
          >
            {TRANSCRIPT_EXCERPT}
          </pre>
        </div>

        <div className="rb-stack">
          <div>
            <h2 style={{ fontFamily: "var(--font-reading)", fontSize: 22, margin: "0 0 8px" }}>
              Verified MCP Clients
            </h2>
            <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7, fontSize: 14 }}>
              <li>
                <strong>OpenCode 2.3.0</strong> — all 15 tools verified over stdio
              </li>
              <li>
                <strong>Google Antigravity CLI 1.5.24</strong> — all 15 tools verified over stdio
              </li>
              <li>
                <strong>Claude Code 2.1.220</strong> — stdio connection verified
              </li>
              <li>
                <strong>Python MCP SDK 2.3.0</strong> — 15 tools, 2 resources, 3 prompts + Streamable HTTP auth
              </li>
            </ul>
          </div>

          <div style={{ borderTop: "1px solid var(--rule)", paddingTop: 16 }}>
            <h2 style={{ fontFamily: "var(--font-reading)", fontSize: 22, margin: "0 0 8px" }}>
              Trust & Grounding Guarantees
            </h2>
            <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7, fontSize: 14, color: "var(--graphite)" }}>
              <li>Every claim carries a verified chunk excerpt or is reported as not_reported.</li>
              <li>Full text is downloaded only for open-access records or explicit user uploads.</li>
              <li>Private uploads are isolated per hashed bearer token across REST and MCP.</li>
              <li>Project analysis reads only explicitly allowlisted files inside PROJECT_ROOT and blocks secret paths.</li>
            </ul>
          </div>
        </div>
      </section>

      <section className="rb-row" style={{ justifyContent: "space-between", borderTop: "1px solid var(--rule)", paddingTop: 20 }}>
        <span className="muted" style={{ fontSize: 14 }}>
          Explore existing gaps or run a multi-paper comparison in the studio.
        </span>
        <div className="rb-row">
          <Link to="/research-gaps">
            <Button variant="secondary" size="sm">
              Research gaps
            </Button>
          </Link>
          <Link to="/project">
            <Button variant="primary" size="sm">
              Project studio
            </Button>
          </Link>
        </div>
      </section>
    </div>
  );
}
