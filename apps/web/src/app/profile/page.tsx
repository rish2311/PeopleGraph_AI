'use client';

import { useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react';
import {
  BriefcaseBusiness,
  Check,
  ChevronDown,
  Globe2,
  Mail,
  MapPin,
  Phone,
  Save,
  Settings2,
  ShieldCheck,
  Sparkles,
  Upload,
  UserRound,
} from 'lucide-react';
import AppShell from '@/components/AppShell';
import { getSessionUser } from '@/lib/auth';

type Profile = {
  firstName: string;
  lastName: string;
  email: string;
  jobTitle: string;
  company: string;
  phone: string;
  location: string;
  timezone: string;
  bio: string;
};

const emptyProfile: Profile = {
  firstName: '',
  lastName: '',
  email: '',
  jobTitle: '',
  company: '',
  phone: '',
  location: '',
  timezone: 'Pacific Time (PT)',
  bio: '',
};

function profileFromSession(): Profile {
  const user = getSessionUser();
  if (!user) return emptyProfile;
  const parts = (user.full_name ?? '').trim().split(/\s+/).filter(Boolean);
  return {
    ...emptyProfile,
    firstName: parts[0] ?? '',
    lastName: parts.slice(1).join(' '),
    email: user.email,
    phone: user.phone ?? '',
  };
}

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [savedProfile, setSavedProfile] = useState<Profile>(emptyProfile);
  const [saveMessage, setSaveMessage] = useState('');
  const [avatar, setAvatar] = useState('');
  const uploadRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const seeded = profileFromSession();
    setProfile(seeded);
    setSavedProfile(seeded);
  }, []);

  const completion = useMemo(() => {
    const fields: (keyof Profile)[] = ['firstName', 'lastName', 'email', 'jobTitle', 'company', 'phone', 'location', 'timezone', 'bio'];
    return Math.round((fields.filter((field) => profile[field].trim().length > 0).length / fields.length) * 100);
  }, [profile]);

  function updateField(field: keyof Profile, value: string) {
    setProfile((current) => ({ ...current, [field]: value }));
    setSaveMessage('');
  }

  function handleAvatarChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file) setAvatar(URL.createObjectURL(file));
  }

  function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSavedProfile(profile);
    setSaveMessage('Profile changes saved for this preview.');
  }

  function handleDiscard() {
    setProfile(savedProfile);
    setSaveMessage('');
  }

  const initials = `${profile.firstName[0] ?? ''}${profile.lastName[0] ?? ''}`.toUpperCase() || 'PG';
  const hasChanges = JSON.stringify(profile) !== JSON.stringify(savedProfile);

  return (
    <AppShell section="profile" breadcrumb="My profile">
      <div className="profile-heading-row">
        <div>
          <div className="page-eyebrow"><span /> ACCOUNT SETTINGS</div>
          <h1>Your profile</h1>
          <p>Manage the details your team sees across PeopleGraph.</p>
        </div>
        <div className="profile-private"><ShieldCheck size={15} /> Only visible to your workspace</div>
      </div>

      <div className="profile-layout">
        <section className="profile-card identity-card" aria-labelledby="identity-title">
          <div className="card-heading">
            <div>
              <h2 id="identity-title">Profile identity</h2>
              <p>Make it easy for your team to know you.</p>
            </div>
            <span className="card-icon"><UserRound size={17} /></span>
          </div>
          <div className="identity-block">
            <div className="large-avatar">
              {avatar ? <img src={avatar} alt="Your profile" /> : initials}
              <span className="avatar-presence" />
            </div>
            <div className="identity-copy">
              <strong>{profile.firstName} {profile.lastName}</strong>
              <span>{profile.jobTitle || 'Add your role'}</span>
              <span className="identity-company"><BriefcaseBusiness size={13} /> {profile.company || 'Add your company'}</span>
            </div>
            <button className="upload-button" type="button" onClick={() => uploadRef.current?.click()}>
              <Upload size={14} /> Update photo
            </button>
            <input ref={uploadRef} className="visually-hidden" type="file" accept="image/*" onChange={handleAvatarChange} aria-label="Upload profile photo" />
          </div>
          <div className="identity-note">
            <Sparkles size={15} />
            <p>Your details help PeopleGraph personalize lead insights and team recommendations.</p>
          </div>
        </section>

        <form className="profile-card personal-card" onSubmit={handleSave}>
          <div className="card-heading">
            <div>
              <h2>Personal information</h2>
              <p>Keep your contact and work details up to date.</p>
            </div>
            <span className="card-icon"><Settings2 size={17} /></span>
          </div>
          <div className="completion-box completion-box-inline">
            <div className="completion-copy">
              <div>
                <strong>Profile completeness</strong>
                <span>A complete profile helps create better connections.</span>
              </div>
              <b>{completion}%</b>
            </div>
            <div className="completion-track" role="progressbar" aria-label="Profile completeness" aria-valuenow={completion} aria-valuemin={0} aria-valuemax={100}>
              <span style={{ width: `${completion}%` }} />
            </div>
          </div>
          <div className="form-section-label">BASICS</div>
          <div className="profile-fields two-col">
            <ProfileField label="First name" id="firstName" value={profile.firstName} onChange={(value) => updateField('firstName', value)} required />
            <ProfileField label="Last name" id="lastName" value={profile.lastName} onChange={(value) => updateField('lastName', value)} required />
          </div>
          <ProfileField label="Work email" id="email" type="email" value={profile.email} onChange={(value) => updateField('email', value)} icon={<Mail size={15} />} required />
          <div className="form-section-label work-label">WORK DETAILS</div>
          <div className="profile-fields two-col">
            <ProfileField label="Job title" id="jobTitle" value={profile.jobTitle} onChange={(value) => updateField('jobTitle', value)} icon={<BriefcaseBusiness size={15} />} />
            <ProfileField label="Company" id="company" value={profile.company} onChange={(value) => updateField('company', value)} />
            <ProfileField label="Phone number" id="phone" type="tel" value={profile.phone} onChange={(value) => updateField('phone', value)} icon={<Phone size={15} />} />
            <ProfileField label="Location" id="location" value={profile.location} onChange={(value) => updateField('location', value)} icon={<MapPin size={15} />} />
          </div>
          <div className="profile-field">
            <label htmlFor="timezone">Timezone</label>
            <div className="select-wrap">
              <Globe2 size={15} />
              <select id="timezone" value={profile.timezone} onChange={(event) => updateField('timezone', event.target.value)}>
                <option>Pacific Time (PT)</option>
                <option>Mountain Time (MT)</option>
                <option>Central Time (CT)</option>
                <option>Eastern Time (ET)</option>
                <option>UTC</option>
              </select>
              <ChevronDown size={14} />
            </div>
          </div>
          <div className="profile-field bio-field">
            <label htmlFor="bio">About you <span>Optional</span></label>
            <textarea id="bio" value={profile.bio} maxLength={240} onChange={(event) => updateField('bio', event.target.value)} placeholder="Share a little about what you do and who you help..." rows={3} />
            <small>{profile.bio.length}/240</small>
          </div>
          <div className="profile-form-footer">
            <p role="status" className={saveMessage ? 'save-message' : 'save-message save-message-empty'}>
              {saveMessage ? <><Check size={14} />{saveMessage}</> : 'Changes are only saved in this preview.'}
            </p>
            <div className="form-actions">
              <button className="discard-button" type="button" onClick={handleDiscard} disabled={!hasChanges}>Discard</button>
              <button className="save-button" type="submit"><Save size={15} /> Save changes</button>
            </div>
          </div>
        </form>
      </div>

      <footer className="profile-footer">
        <span>PeopleGraph AI <span className="footer-dot">·</span> Profile settings</span>
        <a href="#security"><ShieldCheck size={13} /> Security &amp; privacy</a>
      </footer>
    </AppShell>
  );
}

function ProfileField({ label, id, value, onChange, type = 'text', icon, required = false }: { label: string; id: string; value: string; onChange: (value: string) => void; type?: string; icon?: ReactNode; required?: boolean }) {
  return (
    <div className="profile-field">
      <label htmlFor={id}>{label}</label>
      <div className={`profile-input-wrap ${icon ? 'profile-input-with-icon' : ''}`}>
        {icon}
        <input id={id} type={type} value={value} required={required} onChange={(event) => onChange(event.target.value)} />
      </div>
    </div>
  );
}
