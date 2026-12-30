import React, { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AuthModal } from "./components/AuthModal";
import { HomePage } from "./pages/HomePage";
import { QuestionPage } from "./pages/QuestionPage";
import { ImageReviewPage } from "./pages/ImageReviewPage";
import { ProcessingPage } from "./pages/ProcessingPage";
import { ResultsPage } from "./pages/ResultsPage";
import { AuditPage } from "./pages/AuditPage";
import { EvaluationDashboard } from "./pages/EvaluationDashboard";
import { omnimedApi } from "./services/api";
import type { User } from "./types/api";

export const AppRoutes: React.FC = () => {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(() =>
    Boolean(localStorage.getItem("omnimed_token"))
  );
  const [authOpen, setAuthOpen] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem("omnimed_token");
    if (!token) {
      setAuthLoading(false);
      return;
    }
    omnimedApi
      .me()
      .then(setUser)
      .catch(() => omnimedApi.logout())
      .finally(() => setAuthLoading(false));
  }, []);

  const handleLogout = () => {
    omnimedApi.logout();
    setUser(null);
  };

  const openAuth = () => setAuthOpen(true);

  return (
    <Layout user={user} onOpenAuth={openAuth} onLogout={handleLogout}>
      <Routes>
        <Route path="/" element={<HomePage user={user} />} />
        <Route path="/ask" element={<QuestionPage user={user} authLoading={authLoading} onOpenAuth={openAuth} />} />
        <Route path="/image-review/:queryId" element={<ImageReviewPage user={user} authLoading={authLoading} onOpenAuth={openAuth} />} />
        <Route path="/processing/:queryId" element={<ProcessingPage user={user} authLoading={authLoading} onOpenAuth={openAuth} />} />
        <Route path="/results/:queryId" element={<ResultsPage user={user} authLoading={authLoading} onOpenAuth={openAuth} />} />
        <Route path="/audit" element={<AuditPage user={user} onOpenAuth={openAuth} />} />
        <Route path="/audit/:queryId" element={<AuditPage user={user} onOpenAuth={openAuth} />} />
        <Route path="/evaluation" element={<EvaluationDashboard user={user} onOpenAuth={openAuth} />} />
        <Route path="/admin/analytics" element={<EvaluationDashboard user={user} onOpenAuth={openAuth} />} />
      </Routes>
      <AuthModal open={authOpen} onClose={() => setAuthOpen(false)} onAuthenticated={setUser} />
    </Layout>
  );
};

const App: React.FC = () => (
  <BrowserRouter>
    <AppRoutes />
  </BrowserRouter>
);

export default App;
