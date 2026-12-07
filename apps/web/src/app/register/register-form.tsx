'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowRight, Check, Eye, EyeOff, LockKeyhole, Mail, Network, Phone, UserRound } from 'lucide-react';
import { registerAccount } from '@/lib/api';
import { setSessionUser } from '@/lib/auth';

export default function RegisterForm() {
  const router = useRouter();
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [message, setMessage] = useState('');
  const [messageIsError, setMessageIsError] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const fullName = String(formData.get('fullName') ?? '').trim();
    const email = String(formData.get('email') ?? '').trim();
    const phone = String(formData.get('phone') ?? '').trim();
    const password = String(formData.get('password') ?? '');
    const confirmPassword = String(formData.get('confirmPassword') ?? '');

    if (password !== confirmPassword) {
      setMessageIsError(true);
      setMessage('Your passwords do not match. Please check them and try again.');
      return;
    }

    setBusy(true);
    setMessage('');
    setMessageIsError(false);

    try {
      const result = await registerAccount({
        email,
        phone,
        password,
        full_name: fullName || undefined,
      });
      setSessionUser(result.user);
      setMessage('Account created. Opening your workspace…');
      router.push('/workspace');
    } catch (err) {
      setMessageIsError(true);
      setMessage(err instanceof Error ? err.message : 'Registration failed.');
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
          <h1>Build a network<br />that <span>moves.</span></h1>
          <p>Bring your team closer to the relationships that make good work happen.</p>
        </div>
        <div className="signal-card" aria-label="Enrichment activity preview">
          <div className="signal-top"><span className="signal-icon"><Check size={15} /></span><span>YOUR NEXT CONNECTION</span><span className="signal-status">● READY</span></div>
          <div className="signal-person"><div className="avatar-stack"><span>JM</span><span>AK</span><span>+</span></div><div><strong>Start with a clearer picture</strong><small>Turn signals into meaningful introductions</small></div><ArrowRight size={16} /></div>
        </div>
        <footer className="story-footer"><span>BETTER SIGNAL. REAL CONNECTION.</span><span>01 — 03</span></footer>
      </section>

      <section className="form-panel">
        <div className="mobile-brand"><div className="brand-mark"><Network size={18} /></div><span>PeopleGraph <span className="brand-ai">AI</span></span></div>
        <div className="form-content">
          <div className="form-kicker"><span className="kicker-line" /> A BETTER WAY TO CONNECT</div>
          <h2>Create your account<span>.</span></h2>
          <p className="form-subtitle">Sign up with your work email to get started.</p>

          <form onSubmit={handleSubmit} className="login-form">
            <label htmlFor="fullName">Full name</label>
            <div className="input-wrap"><UserRound size={17} aria-hidden="true" /><input id="fullName" name="fullName" type="text" placeholder="Your name" autoComplete="name" /></div>

            <label htmlFor="email">Work email</label>
            <div className="input-wrap"><Mail size={17} aria-hidden="true" /><input id="email" name="email" type="email" placeholder="you@company.com" autoComplete="email" required /></div>

            <label htmlFor="phone">Phone number</label>
            <div className="input-wrap"><Phone size={17} aria-hidden="true" /><input id="phone" name="phone" type="tel" placeholder="+1 (415) 555-0138" autoComplete="tel" required /></div>

            <label htmlFor="password">Password</label>
            <div className="input-wrap"><LockKeyhole size={17} aria-hidden="true" /><input id="password" name="password" type={showPassword ? 'text' : 'password'} placeholder="At least 8 characters" autoComplete="new-password" required minLength={8} /><button className="visibility-button" type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>

            <label htmlFor="confirmPassword">Confirm password</label>
            <div className="input-wrap"><LockKeyhole size={17} aria-hidden="true" /><input id="confirmPassword" name="confirmPassword" type={showConfirmPassword ? 'text' : 'password'} placeholder="Re-enter your password" autoComplete="new-password" required minLength={8} /><button className="visibility-button" type="button" aria-label={showConfirmPassword ? 'Hide confirmation password' : 'Show confirmation password'} onClick={() => setShowConfirmPassword(!showConfirmPassword)}>{showConfirmPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>

            <button className="submit-button" type="submit" disabled={busy}>{busy ? 'Creating account…' : <>Create account <ArrowRight size={17} /></>}</button>
            {message && <p className="form-message" role="status" aria-live="polite" data-error={messageIsError}>{message}</p>}
          </form>
          <p className="signup-line">Already have an account? <Link href="/">Sign in <ArrowRight size={13} /></Link></p>
        </div>
        <div className="panel-foot"><span>© 2025 PeopleGraph AI</span><a href="#privacy">Privacy &amp; security</a></div>
      </section>
    </main>
  );
}
