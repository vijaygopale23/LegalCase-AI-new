import { Link } from 'react-router-dom'
import type { Reference } from './studio-api'

function tableCells(line: string) {
  return line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim())
}

function inlineText(text: string) {
  return text.split(/(\*\*[^*\n]+\*\*|\*[^*\n]+\*)/).map((part, index) => part.startsWith('**') && part.endsWith('**') && part.length > 4
    ? <strong key={index}>{part.slice(2, -2)}</strong> : /^\*[^*]+\*$/.test(part) ? <em key={index}>{part.slice(1, -1)}</em> : part)
}

export function TextBlocks({ text }: { text: string }) {
  const lines = text.split(/\r?\n/)
  const blocks = []
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index].trim()
    if (!line) continue
    if (/^\|.*\|$/.test(line)) {
      const start = index
      const rows = [tableCells(line)]
      while (index + 1 < lines.length && /^\|.*\|$/.test(lines[index + 1].trim())) rows.push(tableCells(lines[++index]))
      const header = rows[0]
      blocks.push(<div key={start} className="workspace-table studio-table"><table>
        <thead><tr>{header.map((value, column) => <th key={column} scope="col">{value}</th>)}</tr></thead>
        <tbody>{rows.slice(1).filter(row => row.length === header.length && !row.every(value => /^:?-+:?$/.test(value))).map((row, rowId) =>
          <tr key={rowId}>{row.map((value, cell) => <td key={cell}>{value}</td>)}</tr>)}</tbody>
      </table></div>)
    } else if (/^(?:[-*]|\d+[.)])\s/.test(line)) {
      const start = index
      const numbered = /^\d/.test(line)
      const pattern = numbered ? /^\d+[.)]\s+/ : /^[-*]\s+/
      const items = [line.replace(pattern, '')]
      while (index + 1 < lines.length && pattern.test(lines[index + 1].trim())) items.push(lines[++index].trim().replace(pattern, ''))
      const List = numbered ? 'ol' : 'ul'
      blocks.push(<List key={start}>{items.map((item, position) => <li key={position}>{inlineText(item)}</li>)}</List>)
    } else if (/^#{1,6}\s+/.test(line)) {
      blocks.push(<h4 key={index}>{line.replace(/^#{1,6}\s+/, '')}</h4>)
    } else if (line.startsWith('> ')) {
      blocks.push(<blockquote key={index}>{line.slice(2)}</blockquote>)
    } else {
      blocks.push(<p key={index}>{inlineText(line)}</p>)
    }
  }
  return <>{blocks}</>
}

function safeSource(link: string) {
  try {
    const parsed = new URL(link)
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password ? parsed.href : ''
  } catch { return '' }
}

export function ResearchSources({ sources, caseId }: { sources: Reference[]; caseId?: string }) {
  return <div className="studio-sources">{Array.from(new Map(sources.map(source => [source.id, source])).values()).map(source => {
    const url = safeSource(source.link)
    return <details className="professional-source" key={source.id}>
      <summary>{source.title} · {source.provision || source.section}</summary>
      {source.excerpt && <blockquote>{source.excerpt}</blockquote>}
      {source.context && source.context !== source.excerpt && <p>{source.context}</p>}
      <p className="muted">{[source.publisher, source.jurisdiction, source.version, source.retrieved_on].filter(Boolean).join(' · ')}</p>
      {source.verification && <p className="muted">{source.verification}</p>}
      {url && <a className="text-link" href={url} rel="noopener noreferrer" target="_blank">Open official source</a>}
      {caseId && source.document_id && <Link className="text-link" to={'/advocate/cases/' + caseId + '/documents?' +
        new URLSearchParams({ document: source.document_id, ...(source.passage_id ? { passage: source.passage_id } : {}) })}>Open original passage</Link>}
    </details>
  })}</div>
}
