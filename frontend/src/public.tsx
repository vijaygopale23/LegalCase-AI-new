import { ArrowDown, ArrowRight, ArrowUpRight, BookOpen, BriefcaseBusiness, Check, ChevronDown, CircleDot, FileSearch, Fingerprint, GitBranch, Layers3, ListChecks, LockKeyhole, Menu, MessageSquare, Network, PenLine, ReceiptText, ScanLine, UserRound, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Brand } from './ui'
import './landing.css'

const navigation = [['Home', 'home'], ['About', 'about'], ['For Citizens', 'for-citizens'], ['For Advocates', 'for-advocates'], ['How It Works', 'how'], ['Features', 'features']] as const
const citizenSteps = [
  ['Describe your problem', 'Write what happened in your own words.'],
  ['Create a case', 'Save your account in a private case workspace.'],
  ['Answer questions', 'Clarify the details that matter to this case.'],
  ['Upload documents', 'Add receipts, agreements or correspondence.'],
  ['Organize evidence', 'Check dates, disputed claims and missing records.'],
  ['Explore legal options', 'Review the resolution plan and its official sources.'],
  ['Prepare documents', 'Review a draft or case report before exporting it.'],
  ['Invite an advocate', 'Choose whether to share and select the records an advocate can see.'],
]
const advocateSteps = [
  ['Open a matter', 'Create an independent case or accept a scoped client invitation.'],
  ['Review documents', 'Inspect the text alongside its original location.'],
  ['Identify material facts', 'Separate assertions, documentary accounts and court findings.'],
  ['Analyze evidence', 'Compare each claim with the records available to you.'],
  ['Explore relationships', 'Expand evidence links and examine possible contradictions.'],
  ['Research the law', 'Inspect registered public sources and their coverage.'],
  ['Investigate the case', 'Record professional reviews and private notes.'],
  ['Prepare reports and drafts', 'Edit sections and review the saved revision for export.'],
  ['Collaborate with clients', 'Request evidence or send an update inside an accepted invitation.'],
]

const workspacePreviews = {
  citizen: [
    {
      label: 'Preparation',
      image: '/previews/citizen-preparation.webp',
      height: 568,
      description: 'A clarification asks for a diagnostic report or photographs. The checklist shows which records are still missing.',
    },
    {
      label: 'Evidence',
      image: '/previews/citizen-evidence.webp',
      height: 568,
      description: 'Supported facts about the purchase link back to the invoice page that records them.',
    },
  ],
  advocate: [
    {
      label: 'Mind Map',
      image: '/previews/advocate-map.webp',
      height: 641,
      description: 'The map connects the damage allegation to the inspection record that qualifies it.',
    },
    {
      label: 'Evidence Matrix',
      image: '/previews/advocate-matrix.webp',
      height: 553,
      description: 'The matrix places supporting records, possible opposing evidence and unresolved requirements side by side.',
    },
  ],
}

function WorkspacePreview({ role }: { role: keyof typeof workspacePreviews }) {
  const [selected, setSelected] = useState(0)
  const options = workspacePreviews[role]
  const preview = options[selected]
  return <figure className="workspace-preview" id={role + '-preview'} data-reveal>
    <div className="workspace-preview-controls" role="group" aria-label={role === 'citizen' ? 'Citizen workspace views' : 'Advocate workspace views'}>
      {options.map(({ label }, index) =>
        <button key={label} type="button" aria-pressed={selected === index} onClick={() => setSelected(index)}>{label}</button>
      )}
    </div>
    <div className="workspace-preview-image">
      <img key={preview.image} src={preview.image} alt="" width="960" height={preview.height} loading="lazy" decoding="async" />
    </div>
    <figcaption className="workspace-preview-caption" aria-live="polite">
      {options.map(({ label, description }, index) =>
        <span key={label} className={selected === index ? undefined : 'preview-caption-spacer'} aria-hidden={selected !== index}>{description}</span>
      )}
    </figcaption>
  </figure>
}

function Workflow({ advocate = false }: { advocate?: boolean }) {
  const steps = advocate ? advocateSteps : citizenSteps
  const [index, setIndex] = useState(0)
  const role = advocate ? 'advocate' : 'citizen'
  const Icon = advocate ? BriefcaseBusiness : UserRound
  return <section className={'journey ' + (advocate ? 'journey-reverse' : '')} id={'for-' + role + 's'} tabIndex={-1}>
    <div className="journey-copy" data-reveal><span className="editorial-label"><Icon size={15} /> For {role}s</span>
      <h3>{advocate ? 'Investigate the record.' : 'Build your case.'}</h3>
      <p>{advocate ? 'Move from a client file to a reasoned, source-linked review. Keep your professional notes private.' : 'Turn a difficult sequence of events into a clear account, an evidence checklist and a practical next step.'}</p>
      {advocate && <img className="journey-photo" loading="lazy" width="880" height="587" src="/consultation.webp" alt="Fictional advocate and client reviewing case documents together."/>}
      <Link className="text-link" to={'/' + role + '/register'}>Create {advocate ? 'an advocate' : 'a citizen'} account <ArrowUpRight size={17}/></Link>
    </div>
    <div className="journey-index" data-reveal>
      <div className="journey-meter" aria-hidden="true"><i style={{width: ((index + 1) / steps.length * 100) + '%'}} /></div>
      <ol>{steps.map(([title, detail], i) => <li key={title}>
        <button aria-expanded={index === i} aria-controls={role + '-step-' + i} onClick={() => setIndex(i)}><span className="journey-number">{String(i + 1).padStart(2, '0')}</span>{title}<ChevronDown size={16}/></button>
        <p id={role + '-step-' + i} hidden={index !== i}>{detail}</p>
      </li>)}</ol>
    </div>
    <WorkspacePreview role={role}/>
  </section>
}

const features: [LucideIcon, string, string, string][] = [
  [ScanLine, 'Document analysis', 'Trace a reading back to the page or passage it came from.', '/citizen/decoder'],
  [GitBranch, 'Evidence mapping', 'Follow the relationships between claims, documents and gaps.', '/advocate/cases'],
  [BookOpen, 'Legal research', 'Inspect public sources alongside case-specific questions.', '/advocate/research'],
  [MessageSquare, 'Legal Aid', 'Explore a question privately before opening a case.', '/citizen/legal-aid'],
  [PenLine, 'Drafting Studio', 'Prepare, edit and review a source-linked working draft.', '/advocate/drafting'],
  [LockKeyhole, 'Case collaboration', 'Exchange updates and evidence through a scoped invitation.', '/citizen/messages'],
]

function DocumentPreview() {
  return <div className="dossier" aria-label="Illustration of a fictional purchase receipt linked to a finding">
    <div className="dossier-frame"><span/><span/><span/><span/></div>
    <div className="paper-stack"><div className="sample-paper">
      <div className="paper-meta"><span>CASE FILE</span><span>EXHIBIT A</span></div>
      <ReceiptText size={26} strokeWidth={1.45}/><h2>Purchase receipt</h2>
      <p>Fictional consumer matter</p>
      <div className="paper-rule"/><div className="paper-row"><span>Document</span><b>Invoice</b></div>
      <div className="paper-row"><span>Item</span><b>Laptop</b></div>
      <div className="paper-row highlighted"><span>Amount paid</span><b>₹48,000</b></div>
      <div className="paper-lines"><i/><i/></div>
    </div></div>
    <div className="linked-finding"><span className="finding-symbol"><GitBranch size={21}/></span><div><small>Linked finding</small><strong>Purchase amount</strong></div><span className="finding-pin"/></div>
    <span className="dossier-caption">Illustrative case file</span>
  </div>
}

function EvidenceDiagram() {
  const records = [
    ['Receipt', 'The receipt records a payment of ₹48,000.', ReceiptText],
    ['Reported claim', 'The citizen reports that the laptop stopped working.', MessageSquare],
    ['Evidence gap', 'The repair outcome still needs a service record.', FileSearch],
  ] as const
  const [choice, setChoice] = useState(0)
  return <div className="evidence-diagram">
    <div className="diagram-title"><Network size={19}/> Evidence map</div>
    <div className="diagram-body"><div className="diagram-root"><Layers3 size={22}/>Laptop case</div>
      <svg aria-hidden="true" viewBox="0 0 70 160" preserveAspectRatio="none">{[
        'M0 80 H20 Q35 80 35 65 V35 Q35 25 50 25 H70',
        'M0 80 H70',
        'M0 80 H20 Q35 80 35 95 V125 Q35 135 50 135 H70',
      ].map((path, i) => <path key={path} d={path} pathLength="1" className={choice === i ? 'selected-link' : undefined}/>)}</svg>
      <div>{records.map(([name,, Icon], i) => <button key={name} aria-pressed={choice === i} onClick={() => setChoice(i)}><Icon size={16}/>{name}</button>)}</div>
    </div><p aria-live="polite">{records[choice][1]}</p>
  </div>
}

export function PublicHome() {
  const [menu, setMenu] = useState(false)
  const [login, setLogin] = useState(false)
  const [active, setActive] = useState('home')
  const page = useRef<HTMLDivElement>(null)
  const loginToggle = useRef<HTMLButtonElement>(null)
  const mobileToggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const el = page.current
    if (!el || !('IntersectionObserver' in window)) return
    const reveals = new IntersectionObserver(entries => entries.forEach(entry => {
      if (entry.isIntersecting) { entry.target.classList.add('revealed'); reveals.unobserve(entry.target) }
    }), { threshold: .08 })
    el.querySelectorAll('[data-reveal]').forEach(item => reveals.observe(item))
    const destinations = new Set<string>(navigation.map(([, id]) => id))
    const sections = Array.from(el.querySelectorAll<HTMLElement>('main[id], section[id]'))
      .filter(section => destinations.has(section.id))
    let frame = 0
    const updateActive = () => {
      frame = 0
      let current = 'home'
      for (const section of sections) {
        if (section.getBoundingClientRect().top > 100) break
        current = section.id
      }
      setActive(current)
    }
    const scheduleUpdate = () => { if (!frame) frame = requestAnimationFrame(updateActive) }
    scheduleUpdate()
    window.addEventListener('scroll', scheduleUpdate, { passive: true })
    window.addEventListener('resize', scheduleUpdate)
    return () => {
      reveals.disconnect()
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', scheduleUpdate)
      window.removeEventListener('resize', scheduleUpdate)
    }
  }, [])
  return <div className="landing" ref={page}>
    <a className="skip-link" href="#home">Skip to content</a>
    <header className="mast" onKeyDown={e => {
      if (e.key !== 'Escape') return
      if (login) loginToggle.current?.focus()
      if (menu) mobileToggle.current?.focus()
      setMenu(false)
      setLogin(false)
    }}>
      <div className="landing-width mast-inner"><Brand/>
        <button type="button" ref={mobileToggle} className="mobile-nav-trigger" aria-label={menu ? 'Close navigation' : 'Open navigation'} aria-expanded={menu} aria-controls="public-links" onClick={() => { setMenu(!menu); setLogin(false) }}>{menu ? <X/> : <Menu/>}</button>
        <nav id="public-links" aria-label="Main navigation" className={menu ? 'mast-links open' : 'mast-links'}>{navigation.map(([label, id]) => <a key={id} href={'#' + id} aria-current={active === id ? 'location' : undefined} onClick={() => {
          if (menu) document.getElementById(id)?.focus({ preventScroll: true })
          setMenu(false)
          setActive(id)
        }}>{label}</a>)}</nav>
        <div className="mast-actions"><div className="login-choice" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setLogin(false) }}>
          <button type="button" ref={loginToggle} aria-expanded={login} aria-controls="login-options" onClick={() => {setLogin(!login); setMenu(false)}}>Login <ChevronDown size={14}/></button>
          {login && <div id="login-options"><Link to="/citizen/login"><UserRound size={16}/> Citizen Login</Link><Link to="/advocate/login"><BriefcaseBusiness size={16}/> Advocate Login</Link></div>}
        </div><a className="button button-primary" href="#get-started">Get Started <ArrowUpRight size={15}/></a></div>
      </div>
    </header>
    <main id="home" tabIndex={-1}>
      <section className="cover"><img className="cover-photo" src="/courthouse.webp" width="1300" height="975" fetchPriority="high" alt=""/><div className="cover-grid"/>
        <div className="landing-width cover-inner">
          <div className="cover-copy"><p className="cover-label"><span/> Case intelligence for India</p><h1>Every case,<br/><em>in focus.</em></h1>
            <p className="cover-intro">Organize your documents, trace each claim to its source and prepare your next step in a private legal workspace.</p>
            <div className="cover-actions"><Link className="button button-primary" to="/citizen/login">Citizen portal <ArrowRight size={17}/></Link><Link className="button cover-secondary" to="/advocate/login">Advocate portal <ArrowUpRight size={17}/></Link></div>
          </div><figure className="cover-visual"><DocumentPreview/></figure>
        </div>
        <div className="landing-width cover-foot"><span><Fingerprint size={16}/> Private case workspaces</span><a href="#about">Explore the platform <ArrowDown size={14}/></a></div>
      </section>
      <section className="landing-width editorial" id="about" tabIndex={-1}><div data-reveal><span className="editorial-label"><CircleDot size={14}/> About LegalCase-AI</span><h2>The record behind<br/>the claim.</h2>
        <p>Citizens can collect scattered paperwork and see what evidence is still missing. Advocates can trace a disputed finding to its records, check the relevant public sources and ask for documents through a case invitation.</p>
        <p>Explore this fictional example to see how a source, a claim and a missing record fit together.</p></div><EvidenceDiagram/></section>
      <section className="capabilities" id="features" tabIndex={-1}><div className="landing-width"><div className="section-heading" data-reveal><span className="editorial-label"><Layers3 size={15}/> Platform features</span><h2>Tools for working a case.</h2></div>
        <div className="feature-index" data-reveal>{features.map(([Icon, title, detail, url]) => <Link to={url} key={title}><Icon size={23}/><h3>{title}</h3><p>{detail}</p><ArrowUpRight className="feature-go" size={17}/></Link>)}</div></div></section>
      <section className="landing-width journeys" id="how" tabIndex={-1}><div className="section-heading" data-reveal><span className="editorial-label"><ListChecks size={16}/> How it works</span><h2>Two ways to work.</h2></div><Workflow/><Workflow advocate/></section>
      <section className="privacy-band" id="privacy"><div className="landing-width privacy-layout"><div><LockKeyhole size={26}/><h2>Your case stays yours.</h2><p>Work independently, or invite a verified advocate and choose the records they can access.</p></div>
        <div>{[['Where are case records stored?', 'Case records and uploads are stored locally. Use fictional information in this academic project.'], ['When is Gemini used?', 'Eligible demo workflows ask for explicit fictional-data confirmation. The platform limits the material that can be sent.'], ['Does the platform provide legal advice?', 'LegalCase-AI provides educational information and preparation tools for selected Indian matters. Consult a qualified advocate for legal advice. You review and file documents yourself.']].map(([q,a])=><details key={q}><summary>{q}<ChevronDown size={16}/></summary><p>{a}</p></details>)}</div></div></section>
      <section id="get-started" className="landing-width start-strip"><div><span className="editorial-label"><Check size={15}/> Get started</span><h2>Open your workspace.</h2></div><div className="cover-actions"><Link className="button button-primary" to="/citizen/register">Citizen registration <ArrowRight size={16}/></Link><Link className="button button-outline" to="/advocate/register">Advocate registration <ArrowUpRight size={16}/></Link></div></section>
    </main><footer className="landing-footer"><div className="landing-width"><Brand/><p>Academic legal technology project for India</p><a href="#privacy">Privacy &amp; legal disclaimer</a></div></footer>
  </div>
}
