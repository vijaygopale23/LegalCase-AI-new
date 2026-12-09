import { ClipboardCheck } from 'lucide-react'
import { useState } from 'react'
import { api } from './api'
import type { AdvocateReview } from './api'
import { ActionDialog, EmptyState, PageHeading, ResourceState, formatDate } from './ui'
import { work } from './workbench/api'
import { ActionFeedback, Badge, useAction } from './workbench/common'
import { useResource } from './resources'

export function AdminVerification() {
  const results = useResource(api.advocates)
  const audit = useResource(work.audit)
  const action = useAction()
  const [review, setReview] = useState<{ item: AdvocateReview; decision: 'approve' | 'reject' | 'corrections_requested' | 'suspended' }>()
  const [reason, setReason] = useState('')

  function finish() {
    if (!review) return
    const choice = review
    void action.run(async () => {
      const updated = choice.decision === 'approve' ? await api.verifyAdvocate(choice.item.id) : choice.decision === 'reject' ?
        await api.rejectAdvocate(choice.item.id, reason) : await api.reviewAdvocate(choice.item.id, choice.decision, reason)
      results.setData((rows) => rows?.map((item) => item.id === updated.id ? updated : item))
      setReview(undefined)
      audit.retry()
    }, 'Verification decision recorded.')
  }

  const labels: Record<string, string> = { 'advocate.verified': 'Advocate approved', 'advocate.rejected': 'Verification rejected',
    'advocate.reverification_requested': 'Updated details require verification', 'admin.provisioned': 'Administrator provisioned' }
  return <>
    <PageHeading title="Advocate verification" description="Review submitted details against the relevant Bar Council record and record a decision." />
    {!review && <ActionFeedback action={action} />}
    <section className="panel list-panel">
      <div className="list-heading"><h2>Advocate profiles</h2></div>
      {!results.data ? <ResourceState error={results.error} retry={results.retry} label="advocate profiles" /> : results.data.length ?
        <ul className="verification-list">{results.data.map((item) => <li key={item.id}>
          <div className="verification-person"><strong>{item.name}</strong><span>{item.email}</span>{item.academic_fixture && <span>Fictional academic account</span>}
            {item.verification_reason && <span>{item.verification_reason}</span>}</div>
          <div className="verification-council"><strong>{item.enrolment_number}</strong><span>{item.bar_council}</span>{item.professional_review && <span>{item.professional_review.replaceAll('_', ' ')}</span>}
            {item.has_verification_material && <a className="text-link" href={'/api/admin/advocates/' + item.id + '/verification-material'} download>Inspect submitted record</a>}
            {!!Object.keys(item.practice_details).length && <details><summary>Declared practice details</summary><p>{item.practice_details.jurisdiction}</p><p>{item.practice_details.qualifications?.join(', ')}</p></details>}</div>
          <Badge status={item.verification_status} />
          <div className="phase-actions">{item.verification_status !== 'verified' &&
            <button type="button" className="button button-outline button-small" onClick={() => { setReason(''); setReview({ item, decision: 'approve' }) }}>
              {item.verification_status === 'rejected' ? 'Approve on review' : 'Verify advocate'}</button>}
            {item.verification_status === 'pending' &&
              <button type="button" className="button button-outline button-small button-danger-text" onClick={() => { setReason(''); setReview({ item, decision: 'reject' }) }}>Reject</button>}
            <button type="button" className="button button-outline button-small" onClick={() => { setReason(''); setReview({ item, decision: 'corrections_requested' }) }}>Request corrections</button>
            {item.verification_status === 'verified' && <button type="button" className="button button-outline button-small" onClick={() => { setReason(''); setReview({ item, decision: 'suspended' }) }}>Suspend</button>}
            {item.verified_at && <span className="muted">{formatDate(item.verified_at)}</span>}</div>
        </li>)}</ul> : <EmptyState icon={ClipboardCheck} title="No advocate profiles" description="Profiles appear here after advocate registration." />}
    </section>
    <section className="panel detail-panel workspace-editor"><h2>Verification audit records</h2>
      {!audit.data ? <ResourceState error={audit.error} retry={audit.retry} label="audit records" /> : audit.data.length ?
        <ul className="phase-findings">{audit.data.map((item) => <li key={item.id}><div className="workspace-title">
          <strong>{labels[item.action] ?? item.action}</strong><span className="muted">{formatDate(item.created_at)}</span></div>
          <p>Subject {results.data?.find((profile) => profile.id === item.subject_id)?.name ?? item.subject_id}</p>
          {item.actor_id && <p className="muted">{item.action === 'advocate.reverification_requested' ? 'Advocate' : 'Administrator'} {item.actor_id}</p>}
        </li>)}</ul> : <p className="muted workspace-empty">Verification decisions will appear here.</p>}
    </section>
    <ActionDialog open={Boolean(review)} title={review?.decision === 'approve' ? 'Verify advocate?' : 'Record verification decision?'}
      confirmLabel={review?.decision === 'approve' ? 'Confirm verification' : 'Record decision'} danger={review?.decision === 'suspended'}
      busy={action.busy} error={action.error} onConfirm={finish} onClose={() => setReview(undefined)}>
      {review?.decision === 'approve' ? <>Confirm that you have checked the details for {review.item.name}.</> : <>
        Record the reason for this decision.
        <span className="form-stack"><label>Reason<textarea rows={3} value={reason} maxLength={1000} onChange={(event) => setReason(event.target.value)} /></label></span>
      </>}
    </ActionDialog>
  </>
}
