import { motion, useReducedMotion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { request } from './api'
import type { Account, PortalRole } from './api'
import { useCitizenSession } from './citizen-session'
import { CitizenSurface } from './citizen-ui'
import { SlideUp } from './components/motion'
import { useResource } from './resources'
import { useSession } from './session'
import { PageHeading, ResourceState } from './ui'
import { VerificationStatus } from './portal'
import { ActionFeedback, useAction } from './workbench/common'

type Profile = {
  account: Account; phone: string; language: string; location: string; practice: string;
  experience: number | null; introduction: string; has_image: boolean;
  enrolment_number: string | null; bar_council: string | null;
}
type Session = { current: boolean; expires_at: string }
const path = '/account/'
const readProfile = (signal: AbortSignal) => request<Profile>(path + 'profile', 'GET', undefined, signal)
const readSessions = (signal: AbortSignal) => request<Session[]>(path + 'sessions', 'GET', undefined, signal)
const primary = 'button button-primary w-fit'
const small = 'button button-outline button-small'

function ProfileForm({ value, role, onSaved }: { value: Profile; role: PortalRole; onSaved: (value: Profile) => void }) {
  const [name, setName] = useState(value.account.name)
  const [email, setEmail] = useState(value.account.email)
  const [enrolment, setEnrolment] = useState(value.enrolment_number ?? '')
  const [council, setCouncil] = useState(value.bar_council ?? '')
  const action = useAction()
  const professional = role === 'advocate'
  const sensitive = email.trim().toLowerCase() !== value.account.email ||
    (professional && (name.trim() !== value.account.name || enrolment.trim() !== value.enrolment_number || council.trim() !== value.bar_council))

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const fields = Object.fromEntries(data)
    if (professional) fields.experience = String(fields.experience ?? '')
    void action.run(async () => {
      const next = await request<Profile>(path + 'profile', 'PUT', {
        ...fields, ...(professional ? { experience: fields.experience === '' ? null : Number(fields.experience) } : {}),
      })
      onSaved(next)
    }, 'Profile changes saved.')
  }

  return <section className="panel detail-panel" id="settings-profile">
    <h2>{professional ? 'Professional profile' : 'Personal profile'}</h2>
    {professional && <p><VerificationStatus verified={value.account.verification_status === 'verified'}
      rejected={value.account.verification_status === 'rejected'} /></p>}
    {value.account.verification_reason && <p>{value.account.verification_reason}</p>}
    <ActionFeedback action={action} />
    <form className="form-stack" onSubmit={save}>
      <div className="form-columns">
        <label>Full name<input name="name" autoComplete="name" value={name} onChange={e => setName(e.target.value)} required maxLength={100} /></label>
        <label>Email address<input name="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required maxLength={254} /></label>
        <label>Phone number <span className="optional-label">Optional</span><input name="phone" type="tel" autoComplete="tel" defaultValue={value.phone} maxLength={35} /></label>
        {professional ? <label>Preferred language<select name="language" defaultValue={value.language}>
          <option value="auto">Use conversation language</option><option value="en">English</option><option value="hi">Hindi</option>
          <option value="mr">Marathi</option><option value="hinglish">Hinglish</option>
        </select></label> : null}
        <label>{professional ? 'Professional address' : 'Location'}<input name="location" autoComplete={professional ? 'street-address' : 'address-level2'}
          defaultValue={value.location} maxLength={300} /></label>
        {professional && <>
          <label>Bar Council<input name="bar_council" value={council} onChange={e => setCouncil(e.target.value)} required minLength={2} maxLength={120} /></label>
          <label>Enrolment number<input name="enrolment_number" value={enrolment} onChange={e => setEnrolment(e.target.value)} required minLength={3} maxLength={80} /></label>
          <label>Areas of practice<input name="practice" defaultValue={value.practice} maxLength={250} /></label>
          <label className="sm:col-span-2">Years of experience<input name="experience" type="number" min={0} max={80} defaultValue={value.experience ?? ''} /></label>
        </>}
      </div>
      {professional && <label>Professional introduction<textarea name="introduction" rows={3} defaultValue={value.introduction} maxLength={1500} /></label>}
      {sensitive && <>
        <label>Current password<input name="current_password" type="password" autoComplete="current-password" required maxLength={128} /></label>
        <p className="muted">{professional ? 'Changes to your name, email or enrolment details return your profile to manual review. Shared cases are unavailable during review.' :
          'Changing your login email signs out other sessions.'}</p>
      </>}
      <button className={primary} disabled={action.busy}>Save profile changes</button>
    </form>
  </section>
}

function Photo({ value }: { value: Profile }) {
  const [image, setImage] = useState(value.has_image)
  const [file, setFile] = useState<File>()
  const [revision, setRevision] = useState(0)
  const action = useAction()
  return <section className="panel detail-panel">
    <h2>Profile image</h2><ActionFeedback action={action} />
    {image && <img src={'/api/account/photo?v=' + revision} alt="Your profile" width={96} height={96}
      style={{ objectFit: 'cover', borderRadius: 8, marginBlock: '0.6rem' }} />}
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      if (file) void action.run(async () => {
        await request(path + 'photo', 'PUT', file)
        setImage(true); setFile(undefined); setRevision(previous => previous + 1)
      }, 'Profile image saved.')
    }}>
      <label>Choose a JPG or PNG up to 2 MB<input key={revision} type="file" accept="image/jpeg,image/png"
        onChange={event => setFile(event.target.files?.[0])} /></label>
      <div className="phase-actions">
        <button className={small} disabled={!file || action.busy}>Save profile image</button>
        {image && <button type="button" className={small} disabled={action.busy} onClick={() => void action.run(async () => {
          await request(path + 'photo', 'DELETE'); setImage(false)
        }, 'Profile image removed.')}>Remove image</button>}
      </div>
    </form>
  </section>
}

function Security({ revision }: { revision: number }) {
  const sessions = useResource(readSessions)
  const password = useAction()
  const revoke = useAction()
  const [confirmation, setConfirmation] = useState('')
  const [replacement, setReplacement] = useState('')
  function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    if (confirmation !== replacement) return
    void password.run(async () => {
      await request(path + 'password', 'PUT', { current_password: data.get('current_password'), new_password: replacement })
      form.reset(); setConfirmation(''); setReplacement(''); sessions.retry()
    }, 'Password changed. Other sessions were signed out.')
  }
  return <section className="panel detail-panel">
    <h2>Account security</h2><ActionFeedback action={password} />
    <form className="form-stack" onSubmit={change}>
      <label>Current password<input name="current_password" type="password" autoComplete="current-password" required maxLength={128} /></label>
      <div className="form-columns">
        <label>New password<input type="password" autoComplete="new-password" minLength={12} maxLength={128} required
          value={replacement} onChange={event => setReplacement(event.target.value)} /></label>
        <label>Confirm new password<input type="password" autoComplete="new-password" minLength={12} maxLength={128} required
          value={confirmation} onChange={event => setConfirmation(event.target.value)} /></label>
      </div>
      {confirmation && replacement !== confirmation && <p role="status">The new passwords must match.</p>}
      <button className={primary} disabled={password.busy || confirmation !== replacement}>Change password</button>
    </form>
    <div className="workspace-editor" key={revision}><h3>Active sessions</h3><ActionFeedback action={revoke} />
      {!sessions.data ? <ResourceState label="active sessions" error={sessions.error} retry={sessions.retry} /> :
        <ul className="professional-list">{sessions.data.map((item, index) => <li key={item.expires_at + index}>
          {item.current ? 'This session' : 'Other session'} · Expires {new Date(item.expires_at).toLocaleString()}
        </li>)}</ul>}
      <button className={small} disabled={revoke.busy || !sessions.data?.some(item => !item.current)}
        onClick={() => void revoke.run(async () => {
          await request(path + 'sessions/others', 'DELETE'); sessions.setData(items => items?.filter(item => item.current))
        }, 'Other sessions signed out.')}>Sign out from other sessions</button>
    </div>
  </section>
}

function CitizenPreferences({ value, update }: { value: Profile; update: (value: Profile) => void }) {
  const { largeText, setLargeText } = useCitizenSession()
  const action = useAction()
  return <div id="settings-preferences"><CitizenSurface title="Language and accessibility">
    <form className="form-stack" onSubmit={event => {
      event.preventDefault()
      const language = new FormData(event.currentTarget).get('language')
      void action.run(async () => update(await request<Profile>(path + 'profile/language', 'PUT', { language })), 'Language preference saved.')
    }}>
      <ActionFeedback action={action} />
      <label>Legal Aid conversation language<select name="language" defaultValue={value.language}>
        <option value="auto">Use conversation language</option><option value="en">English</option><option value="hi">Hindi</option>
        <option value="mr">Marathi</option><option value="hinglish">Hinglish</option>
      </select></label>
      <button className={small} disabled={action.busy} type="submit">Save language</button>
    </form>
    <label className="check-row cit-text-setting"><input type="checkbox" checked={largeText}
      onChange={event => setLargeText(event.target.checked)} /> Larger text on this device</label>
  </CitizenSurface></div>
}

type ProfessionalDetails = { jurisdiction: string; practice_areas: string[]; expertise: string[]; languages: string[];
  qualifications: string[]; accepts_requests: boolean; contact_preference: 'platform' | 'ask_after_acceptance' }
type ProfessionalSettings = { profile: ProfessionalDetails; practice_options: Record<string, string>; languages: string[]; review: string; reason: string; verification_material: boolean }
const loadProfessional = (signal: AbortSignal) => request<ProfessionalSettings>('/account/professional-profile', 'GET', undefined, signal)

function ProfessionalPreferences() {
  const resource = useResource(loadProfessional)
  const action = useAction()
  const verification = useAction()
  const { setAccount } = useSession()
  const value = resource.data
  return <section className="panel detail-panel" id="settings-practice"><h2>Practice and consultation availability</h2>
    {!value ? <ResourceState label="professional practice settings" error={resource.error} retry={resource.retry} /> :
      <form className="form-stack workspace-editor" onSubmit={event => {
        event.preventDefault()
        const fields = new FormData(event.currentTarget)
        const lines = (key: string) => String(fields.get(key)).split('\n').map(item => item.trim()).filter(Boolean)
        void action.run(async () => resource.setData(await request<ProfessionalSettings>('/account/professional-profile', 'PUT', {
          jurisdiction: fields.get('jurisdiction'), practice_areas: fields.getAll('area'), expertise: lines('expertise'),
          qualifications: lines('qualifications'), languages: fields.getAll('spoken'), accepts_requests: fields.has('available'), contact_preference: fields.get('contact'),
        })), 'Professional settings saved.')
      }}><ActionFeedback action={action} />
        <p>These are your declarations. LegalCase-AI records account review separately.</p>
        {value.reason && <p role="status">Administrator review · {value.review.replaceAll('_', ' ')}. {value.reason}</p>}
        <label>Practice jurisdiction<input name="jurisdiction" maxLength={120} defaultValue={value.profile.jurisdiction} /></label>
        <fieldset className="workspace-options"><legend>Practice areas</legend>{Object.entries(value.practice_options).map(([id, text]) =>
          <label key={id}><input type="checkbox" name="area" value={id} defaultChecked={value.profile.practice_areas.includes(id)} />{text}</label>)}</fieldset>
        <div className="form-columns"><label>Areas of expertise, one per line<textarea name="expertise" rows={3} maxLength={1200} defaultValue={value.profile.expertise.join('\n')} /></label>
          <label>Qualifications, one per line<textarea name="qualifications" rows={3} maxLength={800} defaultValue={value.profile.qualifications.join('\n')} /></label></div>
        <fieldset className="workspace-options"><legend>Languages</legend>{value.languages.map(item => <label key={item}><input type="checkbox" name="spoken" value={item}
          defaultChecked={value.profile.languages.includes(item)} />{item}</label>)}</fieldset>
        <label>Contact preference<select name="contact" defaultValue={value.profile.contact_preference}><option value="platform">Use case messages</option>
          <option value="ask_after_acceptance">Ask me after acceptance</option></select></label>
        <label className="check-row"><input type="checkbox" name="available" defaultChecked={value.profile.accepts_requests} /> Accept new connection requests</label>
        <button type="submit" className={small} disabled={action.busy}>Save professional settings</button>
      </form>}
    {value && <details className="professional-source"><summary>Verification material</summary>
      <p>Submit a PDF or image up to 2 MB for administrator review. It is available only to administrators and submitting a new record returns the account to pending verification.</p>
      <form className="form-stack" onSubmit={event => {
        event.preventDefault()
        const file = new FormData(event.currentTarget).get('verification')
        if (!(file instanceof File) || !file.size) return
        void verification.run(async () => {
          await request('/account/professional-profile/verification-material?' + new URLSearchParams({ name: file.name }), 'PUT', file)
          setAccount((await request<Profile>('/account/profile')).account); resource.retry()
        }, 'Verification record submitted.')
      }}><ActionFeedback action={verification} /><label>Verification record<input type="file" name="verification" accept=".pdf,.png,.jpg,.jpeg" required /></label>
        {value.verification_material && <p>A verification record is on file.</p>}
        <button className={small} type="submit" disabled={verification.busy}>Submit for administrator review</button></form>
    </details>}
  </section>
}

const professionalSections = [
  ['settings-profile', 'Professional profile'],
  ['settings-photo', 'Profile image'],
  ['settings-practice', 'Practice and availability'],
  ['settings-security', 'Password and sessions'],
  ['settings-privacy', 'Privacy and case access'],
]

function ProfessionalSettingsNav({ ready }: { ready: boolean }) {
  const [active, setActive] = useState('settings-profile')
  const nav = useRef<HTMLElement>(null)
  const reduceMotion = useReducedMotion()

  useEffect(() => {
    if (!ready) return
    const sections = nav.current?.parentElement?.querySelectorAll<HTMLElement>('[id^="settings-"]')
    if (!sections?.length) return
    const update = () => {
      let current = sections[0].id
      for (const section of sections) {
        if (section.getBoundingClientRect().top > 120) break
        current = section.id
      }
      setActive(current)
    }
    const observer = new IntersectionObserver(update, { rootMargin: '-120px 0px -55% 0px' })
    sections.forEach(section => observer.observe(section))
    update()
    return () => observer.disconnect()
  }, [ready])

  return <nav ref={nav} aria-label="Professional settings sections"
    className="sticky top-0 z-10 flex min-w-0 gap-2 overflow-x-auto rounded-xl border border-slate-200 bg-white p-2 lg:top-24 lg:flex-col lg:self-start">
    {professionalSections.map(([id, label]) => <a key={id} href={'#' + id}
      aria-current={active === id ? 'location' : undefined}
      className="text-link relative isolate shrink-0 whitespace-nowrap rounded-lg px-3 py-2 text-sm lg:whitespace-normal">
      {active === id && <motion.span aria-hidden="true" layoutId={reduceMotion ? undefined : 'professional-settings-pill'}
        className="absolute inset-0 -z-10 rounded-lg bg-blue-50"/>}
      {label}
    </a>)}
  </nav>
}

export function SettingsPage({ role }: { role: PortalRole }) {
  const resource = useResource(readProfile)
  const { setAccount } = useSession()
  const [revision, setRevision] = useState(0)
  const value = resource.data
  return <div className="phase-stack">
    {role === 'advocate' ? <SlideUp className="[&_h1]:!text-3xl lg:[&_h1]:!text-4xl"><PageHeading title="Settings" /></SlideUp> : <PageHeading title="Settings" />}
    {role === 'citizen' && <nav className="phase-actions cit-jump-links" aria-label="Settings sections">
      <a className="text-link" href="#settings-profile">Personal profile</a><a className="text-link" href="#settings-preferences">Language and accessibility</a>
      <a className="text-link" href="#settings-privacy">Privacy and case access</a><a className="text-link" href="#settings-security">Password and sessions</a>
    </nav>}
    <div className={role === 'advocate' ? 'grid min-w-0 gap-5 lg:grid-cols-[minmax(0,13rem)_minmax(0,1fr)]' : 'contents'}>
      {role === 'advocate' && <ProfessionalSettingsNav ready={Boolean(value)}/>}
      <div className={role === 'advocate' ? 'grid min-w-0 gap-6 [&_[id^=settings-]]:!scroll-mt-24 [&_.panel]:!min-w-0 [&_.panel]:!p-6 lg:[&_.panel]:!p-8 [&_h2]:!mb-3 [&_h2]:!text-lg [&_h2]:!font-semibold [&_h2]:!text-slate-900 lg:[&_h2]:!text-xl [&_.form-columns]:!gap-5 [&_label]:!text-sm [&_label]:!font-medium [&_label:focus-within]:!text-blue-700 [&_input:not([type=checkbox]):not([type=file])]:!h-11 [&_input]:!rounded-xl [&_select]:!h-11 [&_select]:!rounded-xl [&_textarea]:!rounded-xl [&_textarea[name=introduction]]:!min-h-[140px] [&_input[type=file]]:!w-full [&_input[type=file]]:!border-dashed [&_input[type=file]]:!p-4 [&_input:focus-visible]:ring-4 [&_input:focus-visible]:ring-blue-100 [&_button]:justify-self-start motion-safe:[&_button:enabled:hover]:-translate-y-0.5 motion-safe:[&_button:enabled]:transition-transform' : 'contents'}>
    {!value ? <ResourceState label="account settings" error={resource.error} retry={resource.retry} /> : <>
      <ProfileForm value={value} role={role} onSaved={next => {
        if (next.account.email !== value.account.email) setRevision(previous => previous + 1)
        resource.setData(next); setAccount(next.account)
      }} />
      <div id="settings-photo"><Photo value={value} /></div>
      {role === 'advocate' && <ProfessionalPreferences />}
      {role === 'citizen' && <CitizenPreferences value={value} update={resource.setData} />}
      {role === 'advocate' && <div id="settings-security"><Security key={revision} revision={revision} /></div>}
      <section className="panel detail-panel" id="settings-privacy"><h2>Privacy and case access</h2>
        <p>Case documents and settings stay in this installation. Optional external AI is limited to approved fictional inputs in development.</p>
        {role === 'citizen' ? <>
          <Link className={small} to="/citizen/find-advocate">Manage connected advocates and sharing</Link>
          <p className="muted">Revoking an invitation ends future access. Copies already downloaded remain outside the app.</p>
        </> : <>
          <Link className={small} to="/advocate/client-requests">Review shared case access</Link>
          <p className="muted">Case owners choose which information to share. Your professional assessments remain private unless you explicitly share an observation.</p>
        </>}
        <Link className="text-link" to={'/' + role + '/cases'}>Manage your case records</Link>
      </section>
      {role === 'citizen' && <div id="settings-security"><Security key={revision} revision={revision} /></div>}
    </>}
      </div>
    </div>
  </div>
}
