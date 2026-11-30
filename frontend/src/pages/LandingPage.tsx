import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Shield, ArrowRight, Clock, Bell } from 'lucide-react';
import { getPublicEvent, getPublicAnnouncements, getPublicRounds } from '../services/api';
import { EventInfo, Announcement, Round } from '../types';
import { CyberCanvas } from '../components/CyberCanvas';
import { useStaggerReveal, useScrollReveal } from '../hooks/useScrollReveal';

export const LandingPage: React.FC = () => {
  const [event, setEvent] = useState<EventInfo | null>(null);
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [rounds, setRounds] = useState<Round[]>([]);
  const [loading, setLoading] = useState(true);

  // Scroll reveal refs
  const roundsRef = useStaggerReveal('.round-card--interactive', { staggerMs: 100 });
  const scheduleRef = useScrollReveal({ threshold: 0.1 });
  const announcementsRef = useStaggerReveal('.card--sm', { staggerMs: 80 });
  const sectionTitleRef = useScrollReveal({ threshold: 0.2 });
  const scheduleTitleRef = useScrollReveal({ threshold: 0.2 });

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [eventData, annData, roundsData] = await Promise.all([
          getPublicEvent().catch(() => null),
          getPublicAnnouncements().catch(() => []),
          getPublicRounds().catch(() => []),
        ]);
        if (eventData) setEvent(eventData);
        setAnnouncements(annData);
        setRounds(roundsData);
      } catch (err) {
        console.error('Failed to load public data', err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  return (
    <>
      {/* ─── Hero Section (Spatial White Theme) ─── */}
      <section className="hero">
        <div className="hero__bg-pattern">
          <div className="hero__orb hero__orb--1"></div>
          <div className="hero__orb hero__orb--2"></div>
          <div className="hero__orb hero__orb--3"></div>
          <div className="hero__orb hero__orb--4"></div>
          <div className="hero__ambient-glow"></div>
          <div className="hero__particle hero__particle--1"></div>
          <div className="hero__particle hero__particle--2"></div>
          <div className="hero__particle hero__particle--3"></div>
          <div className="hero__particle hero__particle--4"></div>
          <div className="hero__particle hero__particle--5"></div>
          <div className="hero__particle hero__particle--6"></div>
          <div className="hero__grid"></div>
          {/* Cybersecurity network canvas layer */}
          <CyberCanvas variant="nodes" nodeCount={32} />
        </div>

        <div className="hero__content">
          <div className="hero__text hero-text--animate">
            <div className="hero__badge hero-badge--animate">
              <span className="hero__badge-dot"></span>
              <span>Cybersecurity Quiz Challenge</span>
            </div>

            <h1 className="hero__title hero-title--animate">
              CYBER<span className="hero__title-gradient">QUIZ</span>
            </h1>

            <p className="hero__subtitle hero-subtitle--animate">
              Cybersecurity Quiz Challenge
            </p>

            <p className="hero__description hero-desc--animate">
              Test your cybersecurity knowledge across multiple competitive rounds. Open to all eligible participants.
            </p>

            <div className="hero__actions hero-actions--animate">
              <Link to="/entry" className="btn btn--primary btn--xl btn-cyber">
                <span>Enter Quiz</span>
                <ArrowRight size={20} />
              </Link>
              <Link to="/rules" className="btn btn--secondary btn--xl btn-cyber">
                <span>Official Rules</span>
              </Link>
            </div>
          </div>

          <div className="hero__visual">
            <div className="hero__logo-container">
              {/* Holographic aura ring */}
              <div className="hero__holo-aura"></div>
              <div className="hero__holo-scan"></div>
              <div className="hero__logo-ring hero__logo-ring--1">
                <div className="hero__logo-ring-dot"></div>
              </div>
              <div className="hero__logo-ring hero__logo-ring--2"></div>
              <div className="hero__logo-ring hero__logo-ring--3"></div>
              {/* Shield icon instead of association logo */}
              <div style={{
                width: '160px',
                height: '160px',
                borderRadius: '50%',
                background: 'linear-gradient(135deg, rgba(59,130,246,0.15), rgba(99,102,241,0.15))',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                border: '2px solid rgba(59,130,246,0.3)',
              }}>
                <Shield size={80} color="var(--blue)" strokeWidth={1.5} style={{ opacity: 0.8 }} />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ─── Main Content Container ─── */}
      <div className="page-wrapper page-wrapper--wide">
        {/* ─── Announcements Banner ─── */}
        {announcements.length > 0 && (
          <section style={{ margin: '40px 0' }}>
            <div
              ref={announcementsRef as React.RefObject<HTMLDivElement>}
              className="reveal-stagger"
            >
              <div
                className="reveal-fade-up"
                data-reveal-item
                style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '16px' }}
              >
                <Bell size={20} color="var(--blue)" />
                <h2 style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--navy)', margin: 0 }}>
                  Live Announcements
                </h2>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {announcements.map((ann) => (
                  <div
                    key={ann.id}
                    className="card card--sm reveal-fade-up"
                    data-reveal-item
                    style={{
                      borderLeft: ann.is_pinned ? '4px solid var(--electric)' : '1px solid var(--border-light)',
                      background: ann.is_pinned ? 'rgba(59,130,246,0.03)' : 'var(--bg-card)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                      <h3 style={{ fontSize: '1rem', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
                        {ann.title}
                      </h3>
                      <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                        {new Date(ann.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', margin: 0, lineHeight: '1.5' }}>
                      {ann.body}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}

        {/* ─── Competition Rounds (Dynamic from API) ─── */}
        <section style={{ margin: '60px 0' }}>
          <div
            ref={sectionTitleRef as React.RefObject<HTMLDivElement>}
            className="reveal-fade-up"
            style={{ textAlign: 'center', marginBottom: '36px' }}
          >
            <div style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--electric)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
              Structured Tournament Format
            </div>
            <h2 className="section-heading-glow" style={{ fontSize: '2rem', fontWeight: 800, color: 'var(--navy)', marginTop: '4px' }}>
              Competition Rounds
            </h2>
          </div>

          <div
            ref={roundsRef as React.RefObject<HTMLDivElement>}
            className="competition-rounds-grid"
            style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '24px' }}
          >
            {rounds.length > 0 ? rounds.map((round, i) => {
              const badgeColors = ['badge--blue', 'badge--violet', 'badge--cyan', 'badge--emerald', 'badge--amber'];
              const badgeColor = badgeColors[i % badgeColors.length];
              return (
                <div key={round.id} className="card round-card--interactive cyber-card" style={{ display: 'flex', flexDirection: 'column' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
                    <span className={`badge ${badgeColor}`}>Round {round.round_number}</span>
                    <span className={`badge ${round.status === 'open' ? 'badge--emerald' : round.status === 'paused' ? 'badge--amber' : 'badge--default'}`}>
                      {round.status === 'open' ? 'Open' : round.status === 'paused' ? 'Paused' : round.status === 'results_published' ? 'Results Published' : 'Upcoming'}
                    </span>
                  </div>
                  <h3 style={{ fontSize: '1.3rem', fontWeight: 700, color: 'var(--navy)', marginBottom: '8px' }}>
                    {round.name}
                  </h3>
                  {round.description && (
                    <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: '1.6', flex: 1 }}>
                      {round.description}
                    </p>
                  )}
                  <div className="round-stats-grid" style={{ margin: '16px 0', borderTop: '1px solid var(--border-light)', paddingTop: '16px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', fontSize: '0.85rem' }}>
                    <div><strong>Time:</strong> {round.duration_minutes} Mins</div>
                    <div><strong>Questions:</strong> {round.question_count} MCQs</div>
                    <div><strong>Max Score:</strong> {round.max_score} Pts</div>
                    <div><strong>Access:</strong> Open to All</div>
                  </div>
                  <Link to="/entry" className={`btn ${round.status === 'open' ? 'btn--primary' : 'btn--secondary'} btn--sm btn--full btn-cyber`}>
                    {round.status === 'open' ? `Join Round ${round.round_number}` : 'Enter Portal'}
                  </Link>
                </div>
              );
            }) : (
              // Fallback if rounds not yet loaded
              <div className="card" style={{ padding: '32px', textAlign: 'center', gridColumn: '1 / -1' }}>
                <p style={{ color: 'var(--text-muted)' }}>Rounds will be announced soon. Stay tuned!</p>
              </div>
            )}
          </div>
        </section>

        {/* ─── Schedule (Dynamic from rounds) ─── */}
        {rounds.length > 0 && (
        <section style={{ margin: '60px 0' }} className="schedule-section">
          <div
            ref={scheduleTitleRef as React.RefObject<HTMLDivElement>}
            className="reveal-fade-up"
          >
            <div
              ref={scheduleRef as React.RefObject<HTMLDivElement>}
              className="card card--glass schedule-card-container reveal-fade-up"
              style={{ padding: '36px' }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '24px' }}>
                <Clock size={24} color="var(--blue)" />
                <h2 className="section-heading-glow" style={{ fontSize: '1.6rem', fontWeight: 800, color: 'var(--navy)', margin: 0 }}>
                  Competition Event Schedule
                </h2>
              </div>

              <div className="schedule-cards-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '20px' }}>
                {[
                  { time: '10 Mins', label: 'Check-in & Verification', sub: 'USN verification and login', color: 'var(--electric)' },
                  { time: '10 Mins', label: 'Welcome & Briefing', sub: 'Official rules review', color: 'var(--electric)' },
                  ...rounds.map((r) => ({
                    time: `${r.duration_minutes} Mins`,
                    label: r.name,
                    sub: `${r.question_count} Questions`,
                    color: r.status === 'open' ? 'var(--emerald)' : 'var(--violet)',
                  })),
                ].map((item, i) => (
                  <div
                    key={i}
                    className="schedule-item-card"
                    style={{ padding: '16px', background: 'var(--bg-surface)', borderRadius: '12px', border: 'var(--border-light)', animationDelay: `${i * 80}ms` }}
                  >
                    <div style={{ fontSize: '0.8rem', fontWeight: 700, color: item.color }}>{item.time}</div>
                    <div style={{ fontWeight: 600, color: 'var(--text-primary)', marginTop: '4px' }}>{item.label}</div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px' }}>{item.sub}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
        )}
      </div>
    </>
  );
};
