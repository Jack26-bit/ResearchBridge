import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="page">
      <div className="state state--empty">
        <p className="state__eyebrow">404</p>
        <p className="state__title">That page does not exist</p>
        <div className="state__detail">Check the address, or start from search.</div>
        <div className="state__actions">
          <Link className="button button--primary" to="/search">
            Go to search
          </Link>
        </div>
      </div>
    </div>
  );
}
