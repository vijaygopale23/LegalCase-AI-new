import { Background, Controls, Position, ReactFlow, ReactFlowProvider, useReactFlow } from '@xyflow/react'
import type { Edge, Node } from '@xyflow/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '../workbench/common'
import { label, References, smallButton } from './inquiry-evidence'
import type { Graph } from './inquiry-api'
import '@xyflow/react/dist/style.css'

const width = 242
const height = 74
const tones = ['#f0f5e8', '#e8f2f4', '#f6efe1', '#eeeaf6', '#f5ece7', '#e9f0f5']
const branchTone = (text: string) => tones[Array.from(text).reduce((code, letter) => (code * 31 + letter.charCodeAt(0)) % tones.length, 0)]

function wrap(text: string, size: number, maximum: number) {
  const lines: string[] = []
  for (const original of text.split(/\s+/)) {
    const word = original.slice(0, size)
    const end = lines.length - 1
    if (end >= 0 && (lines[end] + ' ' + word).length <= size) lines[end] += ' ' + word
    else if (lines.length < maximum) lines.push(word)
    else {
      lines[end] = lines[end].slice(0, size - 1) + '…'
      break
    }
  }
  return lines
}

function download(nodes: Node[], edges: Edge[]) {
  const bounds = {
    x: Math.min(...nodes.map(item => item.position.x)), y: Math.min(...nodes.map(item => item.position.y)),
    right: Math.max(...nodes.map(item => item.position.x)) + width,
    bottom: Math.max(...nodes.map(item => item.position.y)) + height,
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
  drawing.fillStyle = '#fcfdf9'; drawing.fillRect(0, 0, w, h)
  drawing.translate(40 - bounds.x, 54 - bounds.y)
  drawing.font = 'bold 18px sans-serif'; drawing.fillStyle = '#233528'
  drawing.fillText('LegalCase-AI · Evidence mind map', bounds.x, bounds.y - 25)
  const index = new Map(nodes.map(node => [node.id, node]))
  drawing.strokeStyle = '#7d8e7b'; drawing.lineWidth = 1.5
  edges.forEach(edge => {
    const from = index.get(edge.source)
    const to = index.get(edge.target)
    if (!from || !to) return
    const start = from.position.x + width
    const end = to.position.x
    const a = from.position.y + height / 2
    const b = to.position.y + height / 2
    drawing.beginPath(); drawing.moveTo(start, a)
    drawing.bezierCurveTo((start + end) / 2, a, (start + end) / 2, b, end, b)
    drawing.stroke()
  })
  nodes.forEach(node => {
    const { x, y } = node.position
    drawing.fillStyle = String(node.style?.background ?? '#e4ede1')
    drawing.beginPath(); drawing.roundRect(x, y, width, height, 9); drawing.fill(); drawing.stroke()
    drawing.fillStyle = '#233528'; drawing.font = '14px sans-serif'
    wrap(String(node.data.label), 27, 3).forEach((line, position) => drawing.fillText(line, x + 12, y + 23 + position * 17, width - 24))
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

function MapView({ graph, caseId }: { graph: Graph; caseId: string }) {
  const [search, setSearch] = useState('')
  const [kind, setKind] = useState('')
  const [expanded, setExpanded] = useState<Record<string, number>>({})
  const [selected, setSelected] = useState(graph.root)
  const [highlight, setHighlight] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [exportError, setExportError] = useState(false)
  const frame = useRef<HTMLElement>(null)
  const flow = useReactFlow()
  const index = useMemo(() => new Map(graph.nodes.map(node => [node.id, node])), [graph.nodes])
  const detail = index.get(selected) ?? index.get(graph.root)
  const connected = graph.edges.filter(edge => edge.source === detail?.id || edge.target === detail?.id)
  const neighbors = new Set(connected.flatMap(edge => [edge.source, edge.target]))
  const query = search.trim().toLowerCase()
  const matches = graph.nodes.filter(node => !['case', 'branch'].includes(node.kind) &&
    (!kind || kind === node.kind) && (!query || (node.label + ' ' + node.description).toLowerCase().includes(query)))
  const filtered = Boolean(kind || query)
  const matching = new Set(matches.map(node => node.id))
  const kinds = Array.from(new Set(graph.nodes.filter(item => !['branch', 'case'].includes(item.kind)).map(item => item.kind))).sort()
  const branches = graph.branches.map(branch => ({ ...branch, children: branch.children.filter(id => !filtered || matching.has(id)) }))
    .filter(branch => !filtered || branch.children.length > 0)
  const hasBranch = new Set(branches.flatMap(branch => branch.children))
  const extra = (filtered ? matches : highlight ? graph.nodes.filter(item => neighbors.has(item.id)) : [])
    .filter(item => !hasBranch.has(item.id) && item.kind !== 'case' && item.kind !== 'branch')
  if (extra.length) branches.push({ id: 'matches', label: filtered ? 'Other search results' : 'Connected records', children: extra.map(item => item.id) })
  const nodes: Node[] = []
  const edges: Edge[] = []
  function add(id: string, labelText: string, x: number, y: number, background: string, target: string) {
    const dimmed = highlight && selected !== graph.root && target !== selected && !neighbors.has(target) && x === 660
    nodes.push({ id, data: { label: labelText, target }, position: { x, y }, sourcePosition: Position.Right,
      targetPosition: Position.Left, style: { width, height, background, opacity: dimmed ? 0.43 : 1 },
      className: 'inquiry-map-node' + (target === selected ? ' inquiry-map-selected' : '') })
  }
  let top = 0
  branches.forEach(branch => {
    const count = expanded[branch.id] ?? (filtered ? 4 : 1)
    const children = highlight && count ? Array.from(new Set([...branch.children.filter(id => neighbors.has(id)), ...branch.children.slice(0, count)]))
      : branch.children.slice(0, count)
    const span = Math.max(children.length, 1) * 96
    const center = top + (span - 96) / 2
    const color = branchTone(branch.id)
    add(branch.id, branch.label, 330, center, color, branch.id)
    edges.push({ id: branch.id + ':edge', source: graph.root, target: branch.id })
    children.forEach((id, indexInBranch) => {
      const child = index.get(id)
      if (!child) return
      const key = branch.id + '/' + id
      add(key, wrap(child.label, 28, 3).join(' '), 660, top + indexInBranch * 96, color, id)
      edges.push({ id: key + ':edge', source: branch.id, target: key })
    })
    top += span + 18
  })
  add(graph.root, graph.nodes.find(item => item.id === graph.root)?.label ?? 'Case', 0, Math.max(0, (top - 114) / 2), '#e1eddd', graph.root)
  const fit = () => { void flow.fitView({ duration: 180, padding: 0.15, maxZoom: 1.05 }) }
  useEffect(() => {
    const onChange = () => setFullscreen(Boolean(document.fullscreenElement))
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setFullscreen(false) }
    document.addEventListener('fullscreenchange', onChange)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('fullscreenchange', onChange); document.removeEventListener('keydown', onKey) }
  }, [])
  function select(id: string) {
    setSelected(id)
    const branch = branches.find(item => item.id === id)
    if (branch) setExpanded(previous => ({ ...previous, [id]: (previous[id] ?? 1) < 5 ? 5 : 0 }))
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
    window.setTimeout(fit, 150)
  }
  return <section ref={frame} className={'panel detail-panel inquiry-map-panel' + (fullscreen ? ' inquiry-map-full' : '')}>
    <h2>Professional evidence mind map</h2>
    <div className="inquiry-filters">
      <label>Search nodes<input value={search} onChange={event => setSearch(event.target.value)} type="search" /></label>
      <label>Node type<select value={kind} onChange={event => setKind(event.target.value)}><option value="">All node types</option>
        {kinds.map(item => <option key={item}>{item}</option>)}</select></label>
    </div>
    <div className="inquiry-map-tools">
      <button className={smallButton} onClick={fit}>Fit to view</button>
      <button className={smallButton} onClick={() => void toggleFullscreen()}>{fullscreen ? 'Exit full screen' : 'Full screen'}</button>
      <button className={smallButton} onClick={() => { setSearch(''); setKind(''); setExpanded({}); setSelected(graph.root); setHighlight(false); window.setTimeout(fit, 120) }}>Reset view</button>
      <button className={smallButton} onClick={() => setExportError(!download(nodes, edges))}>Export visible map as PNG</button>
    </div>
    {exportError && <p role="alert">PNG generation is unavailable in this browser.</p>}
    {filtered && <p role="status">{matches.length ? matches.length + ' matching records' : 'No matching graph records'}</p>}
    <details className="professional-source"><summary>Expand or collapse branches</summary>
      <div className="inquiry-map-tools">{branches.map(branch => <button key={branch.id} className={smallButton}
        aria-expanded={(expanded[branch.id] ?? (filtered ? 4 : 1)) > 1} onClick={() => select(branch.id)}>{branch.label}</button>)}</div>
    </details>
    <div className="inquiry-map-canvas"><ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ maxZoom: 1.05, padding: 0.12 }}
      minZoom={0.10} maxZoom={2.5} nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, item) => select(String(item.data.target))}
      aria-label="Interactive evidence mind map"><Controls showInteractive={false} /><Background color="#d5e0d3" /></ReactFlow></div>
    {detail ? <aside className="inquiry-map-details" aria-label="Selected node">
      <div className="workspace-title"><h3>{detail.label}</h3>{detail.status && <Badge status={label(detail.status)} />}</div>
      <p>{detail.description}</p><References sources={detail.sources} caseId={caseId} />
      {detail.href && <Link className="text-link" to={'/advocate/cases/' + caseId + '/' + detail.href}>Open finding in case workspace</Link>}
      {selected !== graph.root && <div className="inquiry-map-tools"><button className={smallButton} aria-pressed={highlight}
        onClick={() => setHighlight(!highlight)}>{highlight ? 'Clear evidence highlight' : 'Highlight connected evidence'}</button></div>}
      {connected.some(edge => !['groups', 'related to'].includes(edge.kind)) && <details className="professional-source"><summary>Linked findings and evidence</summary>
        <ul className="professional-list">{connected.filter(edge => edge.kind !== 'groups').slice(0, 25).map((edge, i) => {
          const other = index.get(edge.source === detail.id ? edge.target : edge.source)
          return other && <li key={i}><button className="text-link" onClick={() => setSelected(other.id)}>{other.label}</button>
            <p>{edge.kind} · {edge.explanation}</p><References sources={edge.sources} caseId={caseId} /></li>
        })}</ul>
      </details>}
    </aside> : null}
    {branches.find(branch => branch.id === selected) && <aside><h3>{branches.find(branch => branch.id === selected)?.label}</h3>
      <button className={smallButton} onClick={() => setExpanded(previous => ({ ...previous, [selected]: (previous[selected] ?? 1) + 6 }))}>Show more in this branch</button>
    </aside>}
  </section>
}

export function InquiryMap({ graph, caseId }: { graph: Graph | null; caseId: string }) {
  return graph?.branches.length ? <ReactFlowProvider><MapView graph={graph} caseId={caseId} /></ReactFlowProvider> :
    <section className="panel detail-panel"><h2>Professional evidence mind map</h2><p>No authorized findings are available to map yet.</p></section>
}
