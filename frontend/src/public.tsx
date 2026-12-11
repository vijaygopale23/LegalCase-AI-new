import { ArrowDown, ArrowRight, ArrowUpRight, BookOpen, BriefcaseBusiness, Check, ChevronDown, CircleDot, FileSearch, Fingerprint, GitBranch, Layers3, ListChecks, LockKeyhole, Menu, MessageSquare, Network, PenLine, ReceiptText, ScanLine, UserRound, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { PointerEvent as ReactPointerEvent, RefObject } from 'react'
import { animate, motion, useInView, useMotionTemplate, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform } from 'motion/react'
import type { MotionStyle, MotionValue } from 'motion/react'
import { Link } from 'react-router-dom'
import { Brand } from './ui'
import './landing.css'

const navigation = [['Home', 'home'], ['About', 'about'], ['For Citizens', 'for-citizens'], ['For Advocates', 'for-advocates'], ['How It Works', 'how'], ['Features', 'features']] as const
const landingContainer = 'mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-10'
const landingSpacing = 'py-20 md:py-28'
const editorialColumns = 'grid !grid-cols-1 items-center gap-12 md:!grid-cols-2 lg:gap-16'
const balancedColumns = 'grid grid-cols-1 items-stretch gap-10 lg:grid-cols-2 lg:gap-16'
const landingAnchor = '!scroll-mt-[var(--nav-h)] lg:snap-start'
const landingScreen = 'flex flex-col justify-center py-10 lg:min-h-[calc(100dvh-var(--nav-h))] lg:py-8'
const visualColumn = 'flex h-full min-w-0 flex-col justify-center gap-4 overflow-hidden rounded-2xl border border-slate-200 p-4 shadow-sm lg:min-h-[420px]'

function LegalImage({ src, alt }: { src: string; alt: string }) {
  const reduceMotion = useReducedMotion()
  return <div className="aspect-video w-full shrink-0 overflow-hidden rounded-2xl border border-slate-200 shadow-sm lg:aspect-[2/1] lg:max-h-[28vh]">
    <motion.img src={src} alt={alt} loading="lazy" decoding="async" className="h-full w-full object-cover"
      initial={reduceMotion ? false : { scale: 1.06 }}
      whileInView={{ scale: 1 }} viewport={{ once: true }}
      whileHover={reduceMotion ? undefined : { scale: 1.03 }}
      transition={{ duration: reduceMotion ? 0 : 0.55 }}/>
  </div>
}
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
  return <figure className="workspace-preview w-full !rounded-2xl border border-slate-200 shadow-sm lg:max-h-[42vh]" id={role + '-preview'} data-reveal>
    <div aria-hidden="true" className="flex gap-1.5 border-b border-slate-200 bg-slate-50 px-4 py-3">
      <span className="h-1.5 w-1.5 rounded-full bg-slate-300"/>
      <span className="h-1.5 w-1.5 rounded-full bg-slate-300"/>
      <span className="h-1.5 w-1.5 rounded-full bg-slate-300"/>
    </div>
    <div className="workspace-preview-controls" role="group" aria-label={role === 'citizen' ? 'Citizen workspace views' : 'Advocate workspace views'}>
      {options.map(({ label }, index) =>
        <button key={label} type="button" aria-pressed={selected === index} onClick={() => setSelected(index)}>{label}</button>
      )}
    </div>
    <div className="workspace-preview-image lg:!block lg:!aspect-auto lg:h-[18vh] lg:!overflow-hidden lg:!p-0">
      <img key={preview.image} src={preview.image} alt={preview.label + ' screen from the fictional laptop case'} width="960" height={preview.height}
        loading="lazy" decoding="async" className="!object-contain object-top lg:!h-auto lg:!object-cover"/>
    </div>
    <figcaption className="workspace-preview-caption !px-4 !py-3" aria-live="polite">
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
  return <section className={landingAnchor + ' journey !flex !flex-col !justify-center !py-10 lg:!py-8 ' +
      (advocate ? 'lg:min-h-[calc(100dvh-var(--nav-h))]' : 'lg:flex-1')}
    id={'for-' + role + 's'} tabIndex={-1}>
    <div className={balancedColumns + ' lg:!gap-6'}>
    <div className={'flex min-w-0 flex-col justify-center gap-6 lg:gap-3 ' + (advocate ? '' : 'lg:col-start-2 lg:row-start-1')}>
    <div className="journey-copy ![grid-area:auto]" data-reveal><span className="editorial-label"><Icon size={15} /> For {role}s</span>
      <h3>{advocate ? 'Investigate the record.' : 'Build your case.'}</h3>
      <p>{advocate ? 'Move from a client file to a reasoned, source-linked review. Keep your professional notes private.' : 'Turn a difficult sequence of events into a clear account, an evidence checklist and a practical next step.'}</p>
      <Link className="text-link" to={'/' + role + '/register'}>Create {advocate ? 'an advocate' : 'a citizen'} account <ArrowUpRight size={17}/></Link>
    </div>
    <div className="journey-index h-fit w-full ![grid-area:auto] lg:!p-3" data-reveal>
      <div className="journey-meter" aria-hidden="true"><i style={{width: ((index + 1) / steps.length * 100) + '%'}} /></div>
      <ol>{steps.map(([title, detail], i) => <li key={title}>
        <button className="lg:!min-h-0 lg:!py-1 lg:!text-sm lg:[&_.journey-number]:!h-5" aria-expanded={index === i} aria-controls={role + '-step-' + i} onClick={() => setIndex(i)}><span className="journey-number">{String(i + 1).padStart(2, '0')}</span>{title}<ChevronDown size={16}/></button>
        <p className="lg:max-h-[8dvh] lg:overflow-y-auto lg:!pb-1" id={role + '-step-' + i} hidden={index !== i}>{detail}</p>
      </li>)}</ol>
    </div>
    </div>
    <div className={visualColumn + ' lg:!min-h-0 lg:gap-2 lg:p-2' + (advocate ? '' : ' lg:col-start-1 lg:row-start-1')}>
      {advocate
        ? <LegalImage src="/consultation.webp" alt="Fictional advocate and client reviewing case documents together."/>
        : <LegalImage src="/images/documents-desk.jpg" alt="Case papers and a balance scale on a desk"/>}
      <WorkspacePreview role={role}/>
    </div>
    </div>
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

const heroEase = [0.22, 1, 0.36, 1] as const
const headingEnd = 0.7 + 3 * 0.08
const buttonSpring = { type: 'spring', stiffness: 300, damping: 24 } as const
const tiltSpring = { stiffness: 170, damping: 22 }
const hoverQuery = '(hover: hover) and (pointer: fine)'

function useHeroLoop(frames: number[], duration: number, enabled: boolean, inView: boolean, delay = 0) {
  const value = useMotionValue(frames[0])
  const playback = useRef<ReturnType<typeof animate> | null>(null)
  useEffect(() => {
    if (!enabled) return
    value.set(frames[0])
    const loop = animate(value, frames, { duration, delay, ease: 'easeInOut', repeat: Infinity })
    loop.pause()
    playback.current = loop
    return () => { loop.stop(); playback.current = null }
  }, [delay, duration, enabled, frames, value])
  useEffect(() => {
    if (inView) playback.current?.play()
    else playback.current?.pause()
  }, [enabled, inView])
  return value
}

const floatFrames = [0, -8, 0]
const chipFrames = [0, 5, 0]
const ringFrames = [0, 1]
const sweepFrames = [0, 1, 1, 1, 1, 1]
const zoomFrames = [1.05, 1.12, 1.05]
const gridFrames = [0, 14, 0]
const arrowFrames = [0, 4, 0]
const fingerprintFrames = [0.6, 1, 0.6]

function ShineLayer({ progress, index }: { progress: MotionValue<number>; index: number }) {
  const peak = (index + 1) / 7
  const opacity = useTransform(progress, [peak - 1 / 7, peak, peak + 1 / 7], [0, 0.46, 0])
  return <motion.span
    aria-hidden="true"
    className="pointer-events-none absolute inset-0 before:block before:bg-[image:var(--sweep)] before:bg-clip-text before:text-transparent before:content-[attr(data-phrase)]"
    data-phrase="in focus."
    style={{ opacity, '--sweep': `linear-gradient(110deg, transparent ${index * 20 - 20}%, white ${index * 20}%, transparent ${index * 20 + 20}%)` } as MotionStyle}
  />
}

function HeroHeading({ enabled, inView }: { enabled: boolean; inView: boolean }) {
  const sweep = useHeroLoop(sweepFrames, 6, enabled, inView, headingEnd)
  const word = (text: string, index: number) => <motion.span
    className="inline-block"
    aria-hidden="true"
    initial={enabled ? { opacity: 0, y: 24, filter: 'blur(10px)' } : false}
    animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
    transition={enabled ? { duration: 0.7, delay: index * 0.08, ease: heroEase } : { duration: 0 }}
  >{text}</motion.span>

  return <h1 aria-label="Every case, in focus." className="!animate-none">
    {word('Every', 0)}{' '}{word('case,', 1)}<br/>
    <em className="relative">{word('in', 2)}{' '}{word('focus.', 3)}
      {enabled && Array.from({ length: 6 }, (_, index) => <ShineLayer key={index} progress={sweep} index={index}/>)}
    </em>
  </h1>
}

const MotionPortalLink = motion.create(Link)

function HeroPortalButton({ advocate = false, enabled, finePointer }: { advocate?: boolean; enabled: boolean; finePointer: boolean }) {
  const magneticX = useMotionValue(0)
  const magneticY = useMotionValue(0)
  const hoverY = useMotionValue(0)
  const entranceY = useMotionValue(enabled ? 20 : 0)
  const opacity = useMotionValue(enabled ? 0 : 1)
  const pressedScale = useMotionValue(1)
  const [hovered, setHovered] = useState(false)
  const x = useSpring(magneticX, buttonSpring)
  const pointerY = useSpring(useTransform(() => magneticY.get() + hoverY.get()), buttonSpring)
  const y = useTransform(() => pointerY.get() + entranceY.get())
  const scale = useSpring(pressedScale, buttonSpring)
  const interactive = enabled && finePointer
  const highlighted = interactive && hovered

  function resetMagnet() {
    setHovered(false)
    magneticX.set(0)
    magneticY.set(0)
    hoverY.set(0)
    pressedScale.set(1)
  }

  useEffect(() => {
    if (!enabled) {
      opacity.jump(1)
      entranceY.jump(0)
      return
    }
    const timing = { duration: 0.42, delay: headingEnd + (advocate ? 0.24 : 0.12), ease: heroEase }
    const fade = animate(opacity, 1, timing)
    const slide = animate(entranceY, 0, timing)
    return () => { fade.stop(); slide.stop() }
  }, [advocate, enabled, entranceY, opacity])

  useEffect(() => {
    if (!interactive) {
      magneticX.jump(0)
      magneticY.jump(0)
      hoverY.jump(0)
      pressedScale.jump(1)
    }
  }, [interactive, magneticX, magneticY, hoverY, pressedScale])

  function moveMagnet(event: ReactPointerEvent<HTMLAnchorElement>) {
    if (event.pointerType !== 'mouse') return
    setHovered(true)
    hoverY.set(-2)
    if (!event.buttons) pressedScale.set(1.02)
    const bounds = event.currentTarget.getBoundingClientRect()
    const offsetX = event.clientX - bounds.left - bounds.width / 2
    const offsetY = event.clientY - bounds.top - bounds.height / 2
    const strength = Math.min(0.18, 6 / Math.max(1, Math.hypot(offsetX, offsetY)))
    magneticX.set(offsetX * strength)
    magneticY.set(offsetY * strength)
  }

  return <MotionPortalLink
    className={advocate ? 'button cover-secondary relative' : 'button button-primary relative'}
    to={advocate ? '/advocate/login' : '/citizen/login'}
    style={enabled ? { opacity, x, y, scale } : { transform: 'none' }}
    onTapStart={enabled ? () => pressedScale.set(0.98) : undefined}
    onTap={enabled ? () => pressedScale.set(highlighted ? 1.02 : 1) : undefined}
    onTapCancel={enabled ? () => pressedScale.set(highlighted ? 1.02 : 1) : undefined}
    onPointerMove={interactive ? moveMagnet : undefined}
    onPointerLeave={interactive ? resetMagnet : undefined}
    onPointerCancel={interactive ? resetMagnet : undefined}
  >
    {advocate ? 'Advocate portal' : 'Citizen portal'}{' '}
    {enabled && <motion.span
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 rounded-[inherit]"
      style={{ boxShadow: advocate ? '0 5px 18px #263d6270' : '0 5px 18px #2563eb70' }}
      initial={{ opacity: 0 }}
      animate={{ opacity: highlighted ? 1 : 0 }}
      transition={{ duration: 0.2 }}
    />}
    {highlighted && !advocate && <span aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]">
      <motion.span
        className="absolute inset-y-0 left-0 w-1/3 -skew-x-12 bg-gradient-to-r from-transparent via-white/25 to-transparent"
        initial={{ x: '-150%', opacity: 0 }}
        animate={{ x: '340%', opacity: [0, 1, 0] }}
        transition={{ duration: 0.48 }}
      />
    </span>}
    <motion.span className="inline-flex" initial={false}
      animate={{ x: highlighted ? 4 : 0, y: highlighted && advocate ? -4 : 0 }}
      transition={interactive ? buttonSpring : { duration: 0 }}>
      {advocate ? <ArrowUpRight size={17}/> : <ArrowRight size={17}/>}
    </motion.span>
  </MotionPortalLink>
}

function HeroBackground({ target, enabled, inView }: { target: RefObject<HTMLElement | null>; enabled: boolean; inView: boolean }) {
  const zoom = useHeroLoop(zoomFrames, 40, enabled, inView)
  const drift = useHeroLoop(gridFrames, 30, enabled, inView)
  const { scrollYProgress } = useScroll({ target, offset: ['start end', 'end start'] })
  const y = useTransform(scrollYProgress, [0, 1], [20, -20])
  const scale = useTransform(() => Math.max(zoom.get(), 1 + 2 * Math.abs(y.get()) / (target.current?.clientHeight || 500)))
  return <>
    <motion.img className="cover-photo !animate-none object-cover" src="/images/hero-courthouse.jpg" width="1170" height="780" fetchPriority="high" alt="Sandstone courthouse facade with a central dome"
      style={enabled ? { y, scale, willChange: 'transform' } : undefined}/>
    <div className="cover-grid before:!animate-none after:!animate-none"/>
    <motion.div aria-hidden="true" className="pointer-events-none absolute -inset-4 -z-[1]"
      style={{ x: enabled ? drift : 0, opacity: 0.08, backgroundImage: 'radial-gradient(circle, #fff 1px, transparent 1px)', backgroundSize: '16px 16px' }}/>
  </>
}

const MotionFingerprint = motion.create(Fingerprint)
const MotionArrowDown = motion.create(ArrowDown)

function LandingHero() {
  const target = useRef<HTMLElement>(null)
  const enabled = !useReducedMotion()
  const inView = useInView(target)
  const [finePointer, setFinePointer] = useState(false)
  const arrowY = useHeroLoop(arrowFrames, 1.6, enabled, inView)
  const fingerprintOpacity = useHeroLoop(fingerprintFrames, 3, enabled, inView)

  useEffect(() => {
    const query = window.matchMedia(hoverQuery)
    const update = () => setFinePointer(query.matches)
    update()
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])

  return <section className="cover flex flex-col justify-center lg:min-h-[calc(100dvh-var(--nav-h))]" ref={target}>
    <HeroBackground target={target} enabled={enabled} inView={inView}/>
    <div className="landing-width cover-inner lg:!py-8">
      <div className="cover-copy">
        <p className="cover-label">
          <motion.span aria-hidden="true" className="origin-left" initial={enabled ? { scaleX: 0 } : false}
            animate={{ scaleX: 1 }} transition={{ duration: enabled ? 0.6 : 0, ease: heroEase }}/>
          <motion.span className="!h-auto !w-auto !bg-transparent" initial={enabled ? { opacity: 0, x: -10 } : false}
            animate={{ opacity: 1, x: 0 }} transition={enabled ? { duration: 0.35, delay: 0.6, ease: heroEase } : { duration: 0 }}>
            Case intelligence for India
          </motion.span>
        </p>
        <HeroHeading enabled={enabled} inView={inView}/>
        <motion.p className="cover-intro" initial={enabled ? { opacity: 0, y: 20 } : false}
          animate={{ opacity: 1, y: 0 }} transition={enabled ? { duration: 0.42, delay: headingEnd, ease: heroEase } : { duration: 0 }}>
          Organize your documents, trace each claim to its source and prepare your next step in a private legal workspace.
        </motion.p>
        <div className="cover-actions">
          <HeroPortalButton enabled={enabled} finePointer={finePointer}/>
          <HeroPortalButton advocate enabled={enabled} finePointer={finePointer}/>
        </div>
      </div>
      <motion.figure className="cover-visual !animate-none" initial={enabled ? { opacity: 0, x: 40, scale: 0.94 } : false}
        animate={{ opacity: 1, x: 0, scale: 1 }} transition={enabled ? { duration: 0.9, delay: 0.3, ease: heroEase } : { duration: 0 }}>
        <DocumentPreview enabled={enabled} inView={inView} finePointer={finePointer}/>
      </motion.figure>
    </div>
    <div className="landing-width cover-foot relative !border-t-transparent">
      <motion.div aria-hidden="true" className="pointer-events-none absolute -top-px left-0 right-0 h-px origin-left bg-[#ffffff30]"
        initial={enabled ? { scaleX: 0 } : false} animate={{ scaleX: 1 }}
        transition={{ duration: enabled ? 0.8 : 0, ease: heroEase }}/>
      <span><MotionFingerprint size={16} style={{ opacity: enabled ? fingerprintOpacity : 1 }}/> Private case workspaces</span>
      <a href="#about">Explore the platform <MotionArrowDown size={14} style={{ y: enabled ? arrowY : 0 }}/></a>
    </div>
  </section>
}

function DocumentPreview({ enabled, inView, finePointer }: { enabled: boolean; inView: boolean; finePointer: boolean }) {
  const float = useHeroLoop(floatFrames, 6, enabled, inView, 1.2)
  const chipFloat = useHeroLoop(chipFrames, 4, enabled, inView, 1.5)
  const chipTranslate = useMotionTemplate`0px ${chipFloat}px`
  const ring = useHeroLoop(ringFrames, 2, enabled, inView, 1)
  const ringScale = useTransform(ring, [0, 1], [1, 1.6])
  const ringOpacity = useTransform(ring, [0, 1], [0.55, 0])
  const pointerX = useMotionValue(0)
  const pointerY = useMotionValue(0)
  const rotateX = useSpring(useTransform(pointerY, [-0.5, 0.5], [6, -6]), tiltSpring)
  const rotateY = useSpring(useTransform(pointerX, [-0.5, 0.5], [-6, 6]), tiltSpring)
  const lightX = useSpring(useTransform(pointerX, [-0.5, 0.5], [-160, 160]), tiltSpring)
  const lightY = useSpring(useTransform(pointerY, [-0.5, 0.5], [-120, 120]), tiltSpring)
  const reflection = useMotionValue(0)
  const reflectionOpacity = useSpring(reflection, tiltSpring)
  const interactive = enabled && finePointer && inView

  useEffect(() => {
    if (interactive) return
    pointerX.jump(0)
    pointerY.jump(0)
    reflection.jump(0)
  }, [interactive, pointerX, pointerY, reflection])

  function pointAtCard(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.pointerType !== 'mouse') return
    const bounds = event.currentTarget.getBoundingClientRect()
    pointerX.set((event.clientX - bounds.left) / bounds.width - 0.5)
    pointerY.set((event.clientY - bounds.top) / bounds.height - 0.5)
    reflection.set(0.12)
  }

  function resetCard() {
    pointerX.set(0)
    pointerY.set(0)
    reflection.set(0)
  }

  return <div className="relative" onPointerMove={interactive ? pointAtCard : undefined}
    onPointerLeave={resetCard} onPointerCancel={resetCard}>
    <motion.div className="dossier" aria-label="Illustration of a fictional purchase receipt linked to a finding"
      style={enabled ? {
        y: float, rotateX: interactive ? rotateX : 0, rotateY: interactive ? rotateY : 0,
        transformPerspective: interactive ? 1000 : undefined, willChange: 'transform',
      } : undefined}>
    <div className="dossier-frame">{['top left', 'top right', 'bottom left', 'bottom right'].map((origin, index) =>
      <motion.span key={origin} style={{ transformOrigin: origin }} initial={enabled ? { scale: 0 } : false}
        animate={{ scale: 1 }} transition={{ duration: enabled ? 0.6 : 0, delay: enabled ? 1.2 + index * 0.1 : 0, ease: heroEase }}/>
    )}</div>
    <div className="paper-stack !animate-none"><div className="sample-paper">
      <div className="paper-meta"><span>CASE FILE</span><span>EXHIBIT A</span></div>
      <ReceiptText size={26} strokeWidth={1.45}/><h2>Purchase receipt</h2>
      <p>Fictional consumer matter</p>
      <div className="paper-rule"/><div className="paper-row"><span>Document</span><b>Invoice</b></div>
      <div className="paper-row"><span>Item</span><b>Laptop</b></div>
      <div className="paper-row highlighted"><span>Amount paid</span><b>₹48,000</b></div>
      <div className="paper-lines"><i/><i/></div>
      {interactive && <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]">
        <motion.div className="absolute -inset-12 bg-[radial-gradient(ellipse_at_center,white,transparent_65%)]"
          style={{ x: lightX, y: lightY, opacity: reflectionOpacity }}/>
      </div>}
    </div></div>
    <motion.div className="linked-finding !animate-none" style={enabled ? { translate: chipTranslate } : undefined}
      initial={enabled ? { opacity: 0, scale: 0.8, y: 12 } : false} animate={{ opacity: 1, scale: 1, y: 0 }}
      transition={enabled ? { type: 'spring', stiffness: 260, damping: 20, delay: 1 } : { duration: 0 }}>
      <span className="finding-symbol"><GitBranch size={21}/></span>
      <div><small>Linked finding</small><strong>Purchase amount</strong></div>
      <span className="finding-pin relative">
        {enabled && <motion.span aria-hidden="true" className="pointer-events-none absolute inset-0 rounded-full border border-current text-[#88beff]"
          style={{ scale: ringScale, opacity: ringOpacity }}/>}
      </span>
    </motion.div>
    <motion.span className="dossier-caption" initial={enabled ? { opacity: 0 } : false}
      animate={{ opacity: 1 }} transition={{ duration: enabled ? 0.4 : 0, delay: enabled ? 2.1 : 0 }}>
      Illustrative case file
    </motion.span>
    </motion.div>
  </div>
}

function EvidenceDiagram() {
  const records = [
    ['Receipt', 'The receipt records a payment of ₹48,000.', ReceiptText],
    ['Reported claim', 'The citizen reports that the laptop stopped working.', MessageSquare],
    ['Evidence gap', 'The repair outcome still needs a service record.', FileSearch],
  ] as const
  const [choice, setChoice] = useState(0)
  return <div className="evidence-diagram lg:[&_.diagram-title]:!py-2 lg:[&_.diagram-body]:!py-2 lg:[&_.diagram-body>div:last-child]:!gap-1 lg:[&_.diagram-body>svg:not(.lucide)]:!h-28 lg:[&_.diagram-body_button]:!min-h-8 lg:[&>p]:!min-h-0 lg:[&>p]:!py-2">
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
  const reduceNavMotion = useReducedMotion()
  const { scrollY, scrollYProgress } = useScroll()
  const navbarShadow = useTransform(scrollY, [10, 20], [0, 1])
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
    const targets = navigation.flatMap(([, id]) => {
      const section = el.querySelector(id === 'home' ? '.cover' : id === 'how' ? '#how > .section-heading' : '#' + id)
      return section ? [{ id, section }] : []
    })
    const visible = new Map<Element, IntersectionObserverEntry>()
    let spy: IntersectionObserver | undefined
    const observeSections = () => {
      spy?.disconnect()
      visible.clear()
      const headerOffset = getComputedStyle(el).getPropertyValue('--nav-h').trim()
      spy = new IntersectionObserver(entries => {
        for (const entry of entries) visible.set(entry.target, entry)
        const pixels = (section: Element) => visible.get(section)?.intersectionRect.height ?? 0
        const howTarget = targets.find(target => target.id === 'how')
        const how = howTarget && visible.get(howTarget.section)
        const mostVisible = targets.reduce((best, target) => pixels(target.section) > pixels(best.section) ? target : best)
        if (how?.isIntersecting && Math.abs(how.boundingClientRect.top - (how.rootBounds?.top ?? 0)) < 36) setActive('how')
        else if (pixels(mostVisible.section)) setActive(mostVisible.id)
      }, { rootMargin: '-' + headerOffset + ' 0px 0px', threshold: Array.from({ length: 21 }, (_, i) => i / 20) })
      targets.forEach(({ section }) => spy?.observe(section))
    }
    observeSections()
    window.addEventListener('resize', observeSections, { passive: true })
    return () => {
      reveals.disconnect()
      spy?.disconnect()
      window.removeEventListener('resize', observeSections)
    }
  }, [])
  return <div className="landing [--nav-h:64px] lg:[--nav-h:72px]" ref={page}>
    <a className="skip-link" href="#home">Skip to content</a>
    <header className="mast !w-full !bg-white/80 backdrop-blur" onKeyDown={e => {
      if (e.key !== 'Escape') return
      if (login) loginToggle.current?.focus()
      if (menu) mobileToggle.current?.focus()
      setMenu(false)
      setLogin(false)
    }}>
      <motion.div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 z-10 h-0.5 origin-left bg-blue-600"
        style={{ scaleX: reduceNavMotion ? 0 : scrollYProgress }}/>
      <motion.div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-px shadow-[0_4px_10px_rgba(15,23,42,0.2)]"
        style={{ opacity: navbarShadow }}/>
      <div className="grid grid-cols-[1fr_auto_1fr] grid-rows-[4rem] items-center px-4 sm:px-6 lg:grid-rows-[72px] lg:px-10 xl:px-14">
        <div className="col-start-1 row-start-1 h-16 shrink-0 justify-self-start flex items-center lg:h-[72px] [&_.brand-mark]:!mr-3 [&_.brand-mark]:shrink-0"><Brand/></div>
        <button type="button" ref={mobileToggle}
          className="col-start-3 row-start-1 grid h-11 w-11 place-items-center justify-self-end whitespace-nowrap lg:hidden"
          aria-label={menu ? 'Close navigation' : 'Open navigation'} aria-expanded={menu} aria-controls="public-links" onClick={() => { setMenu(!menu); setLogin(false) }}>{menu ? <X/> : <Menu/>}</button>
        <motion.nav id="public-links" aria-label="Main navigation"
          className={(menu ? 'grid ' : 'hidden ') + 'col-span-3 gap-1 border-t border-slate-200 py-2 text-sm font-semibold text-slate-600 lg:col-span-1 lg:col-start-2 lg:row-start-1 lg:flex lg:items-center lg:justify-self-center lg:gap-2 lg:border-0 lg:py-0 xl:gap-4'}
          initial={menu && !reduceNavMotion ? { opacity: 0, y: -10 } : false}
          animate={{ opacity: 1, y: 0 }} transition={{ duration: reduceNavMotion ? 0 : 0.2 }}
          key={menu ? 'menu-open' : 'menu-closed'}>{navigation.map(([label, id]) => <a key={id}
            className="relative whitespace-nowrap px-3 py-2 transition-colors hover:text-blue-600 lg:px-2.5 xl:px-4"
            href={'#' + id} aria-current={active === id ? 'location' : undefined} onClick={() => {
          if (menu) document.getElementById(id)?.focus({ preventScroll: true })
          setMenu(false)
          setActive(id)
        }}>{label}{active === id && <motion.span aria-hidden="true" layoutId={reduceNavMotion ? undefined : 'public-navbar-underline'}
          className="absolute inset-x-3 bottom-1 h-0.5 rounded-full bg-blue-600 lg:inset-x-2.5 xl:inset-x-4"/>}</a>)}</motion.nav>
        <motion.div className={'mast-actions flex items-center !gap-3 lg:!gap-5 lg:col-span-1 lg:col-start-3 lg:row-start-1 lg:justify-self-end ' +
          (menu || login ? 'col-span-3 justify-self-start pb-3 lg:pb-0' : '!hidden lg:!flex')}
          layout={reduceNavMotion ? false : 'position'}><div className="login-choice" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setLogin(false) }}>
          <button type="button" className="whitespace-nowrap px-3 py-2" ref={loginToggle} aria-expanded={login} aria-controls="login-options" onClick={() => {setLogin(!login); setMenu(false)}}>Login <ChevronDown size={14}/></button>
          {login && <div id="login-options" className="whitespace-nowrap"><Link to="/citizen/login"><UserRound size={16}/> Citizen Login</Link><Link to="/advocate/login"><BriefcaseBusiness size={16}/> Advocate Login</Link></div>}
        </div><a className="button button-primary !min-h-[40px] whitespace-nowrap" href="#get-started" onClick={() => { if (menu) setMenu(false) }}>Get Started <ArrowUpRight size={15}/></a></motion.div>
      </div>
    </header>
    <main id="home" tabIndex={-1} className={landingAnchor}>
      <LandingHero/>
      <section className={landingContainer + ' ' + landingScreen + ' ' + landingAnchor} id="about" tabIndex={-1}>
        <div className={balancedColumns + ' editorial !py-0 !grid-cols-1 !items-stretch !gap-10 lg:!grid-cols-2 lg:!gap-6'}>
        <div data-reveal className="flex min-w-0 flex-col justify-center"><span className="editorial-label"><CircleDot size={14}/> About LegalCase-AI</span><h2>The record behind<br/>the claim.</h2>
        <p>Citizens can collect scattered paperwork and see what evidence is still missing. Advocates can trace a disputed finding to its records, check the relevant public sources and ask for documents through a case invitation.</p>
        <p>Explore this fictional example to see how a source, a claim and a missing record fit together.</p>
        <div className="mt-6">
          <h3 className="font-semibold">Who it’s for</h3>
          <ul className="mt-2 grid gap-2 text-sm text-slate-600">
            <li className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2"><UserRound aria-hidden="true" size={16} className="shrink-0"/>Citizens: organize documents and understand next steps</li>
            <li className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2"><BriefcaseBusiness aria-hidden="true" size={16} className="shrink-0"/>Advocates: review records and prepare source-linked drafts</li>
          </ul>
        </div></div>
        <div className={visualColumn + ' lg:!min-h-0 lg:gap-2 lg:p-2'}>
          <figure className="relative">
            <LegalImage src="/images/law-books.jpg" alt="A judge’s gavel resting on an open law book"/>
            <figcaption className="absolute bottom-3 left-3 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm">Source-linked records</figcaption>
          </figure>
          <EvidenceDiagram/>
        </div>
        </div>
      </section>
      <section className="border-y border-slate-200 bg-slate-50">
        <div className={landingContainer + ' py-8'}>
          <h2 className="font-semibold">Why LegalCase-AI</h2>
          <ul className="mt-4 grid gap-4 text-sm text-slate-700 sm:grid-cols-3">
            <li>Private case workspaces</li><li>Source-linked findings</li><li>Scoped collaboration</li>
          </ul>
        </div>
      </section>
      <section className={'capabilities ' + landingAnchor + ' ' + landingScreen + ' !py-0'} id="features" tabIndex={-1}><div className={landingContainer + ' py-10 lg:py-8'}><div className="section-heading lg:!mb-4" data-reveal><span className="editorial-label"><Layers3 size={15}/> Platform features</span><h2>Tools for working a case.</h2>
        <p className="mt-3 max-w-2xl text-slate-600">Explore the tools for preparing, reviewing and sharing case records.</p></div>
        <div className="feature-index lg:!grid-cols-3" data-reveal>{features.map(([Icon, title, detail, url]) => <Link to={url} key={title} className="lg:!p-4"><Icon size={23}/><h3>{title}</h3><p>{detail}</p><ArrowUpRight className="feature-go" size={17}/></Link>)}</div></div></section>
      <section className={landingContainer + ' journeys !py-0'}>
        <section className={landingAnchor + ' flex flex-col pt-10 lg:min-h-[calc(100dvh-var(--nav-h))] lg:pt-3'} id="how" tabIndex={-1}>
          <div className="section-heading lg:!mb-2 lg:[&_.editorial-label]:!mb-1" data-reveal><span className="editorial-label"><ListChecks size={16}/> How it works</span><h2>Two ways to work.</h2>
          <p className="mt-3 max-w-2xl text-slate-600 lg:mt-1">Follow the steps for preparing your own case or investigating a client’s matter.</p></div><Workflow/>
        </section>
        <Workflow advocate/>
      </section>
      <section className="privacy-band relative isolate overflow-hidden" id="privacy">
        <img src="/images/justice-scales.jpg" alt="Lady Justice holding a balance scale" loading="lazy" width="433" height="750"
          className="pointer-events-none absolute inset-y-0 right-0 -z-10 h-full w-1/2 object-cover object-center opacity-10"/>
        <div className={'privacy-layout !py-20 md:!py-28 !gap-12 lg:!gap-16 ' + landingContainer + ' ' + editorialColumns}><div><LockKeyhole size={26}/><h2>Your case stays yours.</h2><p>Work independently, or invite a verified advocate and choose the records they can access.</p></div>
        <div>{[['Where are case records stored?', 'Case records and uploads are stored locally. Use fictional information in this academic project.'], ['When is Gemini used?', 'Eligible demo workflows ask for explicit fictional-data confirmation. The platform limits the material that can be sent.'], ['Does the platform provide legal advice?', 'LegalCase-AI provides educational information and preparation tools for selected Indian matters. Consult a qualified advocate for legal advice. You review and file documents yourself.']].map(([q,a])=><details key={q}><summary>{q}<ChevronDown size={16}/></summary><p>{a}</p></details>)}</div></div></section>
      <section id="get-started" className={landingContainer + ' start-strip !py-20 md:!py-28'}><div><span className="editorial-label"><Check size={15}/> Get started</span><h2>Open your workspace.</h2>
        <p className="mt-3 max-w-2xl text-slate-600">Choose the registration that fits your role.</p></div><div className="cover-actions"><Link className="button button-primary" to="/citizen/register">Citizen registration <ArrowRight size={16}/></Link><Link className="button button-outline" to="/advocate/register">Advocate registration <ArrowUpRight size={16}/></Link></div></section>
    </main><footer className="landing-footer"><div className={landingContainer}><Brand/><p>Academic legal technology project for India</p><a href="#privacy">Privacy &amp; legal disclaimer</a></div></footer>
  </div>
}
