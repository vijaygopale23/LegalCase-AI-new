import { ArrowLeft, ArrowRight, Eye, EyeOff, Scale } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api, readableError } from './api'
import type { Registration, Role } from './api'
import { useSession } from './session'
import { Brand, Feedback } from './ui'

const portalName: Record<Role, string> = { citizen: 'Citizen', advocate: 'Advocate', admin: 'Administrator' }

export function AuthPage({ role, mode }: { role: Role; mode: 'login' | 'register' }) {
  const { account, loading, setAccount } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [visiblePassword, setVisiblePassword] = useState(false)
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
  return <main className="auth-page">
    <div className="auth-body">
      <div className="auth-top"><Brand /><Link className="text-link" to="/"><ArrowLeft size={16} aria-hidden="true" /> Back to home</Link></div>
      <div className="auth-content">
        <p className="eyebrow"><span />{name} portal</p>
        <h1>{register ? 'Create your account' : name + ' login'}</h1>
        <p className="auth-description">{register && role === 'advocate' ? 'Enter your enrolment details to request manual verification. You can manage your own cases while verification is pending.' : register ? 'Set up a private workspace for your legal matters.' : 'Sign in to access your ' + (role === 'admin' ? 'verification queue.' : 'workspace.')}</p>
        {!register && registrationState?.registered && <Feedback>Account created. Sign in to continue.</Feedback>}
        {error && <Feedback error>{error}</Feedback>}
        <form className="form-stack" onSubmit={submit}>
          {register && <label>Full name<input name="name" autoComplete="name" minLength={2} maxLength={100} required /></label>}
          <label>Email address<input name="email" type="email" autoComplete="username" defaultValue={register ? undefined : registrationState?.email} maxLength={254} required /></label>
          {register && role === 'advocate' && <div className="form-columns">
            <label>Enrolment number<input name="enrolment_number" minLength={3} maxLength={80} required /></label>
            <label>Bar Council<input name="bar_council" minLength={2} maxLength={120} required /></label>
          </div>}
          <div className="password-field"><label htmlFor="account-password">Password</label><div><input id="account-password" name="password" type={visiblePassword ? 'text' : 'password'} autoComplete={register ? 'new-password' : 'current-password'} minLength={register ? 12 : undefined} maxLength={128} aria-describedby={register ? 'password-help' : undefined} required />
            <button type="button" aria-label={visiblePassword ? 'Hide password' : 'Show password'} aria-pressed={visiblePassword} onClick={() => setVisiblePassword(value => !value)}>{visiblePassword ? <EyeOff size={18}/> : <Eye size={18}/>}</button></div>
            {register && <small id="password-help">Use at least 12 characters.</small>}
          </div>
          <button type="submit" className="button button-primary auth-submit" disabled={busy || loading}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}<ArrowRight size={17} aria-hidden="true" /></button>
        </form>
        {role !== 'admin' && <p className="auth-alternate">{register ? 'Already have an account?' : 'New to LegalCase-AI?'} <Link className="text-link" to={register ? loginPath : registerPath}>{register ? 'Sign in' : 'Create an account'}</Link></p>}
      </div>
    </div>
    <aside className="auth-aside"><img src="/courthouse.webp" alt="" /><div className="auth-caption"><Scale size={30} aria-hidden="true"/><p>{role === 'advocate' ? 'The evidence behind every argument.' : role === 'admin' ? 'Professional verification.' : 'A clearer record of what happened.'}</p><span>LegalCase-AI &middot; India</span></div></aside>
  </main>
}
