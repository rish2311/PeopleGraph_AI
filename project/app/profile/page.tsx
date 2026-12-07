'use client'

import { useMemo, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import Link from 'next/link'
import { ArrowDown, ArrowLeft, Bell, BriefcaseBusiness, Check, ChevronDown, CircleHelp, Globe2, LayoutDashboard, Mail, MapPin, Menu, Network, Phone, Save, Settings2, ShieldCheck, Sparkles, Upload, UserRound, Users, X } from 'lucide-react'

type Profile = {
  firstName: string
  lastName: string
  email: string
  jobTitle: string
  company: string
  phone: string
  location: string
  timezone: string
  bio: string
}

const initialProfile: Profile = {
  firstName: 'Jordan',
  lastName: 'Morgan',
  email: 'jordan@northstar.io',
  jobTitle: 'Growth Lead',
  company: 'Northstar Labs',
  phone: '+1 (415) 555-0138',
  location: 'San Francisco, CA',
  timezone: 'Pacific Time (PT)',
  bio: 'Building thoughtful growth systems and helping good teams find the right people to work with.',
}

const navigation = [
  { label: 'Overview', icon: LayoutDashboard, href: '#overview' },
  { label: 'People', icon: Users, href: '#people' },
  { label: 'Enrichment', icon: Sparkles, href: '#enrichment' },
  { label: 'Profile', icon: UserRound, href: '/profile', active: true },
]

export default function ProfilePage() {
  const [profile, setProfile] = useState(initialProfile)
  const [savedProfile, setSavedProfile] = useState(initialProfile)
  const [saveMessage, setSaveMessage] = useState('')
  const [avatar, setAvatar] = useState('')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const uploadRef = useRef<HTMLInputElement>(null)

  const completion = useMemo(() => {
    const fields: (keyof Profile)[] = ['firstName', 'lastName', 'email', 'jobTitle', 'company', 'phone', 'location', 'timezone', 'bio']
    return Math.round((fields.filter((field) => profile[field].trim().length > 0).length / fields.length) * 100)
  }, [profile])

  function updateField(field: keyof Profile, value: string) {
    setProfile((current) => ({ ...current, [field]: value }))
    setSaveMessage('')
  }

  function handleAvatarChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) setAvatar(URL.createObjectURL(file))
  }

  function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSavedProfile(profile)
    setSaveMessage('Profile changes saved for this preview.')
  }

  function handleDiscard() {
    setProfile(savedProfile)
    setSaveMessage('')
  }

  const initials = `${profile.firstName[0] ?? ''}${profile.lastName[0] ?? ''}`.toUpperCase()
  const hasChanges = JSON.stringify(profile) !== JSON.stringify(savedProfile)

  return (
    <main className="profile-app">
      <aside className={`app-sidebar ${mobileNavOpen ? 'app-sidebar-open' : ''}`}>
        <div className="sidebar-brand"><div className="brand-mark"><Network size={18} /></div><span>PeopleGraph <b>AI</b></span><button className="sidebar-close" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation"><X size={18} /></button></div>
        <div className="workspace-switch"><div className="workspace-avatar">N</div><div className="workspace-label"><strong>Northstar Labs</strong><span>Growth workspace</span></div><ChevronDown size={15} /></div>
        <div className="nav-section-label">WORKSPACE</div>
        <nav className="app-nav" aria-label="Main navigation">
          {navigation.map(({ label, icon: Icon, href, active }) => (
            <Link key={label} href={href} className={`app-nav-link ${active ? 'app-nav-active' : ''}`} aria-current={active ? 'page' : undefined}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>{label === 'People' && <span className="nav-count">24</span>}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <Link href="#settings" className="app-nav-link"><Settings2 size={17} strokeWidth={1.8} /><span>Settings</span></Link>
          <Link href="#help" className="app-nav-link"><CircleHelp size={17} strokeWidth={1.8} /><span>Help center</span></Link>
          <div className="sidebar-user"><div className="sidebar-avatar">{initials || 'JM'}</div><div className="sidebar-user-copy"><strong>{profile.firstName} {profile.lastName}</strong><span>{profile.email}</span></div><button aria-label="Account options"><ArrowDown size={14} /></button></div>
        </div>
      </aside>
      {mobileNavOpen && <button className="sidebar-backdrop" onClick={() => setMobileNavOpen(false)} aria-label="Close menu" />}

      <section className="profile-main">
        <header className="profile-topbar">
          <button className="mobile-menu-button" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="breadcrumbs"><span>Workspace</span><span className="breadcrumb-slash">/</span><strong>My profile</strong></div>
          <div className="topbar-actions"><button className="icon-button" aria-label="Notifications"><Bell size={17} /><span /></button><span className="topbar-divider" /><button className="topbar-avatar" aria-label="Your account">{initials || 'JM'}</button></div>
        </header>

        <div className="profile-content">
          <Link href="/" className="back-link"><ArrowLeft size={15} /> Back to sign in</Link>
          <div className="profile-heading-row"><div><div className="page-eyebrow"><span /> ACCOUNT SETTINGS</div><h1>Your profile</h1><p>Manage the details your team sees across PeopleGraph.</p></div><div className="profile-private"><ShieldCheck size={15} /> Only visible to your workspace</div></div>

          <div className="profile-layout">
            <section className="profile-card identity-card" aria-labelledby="identity-title">
              <div className="card-heading"><div><h2 id="identity-title">Profile identity</h2><p>Make it easy for your team to know you.</p></div><span className="card-icon"><UserRound size={17} /></span></div>
              <div className="identity-block"><div className="large-avatar">{avatar ? <img src={avatar} alt="Your profile" /> : initials || 'JM'}<span className="avatar-presence" /></div><div className="identity-copy"><strong>{profile.firstName} {profile.lastName}</strong><span>{profile.jobTitle || 'Add your role'}</span><span className="identity-company"><BriefcaseBusiness size={13} /> {profile.company || 'Add your company'}</span></div><button className="upload-button" type="button" onClick={() => uploadRef.current?.click()}><Upload size={14} /> Update photo</button><input ref={uploadRef} className="visually-hidden" type="file" accept="image/*" onChange={handleAvatarChange} aria-label="Upload profile photo" /></div>
              <div className="completion-box"><div className="completion-copy"><div><strong>Profile completeness</strong><span>A complete profile helps create better connections.</span></div><b>{completion}%</b></div><div className="completion-track" role="progressbar" aria-label="Profile completeness" aria-valuenow={completion} aria-valuemin={0} aria-valuemax={100}><span style={{ width: `${completion}%` }} /></div></div>
              <div className="identity-note"><Sparkles size={15} /><p>Your details help PeopleGraph personalize lead insights and team recommendations.</p></div>
            </section>

            <form className="profile-card personal-card" onSubmit={handleSave}>
              <div className="card-heading"><div><h2>Personal information</h2><p>Keep your contact and work details up to date.</p></div><span className="card-icon"><Settings2 size={17} /></span></div>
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
              <div className="profile-field"><label htmlFor="timezone">Timezone</label><div className="select-wrap"><Globe2 size={15} /><select id="timezone" value={profile.timezone} onChange={(event) => updateField('timezone', event.target.value)}><option>Pacific Time (PT)</option><option>Mountain Time (MT)</option><option>Central Time (CT)</option><option>Eastern Time (ET)</option><option>UTC</option></select><ChevronDown size={14} /></div></div>
              <div className="profile-field bio-field"><label htmlFor="bio">About you <span>Optional</span></label><textarea id="bio" value={profile.bio} maxLength={240} onChange={(event) => updateField('bio', event.target.value)} placeholder="Share a little about what you do and who you help..." rows={3} /><small>{profile.bio.length}/240</small></div>
              <div className="profile-form-footer"><p role="status" className={saveMessage ? 'save-message' : 'save-message save-message-empty'}>{saveMessage ? <><Check size={14} />{saveMessage}</> : 'Changes are only saved in this preview.'}</p><div className="form-actions"><button className="discard-button" type="button" onClick={handleDiscard} disabled={!hasChanges}>Discard</button><button className="save-button" type="submit"><Save size={15} /> Save changes</button></div></div>
            </form>
          </div>
          <footer className="profile-footer"><span>PeopleGraph AI <span className="footer-dot">·</span> Profile settings</span><a href="#security"><ShieldCheck size={13} /> Security &amp; privacy</a></footer>
        </div>
      </section>
    </main>
  )
}

function ProfileField({ label, id, value, onChange, type = 'text', icon, required = false }: { label: string; id: string; value: string; onChange: (value: string) => void; type?: string; icon?: ReactNode; required?: boolean }) {
  return <div className="profile-field"><label htmlFor={id}>{label}</label><div className={`profile-input-wrap ${icon ? 'profile-input-with-icon' : ''}`}>{icon}{<input id={id} type={type} value={value} required={required} onChange={(event) => onChange(event.target.value)} />}</div></div>
}
