'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { ArrowRight, Eye, EyeOff, GitBranch, LockKeyhole, Mail, Network, Sparkles } from 'lucide-react';
import { loginAccount } from '@/lib/api';
import { setSessionUser } from '@/lib/auth';

export default function LoginPage() {
  const router = useRouter();
  const [showPassword, setShowPassword] = useState(false);
  const [message, setMessage] = useState('');
  const [messageIsError, setMessageIsError] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const email = String(formData.get('email') ?? '').trim();
    const password = String(formData.get('password') ?? '');

    setBusy(true);
    setMessage('');
    setMessageIsError(false);

    try {
      const result = await loginAccount({ email, password });
      setSessionUser(result.user);
      setMessage('Signed in. Opening your workspace…');
      router.push('/workspace');
    } catch (err) {
      setMessageIsError(true);
      setMessage(err instanceof Error ? err.message : 'Sign in failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="story-panel" aria-label="PeopleGraph AI platform overview">
        <div className="story-image" role="img" aria-label="Professionals meeting and building business connections" />
        <div className="story-overlay" />
        <header className="brand-row">
          <div className="brand-mark"><Network size={19} strokeWidth={2.1} /></div>
          <span>PeopleGraph <span className="brand-ai">AI</span></span>
        </header>
        <div className="story-copy">
          <div className="eyebrow"><span className="live-dot" /> INTELLIGENCE, IN GOOD COMPANY</div>
          <h1>Know who<br />to talk to <span>next.</span></h1>
          <p>Turn scattered signals into the relationships that move your business forward.</p>
        </div>
        <div className="signal-card" aria-label="Enrichment activity preview">
          <div className="signal-top"><span className="signal-icon"><Sparkles size={15} /></span><span>LIVE ENRICHMENT</span><span className="signal-status">● ACTIVE</span></div>
          <div className="signal-person"><div className="avatar-stack"><span>JM</span><span>AK</span><span>+</span></div><div><strong>New connections found</strong><small>Across 3 high-intent accounts</small></div><ArrowRight size={16} /></div>
        </div>
        <footer className="story-footer"><span>BETTER SIGNAL. REAL CONNECTION.</span><span>01 — 03</span></footer>
      </section>

      <section className="form-panel">
        <div className="mobile-brand"><div className="brand-mark"><Network size={18} /></div><span>PeopleGraph <span className="brand-ai">AI</span></span></div>
        <div className="form-content">
          <div className="form-kicker"><span className="kicker-line" /> YOUR NETWORK, IN FOCUS</div>
          <h2>Welcome back<span>.</span></h2>
          <p className="form-subtitle">Sign in to pick up where your next opportunity begins.</p>

          <form onSubmit={handleSubmit} className="login-form">
            <label htmlFor="email">Work email</label>
            <div className="input-wrap"><Mail size={17} aria-hidden="true" /><input id="email" name="email" type="email" placeholder="you@company.com" autoComplete="email" required /></div>

            <div className="password-label"><label htmlFor="password">Password</label><a href="#forgot-password">Forgot password?</a></div>
            <div className="input-wrap"><LockKeyhole size={17} aria-hidden="true" /><input id="password" name="password" type={showPassword ? 'text' : 'password'} placeholder="Enter your password" autoComplete="current-password" required minLength={8} /><button className="visibility-button" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>

            <label className="remember-row"><input type="checkbox" name="remember" /><span className="custom-check" />Keep me signed in</label>
            <button className="submit-button" type="submit" disabled={busy}>{busy ? 'Signing in…' : <>Sign in <ArrowRight size={17} /></>}</button>
            {message && <p className="form-message" role="status" data-error={messageIsError}>{message}</p>}
          </form>
          <div className="form-divider"><span>OR CONTINUE WITH</span></div>
          <button className="sso-button" type="button" onClick={() => { setMessageIsError(false); setMessage('Single sign-on can be enabled when your workspace authentication is connected.'); }}><GitBranch size={16} /> Continue with SSO</button>
          <p className="signup-line">New to PeopleGraph? <Link href="/register">Create an account <ArrowRight size={13} /></Link></p>
        </div>
        <div className="panel-foot"><span>© 2025 PeopleGraph AI</span><a href="#privacy">Privacy &amp; security</a></div>
      </section>
    </main>
  );
}
