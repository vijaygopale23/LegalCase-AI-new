import { ClipboardCheck } from 'lucide-react'
import { useState } from 'react'
import { api, readableError } from './api'
import type { AdvocateReview } from './api'
import { ActionDialog, ResourceState } from './cases'
import { VerificationStatus } from './portal'
import { useResource } from './resources'
import { EmptyState, Feedback, PageHeading, formatDate } from './ui'

export function AdminVerification() {
  const { data, setData, error, retry } = useResource(api.advocates)
  const [selected, setSelected] = useState<AdvocateReview>()
  const [busy, setBusy] = useState(false)
  const [reviewError, setReviewError] = useState('')
  const [feedback, setFeedback] = useState('')

  async function verify() {
    if (!selected) return
    setBusy(true)
    setReviewError('')
    try {
      const result = await api.verifyAdvocate(selected.id)
      setData((items) => items?.map((item) => item.id === result.id ? result : item))
      setFeedback(result.name + ' was verified.')
      setSelected(undefined)
    } catch (problem) {
      setReviewError(readableError(problem))
    } finally {
      setBusy(false)
    }
  }

  const ordered = data?.slice().sort((first, second) =>
    first.verification_status.localeCompare(second.verification_status) || first.name.localeCompare(second.name),
  )
  return <>
    <PageHeading title="Advocate verification" description="Check the submitted enrolment details against the relevant Bar Council record before approving a profile." />
    {feedback && <Feedback>{feedback}</Feedback>}
    {!ordered ? <ResourceState error={error} retry={retry} label="advocate profiles" /> : <section className="panel list-panel">
      <div className="list-heading"><h2>Advocate profiles</h2></div>
      {ordered.length ? <ul className="verification-list">{ordered.map((item) => <li key={item.id}>
        <div className="verification-person"><strong>{item.name}</strong><span>{item.email}</span></div>
        <div className="verification-council"><strong>{item.enrolment_number}</strong><span>{item.bar_council}</span></div>
        <VerificationStatus verified={item.verification_status === 'verified'} />
        {item.verified_at ? <span className="muted">{formatDate(item.verified_at)}</span> : <button className="button button-outline button-small" onClick={() => { setReviewError(''); setSelected(item) }}>Verify advocate</button>}
      </li>)}</ul> : <EmptyState icon={ClipboardCheck} title="No advocate profiles" description="Submitted registrations will appear here." />}
    </section>}
    <ActionDialog open={Boolean(selected)} title="Verify advocate?" confirmLabel="Confirm verification" busy={busy} error={reviewError} onClose={() => setSelected(undefined)} onConfirm={verify}>Confirm that you have checked the submitted enrolment details for {selected?.name}.</ActionDialog>
  </>
}
