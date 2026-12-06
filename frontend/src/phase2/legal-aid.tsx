import { ArrowUpRight, HandHeart } from 'lucide-react'
import { PageHeading } from '../ui'

export const resources = [
  { name: 'National Legal Services Authority', url: 'https://nalsa.gov.in/', description: 'Find national legal aid information and access state authority contacts.' },
  { name: 'Tele-Law', url: 'https://tele-law.in/', description: 'Use the Department of Justice service to find out how to speak with a lawyer.' },
  { name: 'Maharashtra State Legal Services Authority', url: 'https://maharashtra.nalsa.gov.in/legal-aid/', description: 'Review eligibility and application guidance for legal aid in Maharashtra.' },
]

export const emergencyUrl = 'https://www.mha.gov.in/emergency-response-support-system-erss'

export function LegalAid() {
  return <>
    <PageHeading title="Legal Aid" description="Official resources for finding legal support in India." />
    <section className="panel detail-panel phase-panel">
      <h2>Speak with a legal adviser</h2>
      <ul className="phase-findings">{resources.map(({ name, url, description }) =>
        <li key={url}><a className="text-link" href={url} target="_blank" rel="noreferrer"><HandHeart size={17} aria-hidden="true" />{name}<ArrowUpRight size={15} aria-hidden="true" /></a><p>{description}</p></li>,
      )}</ul>
    </section>
    <section className="panel detail-panel phase-panel">
      <h2>Immediate danger</h2>
      <p>Call 112 from within India for emergency assistance.</p>
      <a className="text-link" href={emergencyUrl} target="_blank" rel="noreferrer">Ministry of Home Affairs emergency information <ArrowUpRight size={15} aria-hidden="true" /></a>
    </section>
  </>
}
