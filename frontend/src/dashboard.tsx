import { ArrowRight, ClipboardList, FileText, FolderOpen, Plus, Users } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from './api'
import type { PortalRole } from './api'
import { CaseRows, ResourceState } from './cases'
import { VerificationStatus } from './portal'
import { useResource } from './resources'
import { useSession } from './session'
import { EmptyState, PageHeading } from './ui'

export function Dashboard({ role }: { role: PortalRole }) {
  const { account } = useSession()
  const { data, error, retry } = useResource(api.cases)
  const navigate = useNavigate()
  const [description, setDescription] = useState('')
  const citizen = role === 'citizen'
  const base = '/' + role
  const cases = data?.filter((item) => item.can_edit)
  const incomplete = cases?.find((item) => !item.description)
  const newPath = base + '/cases/new'

  function newFromDescription(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    navigate(newPath, { state: { description: String(form.get('description')).trim() } })
  }

  return <>
    <PageHeading title={'Welcome, ' + (account?.name.split(/\s+/)[0] ?? '')} description={citizen ? 'Start a case or pick up where you left off.' : 'Manage your own matters and review your next actions.'}>
      {!citizen && <Link to={newPath} className="button button-primary"><Plus size={18} aria-hidden="true" />Create new case</Link>}
    </PageHeading>
    {citizen && <section className="panel intake-panel">
      <span className="icon-tile"><ClipboardList size={21} aria-hidden="true" /></span>
      <h2>Describe your legal problem</h2><p>Write a brief description to use in your case record.</p>
      <form onSubmit={newFromDescription}>
        <label className="sr-only" htmlFor="problem">Describe your legal problem</label>
        <textarea id="problem" name="description" value={description} onChange={(event) => setDescription(event.target.value)} rows={3} maxLength={10000} placeholder="What happened? Add the details you want to record." />
        <div className="phase-actions">
          <button type="submit" className="button button-primary">Start new case <ArrowRight size={17} aria-hidden="true" /></button>
          <button type="button" className="button button-outline" onClick={() => navigate('/citizen/assistant', { state: { description } })}>Start guided interview</button>
        </div>
      </form>
    </section>}
    <div className="dashboard-grid">
      <section className="panel list-panel"><div className="list-heading"><h2>Recent cases</h2><Link className="text-link" to={base + '/cases'}>View all <ArrowRight size={15} aria-hidden="true" /></Link></div>
        {!cases ? <ResourceState error={error} retry={retry} label="cases" /> : cases.length ? <CaseRows items={cases.slice(0, 4)} base={base} /> : <EmptyState icon={FolderOpen} title="No cases yet" description="Your recently updated matters will appear here." />}
      </section>
      <section className="panel detail-panel next-panel"><h2>Next steps</h2>
        {!citizen && account?.verification_status === 'pending' && <div className="next-item"><VerificationStatus verified={false} /><Link className="text-link" to={base + '/profile'}>Review account details <ArrowRight size={15} aria-hidden="true" /></Link></div>}
        {incomplete && <div className="next-item"><strong>Add a case description</strong><Link className="text-link" to={base + '/cases/' + incomplete.id + '/edit'}>{incomplete.title}<ArrowRight size={15} aria-hidden="true" /></Link></div>}
        {cases?.length === 0 && <div className="next-item"><strong>Record your first matter</strong><Link className="text-link" to={newPath}>Create a case <ArrowRight size={15} aria-hidden="true" /></Link></div>}
        {cases && cases.length > 0 && !incomplete && (citizen || account?.verification_status !== 'pending') && <p className="muted">You have no pending case details.</p>}
        {!cases && <p className="muted">Case actions appear after your records load.</p>}
      </section>
    </div>
    {!citizen && <section className="panel planned-links" aria-label="Collaboration and drafting">
      <Link to={base + '/shared'}><Users size={21} aria-hidden="true" /><span><strong>Pending invitations</strong><small>Case invitations are planned</small></span><ArrowRight size={16} aria-hidden="true" /></Link>
      <Link to={base + '/drafting'}><FileText size={21} aria-hidden="true" /><span><strong>Recent drafts</strong><small>Drafting is planned</small></span><ArrowRight size={16} aria-hidden="true" /></Link>
    </section>}
  </>
}
