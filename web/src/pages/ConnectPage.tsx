import { Check, Copy } from "@phosphor-icons/react";
import { useState } from "react";
import { Button } from "../components/ui/Button";
import { WarningNote } from "../components/ui/WarningNote";

interface ClientSnippet {
  id: string;
  title: string;
  subtitle: string;
  code: string;
}

const SNIPPETS: ClientSnippet[] = [
  {
    id: "antigravity-win",
    title: "Google Antigravity IDE / CLI (Windows)",
    subtitle: "Global config: ~/.gemini/config/mcp_config.json",
    code: `{
  "mcpServers": {
    "researchbridge": {
      "command": "C:\\\\path\\\\to\\\\ResearchBridge\\\\scripts\\\\run_mcp_server.cmd",
      "args": [],
      "env": {},
      "timeoutSeconds": 600
    }
  }
}`,
  },
  {
    id: "antigravity-posix",
    title: "Google Antigravity IDE / CLI (macOS / Linux)",
    subtitle: "Global config: ~/.gemini/config/mcp_config.json",
    code: `{
  "mcpServers": {
    "researchbridge": {
      "command": "/path/to/ResearchBridge/scripts/run_mcp_server.sh",
      "args": [],
      "env": {},
      "timeoutSeconds": 600
    }
  }
}`,
  },
  {
    id: "claude-win",
    title: "Claude Code (Windows & POSIX)",
    subtitle: "Run from the repository root; verified with Claude Code 2.1.220",
    code: `# Windows
claude mcp add researchbridge "C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd"

# macOS / Linux
claude mcp add researchbridge "/path/to/ResearchBridge/scripts/run_mcp_server.sh"`,
  },
  {
    id: "opencode",
    title: "OpenCode (opencode.json)",
    subtitle: "Verified with OpenCode 2.3.0 (all 15 tools)",
    code: `{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "researchbridge": {
        "type": "local",
        "command": ["C:\\\\path\\\\to\\\\ResearchBridge\\\\scripts\\\\run_mcp_server.cmd"]
      }
    }
  }
}`,
  },
  {
    id: "http",
    title: "Streamable HTTP MCP Transport",
    subtitle: "Protected by the same SHA-256 hashed Authorization: Bearer <token> lookup",
    code: `python -m mcp_server.server --transport http --host 127.0.0.1 --port 8001 --path /mcp`,
  },
];

export function ConnectPage() {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  async function handleCopy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 2000);
    } catch {
      setCopiedId(null);
    }
  }

  return (
    <div className="rb-stack rb-stack--lg" style={{ maxWidth: 860 }}>
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">MCP Integration</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Connect your coding agent
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          The MCP server reads <code>RESEARCHBRIDGE_API_TOKEN</code> from your local{" "}
          <code>.env</code> file so secrets never need to be copied into client configs.
        </p>
      </header>

      <WarningNote code="LAZY_INGESTION">
        First-time access to an unindexed paper waits up to 60 seconds while the PDF is parsed and
        embedded. Raise client tool timeouts (such as <code>timeoutSeconds: 600</code>) if needed.
      </WarningNote>

      <div className="rb-stack">
        {SNIPPETS.map((item) => (
          <section
            key={item.id}
            style={{
              background: "var(--surface)",
              border: "1px solid var(--rule)",
              borderRadius: "var(--radius-paper)",
              padding: 20,
            }}
          >
            <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <div>
                <h2 style={{ fontFamily: "var(--font-reading)", fontSize: 20, margin: 0 }}>
                  {item.title}
                </h2>
                <div className="muted" style={{ fontSize: 13 }}>
                  {item.subtitle}
                </div>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleCopy(item.id, item.code)}
              >
                {copiedId === item.id ? (
                  <>
                    <Check size={15} weight="light" aria-hidden="true" /> Copied
                  </>
                ) : (
                  <>
                    <Copy size={15} weight="light" aria-hidden="true" /> Copy
                  </>
                )}
              </Button>
            </div>
            <pre
              className="rb-mono"
              style={{
                margin: 0,
                padding: 14,
                background: "#1B1914",
                color: "#ECE6D8",
                borderRadius: "var(--radius-sm)",
                fontSize: 12.5,
                lineHeight: 1.5,
                overflowX: "auto",
              }}
            >
              {item.code}
            </pre>
          </section>
        ))}
      </div>
    </div>
  );
}
