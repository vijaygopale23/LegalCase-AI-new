import { Background, Controls, MiniMap, Position, ReactFlow } from '@xyflow/react'
import { useMemo, useState } from 'react'
import { SourceList, Badge } from './common'
import type { WorkbenchView } from './api'
import '@xyflow/react/dist/style.css'

export function MindMap({ value, caseId }: { value: WorkbenchView; caseId: string }) {
  const [kind, setKind] = useState('all')
  const [selected, setSelected] = useState('')
  const kinds = [...new Set(value.nodes.map((item) => item.kind))]
  const { nodes, edges } = useMemo(() => {
    const shown = kind === 'all' ? value.nodes : value.nodes.filter((item) => item.kind === kind)
    const ids = new Set(shown.map((item) => item.id))
    return {
      nodes: shown.map((item, index) => ({
        id: item.id,
        position: kind === 'all' ? { x: item.x, y: item.y } : { x: (index % 3) * 210, y: Math.floor(index / 3) * 90 },
        data: { label: item.label.slice(0, 75) }, sourcePosition: Position.Right, targetPosition: Position.Left,
        className: 'mind-map-node mind-map-' + item.kind,
      })),
      edges: value.edges.filter((item) => ids.has(item.source) && ids.has(item.target)).map((item) => ({
        id: item.id, source: item.source, target: item.target, label: item.kind.replaceAll('_', ' '),
      })),
    }
  }, [kind, value.nodes, value.edges])
  const node = value.nodes.find((item) => item.id === selected)
  const edge = value.edges.find((item) => item.id === selected)

  return <div className="phase-stack">
    <section className="panel detail-panel">
      <div className="workspace-title"><div><h2>Evidence mind map</h2><p className="muted">Select a node or relationship to inspect the original material.</p></div>
        <label className="workspace-filter">Show <select value={kind} onChange={(event) => { setKind(event.target.value); setSelected('') }}>
          <option value="all">All nodes</option>{kinds.map((item) => <option key={item} value={item}>{item}</option>)}
        </select></label>
      </div>
      {nodes.length ? <div className="mind-map">
        <ReactFlow key={kind} nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.16, maxZoom: 1.1 }} minZoom={0.12} maxZoom={2.5}
          nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, item) => setSelected(item.id)}
          onEdgeClick={(_, item) => setSelected(item.id)} aria-label="Interactive evidence mind map">
          <Background color="#d2ddeb" /><MiniMap pannable zoomable /><Controls showInteractive={false} />
        </ReactFlow>
      </div> : <p className="muted workspace-empty">Add case records or documents to generate the graph.</p>}
    </section>
    {(node || edge) && <section className="panel detail-panel"><div className="workspace-title"><h2>{node?.label ?? edge?.kind.replaceAll('_', ' ')}</h2>
      {node && <Badge status={node.status} />}</div><SourceList items={node?.sources ?? edge?.references ?? []} caseId={caseId} /></section>}
  </div>
}
