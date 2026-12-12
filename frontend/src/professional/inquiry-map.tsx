import { Background, Controls, Handle, MarkerType, MiniMap, Position, ReactFlow, ReactFlowProvider, useReactFlow } from '@xyflow/react'
import type { NodeProps } from '@xyflow/react'
import { BookOpen, CircleHelp, FileText, GitBranch, Landmark, ListChecks, Scale, Split, Users } from 'lucide-react'
import type { Edge, Node } from '@xyflow/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '../workbench/common'
import { label, References, ReviewControl, smallButton } from './inquiry-evidence'
import type { Graph, Target } from './inquiry-api'
import type { SaveReview } from './inquiry-evidence'
import { arrange, arrangeRelationships, edgeStyle, labelLines, nodeHeight, nodeWidth as width, orientation } from './graph-layout'
import '@xyflow/react/dist/style.css'

const icons = { case: Scale, branch: GitBranch, party: Users, document: FileText, passage: FileText, law: BookOpen,
  issue: CircleHelp, gap: ListChecks, judicial: Landmark, discrepancy: Split }
const positions = [Position.Top, Position.Right, Position.Bottom, Position.Left]
function GraphCard({ data }: NodeProps) {
  const kind = String(data.kind)
  const Icon = icons[kind as keyof typeof icons] ?? GitBranch
  return <div className="pro-graph-card" title={String(data.label)}>
    {positions.map(side => <Handle key={'in-' + side} type="target" id={side} position={side} />)}
    {positions.map(side => <Handle key={'out-' + side} type="source" id={side} position={side} />)}
    <Icon size={19} style={{color: kind === 'case' ? '#bfdbfe' : String(data.color)}} aria-hidden="true" /><span>{labelLines(String(data.label)).map((line, index) => <span key={index}>{line}</span>)}</span>
  </div>
}
const nodeTypes = { evidence: GraphCard }

function download(nodes: Node[], edges: Edge[]) {
  const heightOf = (node: Node) => Number(node.style?.height ?? nodeHeight)
  const bounds = {
    x: Math.min(...nodes.map(item => item.position.x)), y: Math.min(...nodes.map(item => item.position.y)),
    right: Math.max(...nodes.map(item => item.position.x)) + width,
    bottom: Math.max(...nodes.map(item => item.position.y + heightOf(item))),
  }
  const canvas = document.createElement('canvas')
  const drawing = canvas.getContext('2d')
  if (!drawing) return false
  const w = bounds.right - bounds.x + 80
  const h = bounds.bottom - bounds.y + 100
  const scale = Math.min(1.5, 7000 / Math.max(w, h))
  canvas.width = Math.round(w * scale)
  canvas.height = Math.round(h * scale)
  drawing.scale(scale, scale)
  drawing.fillStyle = '#f8fafc'; drawing.fillRect(0, 0, w, h)
  drawing.translate(40 - bounds.x, 54 - bounds.y)
  drawing.font = 'bold 18px sans-serif'; drawing.fillStyle = '#0f172a'
  drawing.fillText('LegalCase-AI Â· Evidence mind map', bounds.x, bounds.y - 25)
  const index = new Map(nodes.map(node => [node.id, node]))
  edges.forEach(edge => {
    const from = index.get(edge.source)
    const to = index.get(edge.target)
    if (!from || !to) return
    const a = { x: from.position.x + width / 2, y: from.position.y + heightOf(from) / 2 }
    const b = { x: to.position.x + width / 2, y: to.position.y + heightOf(to) / 2 }
    drawing.strokeStyle = String(edge.style?.stroke ?? '#64748b')
    drawing.lineWidth = Number(edge.style?.strokeWidth ?? 1.5)
    drawing.setLineDash(edge.style?.strokeDasharray ? [7, 4] : [])
    drawing.beginPath(); drawing.moveTo(a.x, a.y)
    drawing.bezierCurveTo(a.x, (a.y + b.y) / 2, b.x, (a.y + b.y) / 2, b.x, b.y)
    drawing.stroke()
  })
  drawing.setLineDash([])
  nodes.forEach(node => {
    const { x, y } = node.position
    drawing.fillStyle = String(node.style?.background ?? '#345587')
    drawing.beginPath(); drawing.roundRect(x, y, width, heightOf(node), 10); drawing.fill()
    drawing.strokeStyle = String(node.data.color); drawing.lineWidth = 2; drawing.stroke()
    drawing.fillStyle = node.data.kind === 'case' ? '#fff' : '#172554'; drawing.font = 'bold 14px sans-serif'
    labelLines(String(node.data.label)).forEach((line, position) => drawing.fillText(line, x + 15, y + 25 + position * 17, width - 30))
  })
  canvas.toBlob(blob => {
    if (!blob) return
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url; anchor.download = 'legalcase-evidence-map.png'; anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }, 'image/png')
  return true
}

type MapProps = { graph: Graph | null; caseId: string; targets: Record<string, Target>; save: SaveReview; busy: boolean;
  allowExport: () => Promise<boolean> }

function MapView({ graph, caseId, targets, save, busy, allowExport }: MapProps & { graph: Graph }) {
  const [search, setSearch] = useState('')
  const [kind, setKind] = useState('')
  const [expanded, setExpanded] = useState<Record<string, number>>({})
  const [selected, setSelected] = useState(graph.root)
  const [highlight, setHighlight] = useState(false)
  const [detailsOpen, setDetailsOpen] = useState(true)
  const [fullscreen, setFullscreen] = useState(false)
  const [exportError, setExportError] = useState('')
  const [exporting, setExporting] = useState(false)
  const frame = useRef<HTMLElement>(null)
  const flow = useReactFlow()
  const index = useMemo(() => new Map(graph.nodes.map(node => [node.id, node])), [graph.nodes])
  const detail = index.get(selected) ?? index.get(graph.root)
  const connected = graph.edges.filter(edge => edge.source === detail?.id || edge.target === detail?.id)
  const relationship = (edge: Graph['edges'][number]) => !['groups', 'related to'].includes(edge.kind)
  const links = connected.filter(relationship)
  const focusedNeighbors = [...new Set(links.flatMap(edge => [edge.source, edge.target]))]
    .filter(id => id !== detail?.id).map(id => index.get(id)).filter(item => item !== undefined)
  const query = search.trim().toLowerCase()
  const matches = graph.nodes.filter(node => !['case', 'branch'].includes(node.kind) &&
    (!kind || kind === node.kind) && (!query || (node.label + ' ' + node.description).toLowerCase().includes(query)))
  const filtered = Boolean(kind || query)
  const matching = new Set(matches.map(node => node.id))
  const kinds = Array.from(new Set(graph.nodes.filter(item => !['branch', 'case'].includes(item.kind)).map(item => item.kind))).sort()
  const focusBranches = graph.branches.filter(branch => /disput|reasoning|support|law/i.test(branch.label))
  const parentFor = new Map(graph.branches.flatMap(branch => branch.children.map(id => [id, branch.id] as const)))
  const crossLinks = graph.edges.filter(edge => /contradicts|qualifies|supports|governed/.test(edge.kind)
    && parentFor.has(edge.source) && parentFor.has(edge.target) && parentFor.get(edge.source) !== parentFor.get(edge.target)).slice(0, 2)
  const crossNodes = new Set(crossLinks.flatMap(edge => [edge.source, edge.target]))
  const branches = graph.branches.map(branch => {
    const eligible = branch.children.filter(id => !filtered || matching.has(id))
    const visible = eligible.slice(0, expanded[branch.id] ?? (filtered ? 4 : focusBranches.slice(0, 2).includes(branch) ? 1 : 0))
    return { ...branch, visible: filtered || expanded[branch.id] !== undefined ? visible : [...new Set([...eligible.filter(id => crossNodes.has(id)), ...visible])] }
  })
  const additional = (filtered ? matches.slice(0, 18) : graph.nodes.filter(item => item.id === detail?.id))
    .filter(item => !['case', 'branch'].includes(item.kind))
  const focused = highlight && detail && focusedNeighbors.length > 0
  const placed = focused ? arrangeRelationships(detail, focusedNeighbors.slice(0, 8)) : arrange(graph, branches, additional)
  const nodes: Node[] = [...placed.values()].map(({ item, position, height, color }) => ({
    id: item.id, type: 'evidence', position, data: { label: item.label, kind: item.kind, color },
    ariaLabel: item.kind + ': ' + item.label, selected: item.id === detail?.id,
    style: { width, height, background: item.id === graph.root ? '#172554' : '#ffffff', borderLeft: '5px solid ' + color },
    className: 'inquiry-map-node' + (item.id === graph.root ? ' pro-graph-root' : ''),
  }))
  const edges: Edge[] = graph.edges.filter(edge => placed.has(edge.source) && placed.has(edge.target) && (!focused || links.includes(edge))).map(edge => {
    const [sourceHandle, targetHandle] = orientation(placed.get(edge.source)!.position, placed.get(edge.target)!.position)
    const emphasized = (detail?.id !== graph.root && connected.includes(edge) && relationship(edge)) || (!filtered && !focused && crossLinks.includes(edge))
    const style = edgeStyle(edge.kind)
    return { id: [edge.source, edge.kind, edge.target].join('|'), source: edge.source, target: edge.target, sourceHandle, targetHandle,
      type: 'default', label: emphasized ? edge.kind : undefined, labelShowBg: true, labelBgPadding: [5, 3],
      labelStyle: { fontSize: 12, fontWeight: 700 }, labelBgStyle: { fill: '#ffffff' },
      style: { ...style, strokeWidth: emphasized ? style.strokeWidth + .55 : style.strokeWidth, opacity: highlight && !connected.includes(edge) ? .27 : 1 },
      markerEnd: relationship(edge) ? { type: MarkerType.ArrowClosed, color: style.stroke, width: 14, height: 14 } : undefined }
  })
  function fit() {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    void flow.fitView({ duration: reduced ? 0 : 180, padding: '24px', maxZoom: 1.12 })
  }
  function fitAfterUpdate() { requestAnimationFrame(() => requestAnimationFrame(fit)) }
  useEffect(() => {
    const canvas = frame.current?.querySelector('.inquiry-map-canvas')
    if (!canvas) return
    let previousWidth = canvas.clientWidth
    let pending = 0
    const observer = new ResizeObserver(() => {
      const width = canvas.clientWidth
      if (!width || width === previousWidth) return
      previousWidth = width
      cancelAnimationFrame(pending)
      pending = requestAnimationFrame(() => { void flow.fitView({ duration: 0, padding: '24px', maxZoom: 1.12 }) })
    })
    observer.observe(canvas)
    return () => { observer.disconnect(); cancelAnimationFrame(pending) }
  }, [flow])
  useEffect(() => {
    const onChange = () => setFullscreen(Boolean(document.fullscreenElement))
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setFullscreen(false) }
    document.addEventListener('fullscreenchange', onChange)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('fullscreenchange', onChange); document.removeEventListener('keydown', onKey) }
  }, [])
  function select(id: string, toggle = false) {
    setSelected(id)
    if (toggle) {
      setHighlight(false)
      setExpanded(previous => ({ ...previous, [id]: previous[id] ? 0 : 4 }))
      fitAfterUpdate()
    }
  }
  async function toggleFullscreen() {
    if (fullscreen) {
      if (document.fullscreenElement) await document.exitFullscreen()
      else setFullscreen(false)
    } else {
      try {
        if (frame.current?.requestFullscreen) await frame.current.requestFullscreen()
        else setFullscreen(true)
      } catch { setFullscreen(true) }
    }
    fitAfterUpdate()
  }
  async function exportMap() {
    setExportError(''); setExporting(true)
    try {
      if (!await allowExport()) { setExportError('The case or evidence has changed. Refresh the graph before exporting.'); return }
      if (!download(nodes, edges)) setExportError('PNG generation is unavailable in this browser.')
    } catch {
      setExportError('The current scope could not be verified. Refresh the graph before exporting.')
    } finally { setExporting(false) }
  }
  const branch = branches.find(item => item.id === detail?.id)
  const review = detail ? targets[detail.id] : undefined
  return <section ref={frame} className={'panel detail-panel inquiry-map-panel' + (fullscreen ? ' inquiry-map-full' : '')}>
    <header className="pro-graph-header"><div><h2>Professional evidence mind map</h2><p className="muted">Expand a branch or select a finding to trace its sources.</p></div>
      <div className="inquiry-map-tools"><button className={smallButton} onClick={fit}>Fit to view</button>
        <button className={smallButton} aria-expanded={detailsOpen} aria-controls="inquiry-node-details" onClick={() => { setDetailsOpen(!detailsOpen); fitAfterUpdate() }}>{detailsOpen ? 'Hide node details' : 'Show node details'}</button>
        <button className={smallButton} onClick={() => void toggleFullscreen()}>{fullscreen ? 'Exit full screen' : 'Full screen'}</button>
        <button className={smallButton} onClick={() => { setSearch(''); setKind(''); setExpanded({}); setSelected(graph.root); setHighlight(false); fitAfterUpdate() }}>Reset view</button>
        <button className={smallButton} disabled={exporting} onClick={() => void exportMap()}>Export visible map as PNG</button></div>
    </header>
    <div className="inquiry-filters"><label>Search nodes<input value={search} onChange={event => { setSearch(event.target.value); fitAfterUpdate() }} type="search" /></label>
      <label>Node type<select value={kind} onChange={event => { setKind(event.target.value); fitAfterUpdate() }}><option value="">All node types</option>
        {kinds.map(item => <option key={item}>{item}</option>)}</select></label>
      {filtered && <p role="status">{matches.length ? matches.length + ' matching records' : 'No matching graph records'}</p>}</div>
    {exportError && <p role="alert">{exportError}</p>}
    <div className={'pro-graph-workspace' + (detailsOpen ? '' : ' pro-graph-expanded')}>
      <div className="inquiry-map-canvas"><ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ maxZoom: 1.05, padding: '24px' }}
        minZoom={.10} maxZoom={2.5} nodesDraggable={false} nodesConnectable={false} onlyRenderVisibleElements
        onNodeClick={(_, item) => select(item.id, item.data.kind === 'branch')} onKeyDown={event => {
          const target = event.target instanceof HTMLElement ? event.target.closest<HTMLElement>('.react-flow__node') : null
          const id = target?.dataset.id
          if (id && (event.key === 'Enter' || event.key === ' ')) select(id, index.get(id)?.kind === 'branch')
        }} aria-label="Interactive evidence mind map">
        <Controls showInteractive={false} /><MiniMap pannable zoomable nodeColor={node => String(node.data.color)} ariaLabel="Graph minimap" />
        <Background color="#d2dce9" gap={22} />
      </ReactFlow></div>
      {detail && <aside id="inquiry-node-details" className="inquiry-map-details" hidden={!detailsOpen} aria-label="Selected node" aria-live="polite">
        <p className="pro-graph-category">{label(detail.kind)}</p><h3>{detail.label}</h3>
        {detail.status && <Badge status={label(detail.status)} />}<p>{detail.description}</p>
        {branch && <><button className={smallButton} aria-expanded={Boolean(expanded[branch.id])} onClick={() => select(branch.id, true)}>
          {expanded[branch.id] ? 'Collapse branch' : 'Expand branch'}</button>
          {!!expanded[branch.id] && branch.visible.length < branch.children.length && <button className={smallButton}
            onClick={() => { setExpanded(previous => ({ ...previous, [branch.id]: previous[branch.id] + 6 })); fitAfterUpdate() }}>Show more in this branch</button>}
          <ul className="pro-graph-related">{branch.children.slice(0, Math.max(branch.visible.length, 5)).map(id => <li key={id}>
            <button type="button" className="text-link" onClick={() => select(id)}>{index.get(id)?.label}</button></li>)}</ul></>}
        {detail.sources.length > 0 && <details className="professional-source"><summary>Original sources ({detail.sources.length})</summary><References sources={detail.sources} caseId={caseId} /></details>}
        {detail.href && <Link className="text-link" to={'/advocate/cases/' + caseId + '/' + detail.href}>Open finding in case workspace</Link>}
        {detail.id !== graph.root && links.length > 0 && <button className={smallButton} aria-pressed={!!focused}
          onClick={() => { setHighlight(!highlight); fitAfterUpdate() }}>{highlight ? 'Clear evidence highlight' : 'Highlight connected evidence'}</button>}
        {focused && focusedNeighbors.length > 8 && <p className="muted">Eight connected nodes are shown. The list includes further relationships.</p>}
        {!!links.length && <details className="professional-source"><summary>Why are these connected? ({links.length})</summary>
          <ul className="professional-list">{links.slice(0, 24).map(edge => {
            const other = index.get(edge.source === detail.id ? edge.target : edge.source)
            return other && <li key={[edge.source, edge.kind, edge.target].join('|')}><button className="text-link" onClick={() => select(other.id)}>{other.label}</button>
              <p><Badge status={label(edge.kind)} /></p><p>{edge.explanation}</p>
              {other.status && <p className="muted">Linked finding · {label(other.status)}</p>}
              {edge.sources.length > 0 ? <References sources={edge.sources} caseId={caseId} /> :
                <p className="muted">No separate source reference is recorded for this relationship.</p>}</li>
          })}</ul></details>}
        {review && <ReviewControl key={review.id + review.basis + review.review?.reviewed_at} target={review} caseId={caseId} save={save} busy={busy} />}
      </aside>}
    </div>
    <div className="pro-graph-legend" aria-label="Graph relationships"><span><i /> Supports</span><span><i /> Qualifies or needs verification</span><span><i /> Contradicts</span><span><i /> Governing law</span></div>
    <div className="pro-node-legend" aria-label="Node colors">
      {Object.entries({ Case: '#293c82', Parties: '#603990', Facts: '#285e98', Evidence: '#14654c', Disputed: '#97384d',
        Law: '#126468', Gaps: '#8a5213', Remedies: '#346735', 'Court reasoning': '#592e86' }).map(([title, color]) =>
        <span key={title} style={{ background: color }}>{title}</span>)}</div>
    <details className="professional-source pro-graph-browse"><summary>Browse branches and findings as a list</summary>
      {branches.map(item => <details key={item.id}><summary>{item.label} ({item.children.length})</summary><ul className="pro-graph-related">
        {item.children.filter(id => !filtered || matching.has(id)).slice(0, 40).map(id => <li key={id}><button type="button" className="text-link"
          onClick={() => select(id)}>{index.get(id)?.label}</button></li>)}</ul></details>)}
      {filtered && <ul className="pro-graph-related">{matches.slice(0, 30).map(item => <li key={item.id}><button type="button" className="text-link"
        onClick={() => select(item.id)}>{item.label}</button></li>)}</ul>}
    </details>
  </section>
}

export function InquiryMap(props: MapProps) {
  return props.graph?.branches.length ? <ReactFlowProvider><MapView {...props} graph={props.graph} /></ReactFlowProvider> :
    <section className="panel detail-panel"><h2>Professional evidence mind map</h2><p>No authorized findings are available to map yet.</p></section>
}
