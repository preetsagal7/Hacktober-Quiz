import React from 'react';
import { Shield } from 'lucide-react';

interface FooterProps {
  onOpenAdminLogin: () => void;
}

export const Footer: React.FC<FooterProps> = ({ onOpenAdminLogin }) => {
  return (
    <footer className="footer">
      <div className="footer__inner">
        <div>
          <div className="footer__brand">
            <div>
              <div className="footer__name">CyberQuiz</div>
              <div className="footer__meta">
                Cybersecurity Quiz Challenge Platform
              </div>
            </div>
          </div>
          <div className="footer__copy">
            © {new Date().getFullYear()} CyberQuiz. All rights reserved. • Created by Sagalpreet
          </div>
        </div>

        {/* Phase 5 — Subtle, minimal admin icon in footer */}
        <div className="footer__admin-icon">
          <button
            onClick={onOpenAdminLogin}
            className="admin-icon-btn"
            title="System Portal"
            aria-label="System Portal"
          >
            <Shield size={14} />
          </button>
          <span className="admin-icon-label">Admin</span>
        </div>
      </div>
    </footer>
  );
};
