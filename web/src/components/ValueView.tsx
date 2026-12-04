import { humanize } from "../lib/format";

export function ValueView({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") {
    return <p className="muted">No value</p>;
  }

  if (typeof value === "string") {
    return <p className="value-text">{value}</p>;
  }

  if (typeof value === "number" || typeof value === "boolean") {
    return <p className="value-text">{String(value)}</p>;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <p className="muted">No value</p>;
    }
    return (
      <ul className="value-list">
        {value.map((item, index) => (
          <li key={index}>
            <ValueView value={item} />
          </li>
        ))}
      </ul>
    );
  }

  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);
    if (entries.length === 0) {
      return <p className="muted">No value</p>;
    }
    return (
      <dl className="value-object">
        {entries.map(([key, entry]) => (
          <div className="value-object__row" key={key}>
            <dt>{humanize(key)}</dt>
            <dd>
              <ValueView value={entry} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }

  return <p className="value-text">{String(value)}</p>;
}
