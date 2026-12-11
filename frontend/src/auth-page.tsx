import { ArrowLeft, ArrowRight, Eye, EyeOff, Scale } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, PointerEvent } from 'react'
import { animate, motion, stagger, useInView, useMotionValue, useReducedMotion, useSpring } from 'motion/react'
import type { Variants } from 'motion/react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api, readableError } from './api'
import type { Registration, Role } from './api'
import { useSession } from './session'
import { Brand, Feedback } from './ui'

const portalName: Record<Role, string> = { citizen: 'Citizen', advocate: 'Advocate', admin: 'Administrator' }

const portalVisuals = {
  citizen: {
    src: '/images/auth-citizen.jpg',
    alt: 'Person reviewing legal documents at home',
    position: 'object-[center_25%]',
    width: 500,
    headline: 'A clearer record of what happened.',
    chips: ['Private case workspace', 'Source-linked findings', 'You control who sees your records'],
  },
  advocate: {
    src: '/images/auth-advocate.jpg',
    alt: 'Advocate reviewing case papers at a desk',
    position: 'object-[center_35%]',
    width: 501,
    headline: 'The evidence behind every argument.',
    chips: ['Source-linked review', 'Scoped client access', 'Private professional notes'],
  },
}

const entrance: Variants = {
  hidden: { opacity: 0, y: 16 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.3, ease: 'easeOut' } },
}

function useVisualLoop(from: number, to: number, duration: number, delay: number, enabled: boolean, playing: boolean) {
  const value = useMotionValue(from)
  const playback = useRef<ReturnType<typeof animate> | null>(null)
  useEffect(() => {
    if (!enabled) return
    value.set(from)
    const loop = animate(value, to, { duration, delay, ease: 'easeInOut', repeat: Infinity, repeatType: 'reverse' })
    loop.pause()
    playback.current = loop
    return () => { loop.stop(); playback.current = null }
  }, [delay, duration, enabled, from, to, value])
  useEffect(() => {
    if (playing) playback.current?.play()
    else playback.current?.pause()
  }, [enabled, playing])
  return value
}

function AuthChip({ children, index, enabled, playing }: { children: string; index: number; enabled: boolean; playing: boolean }) {
  const y = useVisualLoop(0, -6, (5 + index) / 2, 0.95 + index * 0.26, enabled, playing)
  return <motion.div initial={enabled ? { opacity: 0, y: 8 } : false} animate={{ opacity: 1, y: 0 }}
    transition={{ duration: enabled ? 0.3 : 0, delay: enabled ? 0.6 + index * 0.12 : 0 }}>
    <motion.span style={enabled ? { y } : undefined}
      className="inline-block rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs text-white shadow-[inset_0_0_0_2rem_rgba(15,23,42,0.52)] backdrop-blur-md">
      {children}
    </motion.span>
  </motion.div>
}

function PortalVisual({ role }: { role: keyof typeof portalVisuals }) {
  const visual = portalVisuals[role]
  const panel = useRef<HTMLElement>(null)
  const inView = useInView(panel)
  const enabled = !useReducedMotion()
  const [visibleTab, setVisibleTab] = useState(!document.hidden)
  const [finePointer, setFinePointer] = useState(false)
  const playing = enabled && inView && visibleTab
  const zoom = useVisualLoop(1.05, 1.12, 20, 0, enabled, playing)
  const pointerX = useMotionValue(0)
  const pointerY = useMotionValue(0)
  const x = useSpring(pointerX, { stiffness: 110, damping: 24 })
  const y = useSpring(pointerY, { stiffness: 110, damping: 24 })

  useEffect(() => {
    const query = window.matchMedia('(hover: hover) and (pointer: fine)')
    const updatePointer = () => setFinePointer(query.matches)
    const updateVisibility = () => setVisibleTab(!document.hidden)
    updatePointer()
    query.addEventListener('change', updatePointer)
    document.addEventListener('visibilitychange', updateVisibility)
    return () => {
      query.removeEventListener('change', updatePointer)
      document.removeEventListener('visibilitychange', updateVisibility)
    }
  }, [])

  function resetPointer() {
    pointerX.set(0)
    pointerY.set(0)
  }

  function moveImage(event: PointerEvent<HTMLElement>) {
    if (!playing || !finePointer || event.pointerType !== 'mouse') return
    const bounds = event.currentTarget.getBoundingClientRect()
    pointerX.set((event.clientX - bounds.left) / bounds.width * 20 - 10)
    pointerY.set((event.clientY - bounds.top) / bounds.height * 20 - 10)
  }

  return <motion.aside ref={panel}
    className="relative isolate mx-4 flex h-40 min-w-0 items-end overflow-hidden rounded-2xl border border-slate-200 bg-[var(--navy)] text-white shadow-sm lg:sticky lg:top-6 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:m-6 lg:h-[calc(100dvh-3rem)] lg:rounded-3xl"
    initial={enabled ? { opacity: 0, x: 30, scale: 0.97 } : false} animate={{ opacity: 1, x: 0, scale: 1 }}
    transition={{ duration: enabled ? 0.8 : 0, ease: 'easeOut' }}
    onPointerMove={moveImage} onPointerLeave={resetPointer} onPointerCancel={resetPointer}>
    <motion.img src={visual.src} alt={visual.alt} decoding="async" loading="eager" width={visual.width} height="750"
      className={'absolute inset-0 h-full w-full object-cover ' + visual.position}
      style={enabled ? { scale: zoom, x: finePointer && playing ? x : 0, y: finePointer && playing ? y : 0 } : undefined}/>
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_top,rgba(15,23,42,0.97),rgba(15,23,42,0.8)_22%,transparent_65%)]"/>
    <ul className="absolute inset-x-6 top-6 hidden flex-wrap gap-2 lg:flex">
      {visual.chips.map((chip, index) => <li key={chip}><AuthChip index={index} enabled={enabled} playing={playing}>{chip}</AuthChip></li>)}
    </ul>
    <div className="relative w-full p-5 lg:p-10">
      <Scale size={26} aria-hidden="true" className="hidden lg:block"/>
      <p className="mb-2 max-w-[18ch] font-[family-name:var(--display)] text-xl font-semibold leading-tight lg:mt-3 lg:text-3xl xl:text-4xl">{visual.headline}</p>
      <span className="text-xs font-semibold uppercase tracking-widest text-[#ccdeff]">LegalCase-AI &middot; India</span>
    </div>
  </motion.aside>
}

export function AuthPage({ role, mode }: { role: Role; mode: 'login' | 'register' }) {
  const { account, loading, setAccount } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [visiblePassword, setVisiblePassword] = useState(false)
  const reduceMotion = useReducedMotion()
  const register = mode === 'register'
  const name = portalName[role]
  const loginPath = '/' + role + '/login'
  const registerPath = '/' + role + '/register'
  const attempted = (location.state as { from?: string } | null)?.from
  const home = '/' + role
  const target = attempted?.startsWith(home + '/') && ![loginPath, registerPath].includes(attempted) ? attempted : home

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const credentials = { email: String(form.get('email')).trim(), password: String(form.get('password')) }
    setBusy(true)
    setError('')
    try {
      if (register && role !== 'admin') {
        const data: Registration = { ...credentials, name: String(form.get('name')).trim() }
        if (role === 'advocate') {
          data.enrolment_number = String(form.get('enrolment_number')).trim()
          data.bar_council = String(form.get('bar_council')).trim()
        }
        await api.register(role, data)
        navigate(loginPath, { replace: true, state: { registered: true, email: data.email } })
      } else {
        const user = await api.login(role, credentials)
        setAccount(user)
        navigate(target, { replace: true })
      }
    } catch (problem) {
      setError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  if (account?.role === role) return <Navigate to={target} replace />
  const registrationState = location.state as { registered?: boolean; email?: string } | null
  const fieldMotion = role !== 'admin' && !reduceMotion
  return <main className={'auth-page ' + (role === 'admin' ? '' : '!grid-cols-1 !min-h-dvh grid-rows-[auto_auto_1fr] lg:!grid-cols-2 lg:grid-rows-[auto_1fr]')}>
    <div className={role === 'admin' ? 'auth-body' : 'contents'}>
      <motion.div className={'auth-top ' + (role === 'admin' ? '' : 'col-start-1 row-start-1 h-16 px-6 lg:px-12')}
        initial={fieldMotion ? { opacity: 0 } : false} animate={{ opacity: 1 }} transition={{ duration: fieldMotion ? 0.3 : 0 }}>
        <Brand /><Link className="text-link" to="/"><ArrowLeft size={16} aria-hidden="true" /> Back to home</Link>
      </motion.div>
      {role !== 'admin' && <PortalVisual role={role}/>}
      <motion.div className={'auth-content ' + (role === 'admin' ? 'col-start-1' : 'col-start-1 row-start-3 !mx-auto !w-full max-w-md !px-4 !py-5 lg:row-start-2 lg:!py-3')}
        initial={fieldMotion ? { opacity: 0, y: 8 } : false} animate={{ opacity: 1, y: 0 }}
        transition={{ duration: fieldMotion ? 0.25 : 0 }}>
        <p className="eyebrow"><span />{name} portal</p>
        <motion.h1 className={role === 'admin' ? undefined : '!text-4xl xl:!text-5xl'} initial={fieldMotion ? { opacity: 0, y: 12 } : false}
          animate={{ opacity: 1, y: 0 }} transition={{ duration: fieldMotion ? 0.7 : 0, ease: 'easeOut' }}>
          {register ? 'Create your account' : name + ' login'}
        </motion.h1>
        <p className={'auth-description ' + (role === 'admin' ? '' : '!mb-4 !mt-2')}>{register && role === 'advocate' ? 'Enter your enrolment details to request manual verification. You can manage your own cases while verification is pending.' : register ? 'Set up a private workspace for your legal matters.' : 'Sign in to access your ' + (role === 'admin' ? 'verification queue.' : 'workspace.')}</p>
        {!register && registrationState?.registered && <Feedback>Account created. Sign in to continue.</Feedback>}
        {error && <motion.div initial={fieldMotion ? { opacity: 0, y: -4 } : false} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: fieldMotion ? 0.2 : 0 }}><Feedback error>{error}</Feedback></motion.div>}
        <motion.form className={'form-stack ' + (role === 'admin' ? '' : '!gap-5 [&_input]:!mt-1.5 [&_input]:!h-11 [&_input]:!rounded-xl [&_input:focus-visible]:ring-4 [&_input:focus-visible]:ring-blue-500/15 [&_label]:transition-colors [&_label]:duration-200 [&_label:focus-within]:text-blue-700 [&_.password-field:focus-within>label]:text-blue-700')}
          onSubmit={submit} initial={fieldMotion ? 'hidden' : false} animate="visible"
          variants={{ visible: { transition: { delayChildren: fieldMotion ? stagger(0.07, { startDelay: 0.18 }) : 0 } } }}>
          {register && <motion.label variants={fieldMotion ? entrance : undefined}>Full name<input name="name" autoComplete="name" minLength={2} maxLength={100} required /></motion.label>}
          <motion.label variants={fieldMotion ? entrance : undefined}>Email address<input name="email" type="email" autoComplete="username" defaultValue={register ? undefined : registrationState?.email} maxLength={254} required /></motion.label>
          {register && role === 'advocate' && <motion.div className="form-columns" variants={fieldMotion ? entrance : undefined}>
            <label>Enrolment number<input name="enrolment_number" minLength={3} maxLength={80} required /></label>
            <label>Bar Council<input name="bar_council" minLength={2} maxLength={120} required /></label>
          </motion.div>}
          <motion.div className="password-field" variants={fieldMotion ? entrance : undefined}><label htmlFor="account-password">Password</label><div><input id="account-password" name="password" type={visiblePassword ? 'text' : 'password'} autoComplete={register ? 'new-password' : 'current-password'} minLength={register ? 12 : undefined} maxLength={128} aria-describedby={register ? 'password-help' : undefined} required />
            <button type="button" aria-label={visiblePassword ? 'Hide password' : 'Show password'} aria-pressed={visiblePassword} onClick={() => setVisiblePassword(value => !value)}>{visiblePassword ? <EyeOff size={18}/> : <Eye size={18}/>}</button></div>
            {register && <small id="password-help">Use at least 12 characters.</small>}
          </motion.div>
          <motion.button type="submit" className={'button button-primary auth-submit ' + (role === 'admin' ? '' : 'relative w-full overflow-hidden !rounded-xl hover:enabled:shadow-lg hover:enabled:shadow-blue-600/25')}
            variants={fieldMotion ? { ...entrance, hover: { y: -2 } } : undefined} whileHover={fieldMotion && !busy && !loading ? 'hover' : undefined}
            whileTap={fieldMotion && !busy && !loading ? { scale: 0.98 } : undefined}
            animate={fieldMotion ? undefined : { y: 0 }} disabled={busy || loading}>
            {busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}
            <motion.span variants={fieldMotion ? { hover: { x: 4 } } : undefined}><ArrowRight size={17} aria-hidden="true" /></motion.span>
            {fieldMotion && !busy && !loading && <motion.span aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 left-0 w-1/3 -skew-x-12 bg-gradient-to-r from-transparent via-white/25 to-transparent"
              variants={{ hidden: { x: '-130%', opacity: 0 }, visible: { x: '-130%', opacity: 0 }, hover: { x: '360%', opacity: [0, 1, 0], transition: { duration: 0.5 } } }}/>}
          </motion.button>
        </motion.form>
        {role !== 'admin' && <motion.p className="auth-alternate !mt-5 text-center" initial={fieldMotion ? { opacity: 0, y: 8 } : false}
          animate={{ opacity: 1, y: 0 }} transition={{ duration: fieldMotion ? 0.25 : 0, delay: fieldMotion ? 0.55 : 0 }}>
          {register ? 'Already have an account?' : 'New to LegalCase-AI?'} <Link className="text-link" to={register ? loginPath : registerPath}>{register ? 'Sign in' : 'Create an account'}</Link>
        </motion.p>}
      </motion.div>
    </div>
    {role === 'admin' && <aside className="auth-aside"><img src="/courthouse.webp" alt="" /><div className="auth-caption"><Scale size={30} aria-hidden="true"/><p>Professional verification.</p><span>LegalCase-AI &middot; India</span></div></aside>}
  </main>
}
