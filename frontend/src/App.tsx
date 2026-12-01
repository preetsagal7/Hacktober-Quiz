import React, { useState, useEffect } from 'react';
import { Routes, Route, useLocation, useNavigate } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { Footer } from './components/Footer';
import { AdminLoginModal } from './components/AdminLoginModal';
import { LandingPage } from './pages/LandingPage';
import { RulesPage } from './pages/RulesPage';
import { ParticipantEntryPage } from './pages/ParticipantEntryPage';
import { ParticipantDashboardPage } from './pages/ParticipantDashboardPage';
import { QuizArenaPage } from './pages/QuizArenaPage';
import { LeaderboardPage } from './pages/LeaderboardPage';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { supabase } from './services/supabase';
import { supabaseAdminVerify } from './services/api';

const AUTHORIZED_ADMIN_EMAIL = 'preetsagal7@gmail.com';

export const App: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [participantUSN, setParticipantUSN] = useState<string | null>(null);
  const [isAdminModalOpen, setIsAdminModalOpen] = useState(false);

  useEffect(() => {
    const savedUsn = localStorage.getItem('participant_usn');
    const savedToken = localStorage.getItem('participant_token');
    const expiresAt = Number(localStorage.getItem('participant_expires_at') || '0');

    if (savedUsn && savedToken && expiresAt > Date.now()) {
      setParticipantUSN(savedUsn);
    } else if (savedUsn || savedToken) {
      // Session expired (older than 1 day) — require login again
      localStorage.removeItem('participant_token');
      localStorage.removeItem('participant_usn');
      localStorage.removeItem('participant_name');
      localStorage.removeItem('participant_expires_at');
    }

    // Handle magic link redirect if user arrived from email with #access_token=...
    if (window.location.hash && window.location.hash.includes('access_token=')) {
      const hashParams = new URLSearchParams(window.location.hash.substring(1));
      const hashToken = hashParams.get('access_token');
      // Clear hash immediately so it cannot re-trigger on subsequent renders or after sign-out
      window.history.replaceState(null, '', window.location.pathname);

      if (hashToken) {
        supabaseAdminVerify(AUTHORIZED_ADMIN_EMAIL, hashToken)
          .then((res) => {
            localStorage.setItem('admin_token', res.access_token);
            localStorage.setItem('admin_id', res.admin_id);
            navigate('/admin');
          })
          .catch((err) => {
            console.error('Hash token verification failed:', err);
          });
      }
    }

    // Listen only for explicit SIGNED_IN events that have an active hash
    const { data: { subscription } } = supabase.auth.onAuthStateChange(async (event, session) => {
      if (event === 'SIGNED_IN' && session) {
        // Only auto-redirect to admin if coming from a magic link hash
        const hasHash = window.location.hash.includes('access_token=') || window.location.hash.includes('type=magiclink');
        if (hasHash) {
          const userEmail = session?.user?.email;
          if (userEmail && userEmail.toLowerCase() === AUTHORIZED_ADMIN_EMAIL.toLowerCase()) {
            try {
              const res = await supabaseAdminVerify(userEmail, session.access_token);
              localStorage.setItem('admin_token', res.access_token);
              localStorage.setItem('admin_id', res.admin_id);
              window.history.replaceState(null, '', window.location.pathname);
              navigate('/admin');
            } catch (err) {
              console.error('Failed to verify magic link session:', err);
            }
          }
        }
      }
    });

    return () => {
      subscription.unsubscribe();
    };
  }, [navigate]);

  const handleLogout = () => {
    localStorage.removeItem('participant_token');
    localStorage.removeItem('participant_usn');
    localStorage.removeItem('participant_name');
    localStorage.removeItem('participant_expires_at');
    setParticipantUSN(null);
  };

  // Hide general Navbar and Footer on Quiz Exam mode and Admin dashboard
  const isExamMode = location.pathname.startsWith('/quiz/');
  const isAdminDashboard = location.pathname.startsWith('/admin');

  return (
    <div className="app-container">
      {!isExamMode && !isAdminDashboard && (
        <Navbar
          participantUSN={participantUSN}
          onLogout={handleLogout}
        />
      )}

      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/rules" element={<RulesPage />} />
        <Route
          path="/entry"
          element={<ParticipantEntryPage onLoginSuccess={(usn) => setParticipantUSN(usn)} />}
        />
        <Route path="/dashboard" element={<ParticipantDashboardPage />} />
        <Route path="/quiz/:roundId" element={<QuizArenaPage />} />
        <Route path="/results" element={<LeaderboardPage />} />
        <Route path="/admin" element={<AdminDashboardPage />} />
      </Routes>

      {!isExamMode && !isAdminDashboard && (
        <Footer onOpenAdminLogin={() => setIsAdminModalOpen(true)} />
      )}

      {/* Phase 5 — Unobtrusive Admin Login modal */}
      <AdminLoginModal
        isOpen={isAdminModalOpen}
        onClose={() => setIsAdminModalOpen(false)}
      />

      {/* Subtle Watermark */}
      <div
        aria-hidden="true"
        style={{
          position: 'fixed',
          bottom: '10px',
          left: '16px',
          pointerEvents: 'none',
          userSelect: 'none',
          fontSize: '0.72rem',
          fontWeight: 600,
          letterSpacing: '0.04em',
          color: 'rgba(15, 23, 42, 0.35)',
          zIndex: 40,
        }}
      >
        Created by Sagalpreet
      </div>
    </div>
  );
};

export default App;
