import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui/EmptyState";

export function NotFoundPage() {
  return (
    <EmptyState
      title="Page not found"
      description="That route does not exist in this reading room. Return home or search the literature."
      action={
        <div className="rb-row" style={{ justifyContent: "center" }}>
          <Link to="/" className="rb-btn rb-btn--primary rb-btn--sm">
            Home
          </Link>
          <Link to="/search" className="rb-btn rb-btn--secondary rb-btn--sm">
            Search papers
          </Link>
        </div>
      }
    />
  );
}
