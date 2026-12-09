import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Skeleton } from "./components/ui/Skeleton";
import { CompareProvider } from "./compare/CompareContext";
import { SettingsProvider } from "./settings/SettingsContext";

const LandingPage = lazy(() =>
  import("./pages/LandingPage").then((m) => ({ default: m.LandingPage })),
);
const SearchPage = lazy(() =>
  import("./pages/SearchPage").then((m) => ({ default: m.SearchPage })),
);
const PaperPage = lazy(() =>
  import("./pages/PaperPage").then((m) => ({ default: m.PaperPage })),
);
const ComparePage = lazy(() =>
  import("./pages/ComparePage").then((m) => ({ default: m.ComparePage })),
);
const ProjectPage = lazy(() =>
  import("./pages/ProjectPage").then((m) => ({ default: m.ProjectPage })),
);
const ResearchGapsPage = lazy(() =>
  import("./pages/ResearchGapsPage").then((m) => ({ default: m.ResearchGapsPage })),
);
const LibraryPage = lazy(() =>
  import("./pages/LibraryPage").then((m) => ({ default: m.LibraryPage })),
);
const ConnectPage = lazy(() =>
  import("./pages/ConnectPage").then((m) => ({ default: m.ConnectPage })),
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const NotFoundPage = lazy(() =>
  import("./pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage })),
);
const StyleGuidePage = lazy(() =>
  import("./pages/StyleGuidePage").then((m) => ({ default: m.StyleGuidePage })),
);

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [pathname]);
  return null;
}

function RouteFallback() {
  return (
    <div className="rb-stack">
      <Skeleton height={40} width="45%" />
      <Skeleton height={160} />
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <SettingsProvider>
        <CompareProvider>
          <BrowserRouter>
            <ScrollToTop />
            <AppShell>
              <Suspense fallback={<RouteFallback />}>
                <Routes>
                  <Route path="/" element={<LandingPage />} />
                  <Route path="/search" element={<SearchPage />} />
                  <Route path="/papers/:id" element={<PaperPage />} />
                  <Route path="/compare" element={<ComparePage />} />
                  <Route path="/project" element={<ProjectPage />} />
                  <Route path="/research-gaps" element={<ResearchGapsPage />} />
                  <Route path="/library" element={<LibraryPage />} />
                  <Route path="/connect" element={<ConnectPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                  {import.meta.env.DEV ? (
                    <Route path="/styleguide" element={<StyleGuidePage />} />
                  ) : null}
                  <Route path="*" element={<NotFoundPage />} />
                </Routes>
              </Suspense>
            </AppShell>
          </BrowserRouter>
        </CompareProvider>
      </SettingsProvider>
    </ErrorBoundary>
  );
}
