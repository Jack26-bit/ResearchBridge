import { BookOpen, Command, Moon, Sun } from "@phosphor-icons/react";
import { useState } from "react";
import type { Evidence, ExtractedField, PaperOut } from "../api/types";
import { AccessBadge, ConfidenceBadge, SourceBadge, StatusBadge } from "../components/Badge";
import { Button } from "../components/ui/Button";
import { CatalogueCard } from "../components/ui/CatalogueCard";
import { CommandBar } from "../components/ui/CommandBar";
import { ComparisonMatrix } from "../components/ui/ComparisonMatrix";
import { EmptyState } from "../components/ui/EmptyState";
import { Input, Select, Textarea } from "../components/ui/Input";
import { ProgressLine } from "../components/ui/ProgressLine";
import { ProvenanceLegend, ProvenanceMark } from "../components/ui/ProvenanceMark";
import { RadixTabs } from "../components/ui/RadixTabs";
import { SectionRail } from "../components/ui/SectionRail";
import { ReferenceNumeral, Sidenote } from "../components/ui/Sidenote";
import { Skeleton } from "../components/ui/Skeleton";
import { SourceDrawer } from "../components/ui/SourceDrawer";
import { WarningNote } from "../components/ui/WarningNote";
import { useSettings } from "../settings/SettingsContext";

const SAMPLE_EVIDENCE: Evidence = {
  paper_id: "paper-1706",
  chunk_id: "chunk-9f31a2b4",
  section: "results",
  page: 8,
  excerpt:
    "On the WMT 2014 English-to-German translation task, the big Transformer model achieves a BLEU score of 28.4.",
  provenance: "published",
  confidence: "high",
};

const SAMPLE_PASSAGE =
  "Table 2 summarizes our results. On the WMT 2014 English-to-German translation task, the big Transformer model achieves a BLEU score of 28.4, establishing a new single-model state of the art.";

const SAMPLE_PAPER: PaperOut = {
  id: "paper-1706",
  title: "Attention Is All You Need",
  authors: [{ name: "Ashish Vaswani" }, { name: "Noam Shazeer" }],
  year: 2017,
  venue: "NeurIPS",
  doi: "10.48550/arXiv.1706.03762",
  arxiv_id: "1706.03762",
  abstract: "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.",
  source: "arxiv",
  license: "arXiv terms (see article page)",
  access_status: "full_text",
  url: "https://arxiv.org/abs/1706.03762",
  pdf_url: "https://arxiv.org/pdf/1706.03762",
};

const MATRIX_ROWS = [
  {
    paperId: "paper-1706",
    title: "Attention Is All You Need (2017)",
    cells: {
      architecture: {
        status: "found",
        value: "6-layer encoder–decoder self-attention",
        evidence: [SAMPLE_EVIDENCE],
      } as ExtractedField,
      bleu: {
        status: "found",
        value: "28.4 BLEU (EN-DE)",
        evidence: [SAMPLE_EVIDENCE],
      } as ExtractedField,
      memory_gb: {
        status: "not_reported",
        value: null,
        evidence: [],
      } as ExtractedField,
    },
  },
  {
    paperId: "paper-1810",
    title: "BERT (2018)",
    cells: {
      architecture: {
        status: "found",
        value: "Bidirectional Transformer encoder (24 layers)",
        evidence: [{ ...SAMPLE_EVIDENCE, paper_id: "paper-1810", page: 3, section: "method" }],
      } as ExtractedField,
      bleu: {
        status: "not_reported",
        value: null,
        evidence: [],
      } as ExtractedField,
      memory_gb: {
        status: "not_reported",
        value: null,
        evidence: [],
      } as ExtractedField,
    },
  },
];

export function StyleGuidePage() {
  const { theme, setTheme } = useSettings();
  const [activeRef, setActiveRef] = useState<number | null>(null);
  const [drawerEvidence, setDrawerEvidence] = useState<Evidence | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [tab, setTab] = useState("summary");
  const [selectVal, setSelectVal] = useState("understand");
  const [activeSection, setActiveSection] = useState("sec-1");

  return (
    <div className="rb-stack rb-stack--lg">
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 20 }}>
        <div className="rb-row" style={{ justifyContent: "space-between" }}>
          <div>
            <div className="rb-small-caps muted">Dev Living Style Guide</div>
            <h1 className="rb-display">ResearchBridge Design System</h1>
          </div>
          <div className="rb-row">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? (
                <>
                  <Sun size={16} weight="light" aria-hidden="true" /> Vellum (light)
                </>
              ) : (
                <>
                  <Moon size={16} weight="light" aria-hidden="true" /> Reading Room (dark)
                </>
              )}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setCmdOpen(true)}>
              <Command size={16} weight="light" aria-hidden="true" /> Command Bar (⌘K)
            </Button>
          </div>
        </div>
      </header>

      {/* 1. Colour Tokens */}
      <section className="rb-stack">
        <h2 className="rb-small-caps">1. Colour Tokens</h2>
        <div className="rb-card-grid">
          {[
            { name: "Background (--bg)", varName: "--bg", hex: "Vellum #F3EEE4 / Room #12110E" },
            { name: "Surface (--surface)", varName: "--surface", hex: "Vellum #FAF7F0 / Room #1B1914" },
            { name: "Ink (--ink)", varName: "--ink", hex: "#17150F / #ECE6D8" },
            { name: "Graphite (--graphite)", varName: "--graphite", hex: "#4A463E / #A9A193" },
            { name: "Oxblood (--oxblood)", varName: "--oxblood", hex: "#6B1F24 / #C0606A" },
            { name: "Brass (--brass)", varName: "--brass", hex: "#9C7A3C / #C2A05E" },
            { name: "Verdigris (--verdigris)", varName: "--verdigris", hex: "#2F5D57 / #6FA79E" },
            { name: "Rule (--rule)", varName: "--rule", hex: "#D9D0BF / #34302A" },
          ].map((token) => (
            <div
              key={token.name}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 12,
                padding: 12,
                background: "var(--surface)",
                border: "1px solid var(--rule)",
                borderRadius: "var(--radius-paper)",
              }}
            >
              <div
                style={{
                  width: 36,
                  height: 36,
                  borderRadius: "var(--radius-sm)",
                  background: `var(${token.varName})`,
                  border: "1px solid var(--rule-strong)",
                  flexShrink: 0,
                }}
              />
              <div>
                <div style={{ fontSize: 13, fontWeight: 500 }}>{token.name}</div>
                <div className="rb-mono muted" style={{ fontSize: 11 }}>{token.hex}</div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2. Typography */}
      <section className="rb-stack">
        <h2 className="rb-small-caps">2. Typography</h2>
        <div className="rb-display">Libre Caslon Display — 40 px+ headline</div>
        <p className="rb-reading" style={{ margin: 0 }}>
          Source Serif 4 (18 px, 1.55 line-height, 68 ch measure): Evidence-first scientific
          reading pairs verbatim excerpts with clear provenance marks, preserving exact units such
          as 28.4&#160;BLEU and 1,000-character excerpt caps.
        </p>
        <div className="rb-row">
          <span className="rb-small-caps">IBM Plex Sans · Small Caps Section Label</span>
          <span className="rb-mono">arXiv:1706.03762 · p. 8 · 28.4</span>
        </div>
      </section>

      {/* 3. Buttons, Inputs, Tabs & Provenance */}
      <section className="rb-stack">
        <h2 className="rb-small-caps">3. Controls, Tabs & Provenance Marks</h2>
        <div className="rb-row">
          <Button variant="primary">Primary Oxblood</Button>
          <Button variant="secondary">Secondary Outline</Button>
          <Button variant="quiet">
            <BookOpen size={18} weight="light" aria-hidden="true" /> Quiet Action
          </Button>
        </div>

        <div className="rb-row" style={{ maxWidth: 680 }}>
          <div style={{ flex: 1, minWidth: 200 }}>
            <Input placeholder="Search arXiv, OpenAlex, Semantic Scholar, Crossref…" />
          </div>
          <div style={{ width: 200 }}>
            <Select
              value={selectVal}
              onValueChange={setSelectVal}
              ariaLabel="Summary mode"
              options={[
                { value: "skim", label: "Skim" },
                { value: "understand", label: "Understand" },
                { value: "reproduce", label: "Reproduce" },
              ]}
            />
          </div>
        </div>
        <div style={{ maxWidth: 680 }}>
          <Textarea rows={2} placeholder="Ask a question grounded in the paper…" />
        </div>

        <ProvenanceLegend />
        <div className="badge-row">
          <ProvenanceMark provenance="published" />
          <ProvenanceMark provenance="ai_suggested" />
          <StatusBadge status="found" />
          <StatusBadge status="not_reported" />
          <ConfidenceBadge confidence="high" />
          <AccessBadge status="full_text" />
          <SourceBadge source="arxiv" />
        </div>

        <RadixTabs
          value={tab}
          onValueChange={setTab}
          items={[
            { id: "summary", label: "Summary", content: <p className="rb-reading">Underline tabs powered by Radix UI.</p> },
            { id: "methodology", label: "Methodology", content: <p className="rb-reading">Methodology panel content.</p> },
            { id: "results", label: "Results", content: <p className="rb-reading">Results panel content.</p> },
          ]}
        />
      </section>

      {/* 4. Signature Elements: Marginalia, Source Drawer, Matrix, Catalogue, Progress, Rail */}
      <section className="rb-stack">
        <h2 className="rb-small-caps">4. Signature Elements</h2>

        <div className="rb-paper-layout">
          <SectionRail
            sections={[
              { id: "sec-1", name: "abstract", page_start: 1, page_end: 1 },
              { id: "sec-2", name: "method", page_start: 3, page_end: 5 },
              { id: "sec-3", name: "results", page_start: 8, page_end: 9 },
            ]}
            activeId={activeSection}
            onSelect={setActiveSection}
            lowConfidenceWarning="Heuristic section boundaries; verify page ranges."
          />

          <div className="rb-reading">
            The Transformer achieves 28.4&#160;BLEU on WMT 2014 English-to-German
            <ReferenceNumeral
              index={1}
              active={activeRef === 1}
              onHover={setActiveRef}
              onSelect={() => setDrawerEvidence(SAMPLE_EVIDENCE)}
            />
            . Hovering the reference numeral highlights its margin sidenote; clicking opens the
            source drawer with the animated highlighter stroke.
          </div>

          <Sidenote
            index={1}
            evidence={SAMPLE_EVIDENCE}
            active={activeRef === 1}
            onHover={setActiveRef}
            onViewInPaper={(ev) => setDrawerEvidence(ev)}
          />
        </div>

        <ComparisonMatrix
          aspects={["architecture", "bleu", "memory_gb"]}
          rows={MATRIX_ROWS}
          onSelectEvidence={(ev) => setDrawerEvidence(ev)}
        />

        <div className="rb-card-grid">
          <CatalogueCard
            paper={SAMPLE_PAPER}
            ingestionProgress={100}
            actions={<Button variant="secondary" size="sm">Open paper</Button>}
          />
          <div className="rb-stack">
            <ProgressLine
              status="running"
              stages={["Resolving", "Fetching", "Extracting", "Chunking", "Embedding", "Indexed"]}
            />
            <WarningNote code="ABSTRACT_ONLY">
              Only the abstract is indexed; the answer is limited to abstract text.
            </WarningNote>
            <Skeleton height={20} width="75%" />
          </div>
        </div>

        <EmptyState
          title="No papers saved yet"
          description="Search academic sources or upload an open-access PDF to begin building your cited library."
          action={<Button variant="primary" size="sm">Search papers</Button>}
        />
      </section>

      <SourceDrawer
        open={Boolean(drawerEvidence)}
        onOpenChange={(open) => {
          if (!open) setDrawerEvidence(null);
        }}
        evidence={drawerEvidence}
        passageText={SAMPLE_PASSAGE}
        paperTitle="Attention Is All You Need"
        sourceUrl="https://arxiv.org/abs/1706.03762"
      />

      <CommandBar
        open={cmdOpen}
        onOpenChange={setCmdOpen}
        items={[
          { id: "theme", label: "Toggle Vellum / Reading Room theme", hint: "Theme", onSelect: () => setTheme(theme === "dark" ? "light" : "dark") },
          { id: "drawer", label: "Open sample Source Drawer", hint: "Preview", onSelect: () => setDrawerEvidence(SAMPLE_EVIDENCE) },
        ]}
      />
    </div>
  );
}
