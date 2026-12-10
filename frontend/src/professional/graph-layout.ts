import { Position } from '@xyflow/react'
import type { Graph, GraphNode } from './inquiry-api'

export const nodeWidth = 228
export const nodeHeight = 66
const labelWidth = nodeWidth - 60
let measure: CanvasRenderingContext2D | null

export function labelLines(label: string): string[] {
  measure ??= document.createElement('canvas').getContext('2d')
  if (measure) measure.font = 'bold 16px Arial'
  const fits = (value: string) => (measure?.measureText(value).width ?? value.length * 10) <= labelWidth
  const lines: string[] = []
  let line = ''
  for (const word of label.trim().split(/\s+/)) {
    const candidate = line ? line + ' ' + word : word
    if (fits(candidate)) { line = candidate; continue }
    if (line) lines.push(line)
    line = ''
    for (const character of word) {
      if (line && !fits(line + character)) { lines.push(line); line = '' }
      line += character
    }
  }
  return [...lines, line]
}

function boxHeight(item: GraphNode) {
  return Math.max(nodeHeight, labelLines(item.label).length * 20 + 24)
}
export const colors: Record<string, string> = {
  case: '#293c82', party: '#603990', claim: '#285e98', event: '#205e8b', document: '#14654c',
  passage: '#256254', 'disputed claim': '#97384d', discrepancy: '#97384d', law: '#126468',
  issue: '#365381', gap: '#8a5213', judicial: '#592e86', 'court record': '#663f8a',
  review: '#66462a', argument: '#34536a', 'research finding': '#286467',
}
export const branchColors: [RegExp, string][] = [
  [/parties|submissions/i, '#603990'], [/financial|deposit|payment|support|document/i, '#14654c'],
  [/disput|deduction/i, '#97384d'], [/law|conditions|obligations/i, '#126468'],
  [/gaps|priorities/i, '#8a5213'], [/reasoning|operative|judicial|procedural history/i, '#592e86'],
  [/remedies/i, '#346735'],
]
export function edgeStyle(kind: string) {
  if (/contradicts|conflicts|challenges/.test(kind)) return { stroke: '#a42f4d', strokeWidth: 2.8, strokeDasharray: '7 4' }
  if (/qualif|compar|partially|requires/.test(kind)) return { stroke: '#855315', strokeWidth: 2.4, strokeDasharray: '5 4' }
  if (/governed|grounds|applie|authorit/.test(kind)) return { stroke: '#255896', strokeWidth: 2.3 }
  if (/supports|contained|extracted/.test(kind)) return { stroke: '#246b57', strokeWidth: 2.3 }
  return { stroke: '#8396b0', strokeWidth: 1.6 }
}

type Point = { x: number; y: number }
export type Placed = { item: GraphNode; position: Point; height: number; color: string; parent?: string }
type VisibleBranch = Graph['branches'][number] & { visible: string[] }

export function arrange(graph: Graph, branches: VisibleBranch[], extra: GraphNode[]) {
  const index = new Map(graph.nodes.map(node => [node.id, node]))
  const result = new Map<string, Placed>()
  const root = index.get(graph.root)
  if (!root) return result
  const radiusX = Math.max(415, branches.length * 27)
  const radiusY = Math.max(220, branches.length * 18)
  function place(item: GraphNode, center: Point, color: string, parent?: string) {
    const height = boxHeight(item)
    result.set(item.id, { item, height, position: { x: center.x - nodeWidth / 2, y: center.y - height / 2 }, color, parent })
  }
  place(root, { x: 0, y: 0 }, colors.case)
  function reserve(item: GraphNode, center: Point, vector: Point, parent: string, color = colors[item.kind] ?? '#375873') {
    const height = boxHeight(item)
    const intersects = (point: Point) => [...result.values()].some(other =>
      Math.abs(other.position.x + nodeWidth / 2 - point.x) < nodeWidth + 19 &&
      Math.abs(other.position.y + other.height / 2 - point.y) < (other.height + height) / 2 + 19)
    let next = center
    while (intersects(next)) next = { x: next.x + vector.x * 115, y: next.y + vector.y * 115 }
    place(item, next, color, parent)
  }
  branches.forEach((branch, i) => {
    const angle = -Math.PI / 2 + i * 2 * Math.PI / branches.length
    const circle = { x: Math.cos(angle), y: Math.sin(angle) }
    const item = index.get(branch.id)
    if (item) reserve(item, { x: radiusX * circle.x, y: radiusY * circle.y }, circle, root.id,
      branchColors.find(([pattern]) => pattern.test(branch.label))?.[1] ?? '#345587')
  })
  branches.forEach((branch, i) => {
    const angle = -Math.PI / 2 + i * 2 * Math.PI / branches.length
    const dx = Math.cos(angle)
    const dy = Math.sin(angle)
    branch.visible.forEach((id, j) => {
      if (result.has(id)) return
      const item = index.get(id)
      if (!item) return
      const lane = j === 0 ? 0 : (j % 4 - 1.5) * 125
      const depth = 178 + Math.floor(j / 4) * 185
      reserve(item, { x: (radiusX + depth) * dx - dy * lane, y: (radiusY + depth) * dy + dx * lane },
        { x: dx, y: dy }, branch.id)
    })
  })
  for (const item of extra) {
    if (result.has(item.id)) continue
    const edge = graph.edges.find(edge => (edge.source === item.id && result.has(edge.target)) || (edge.target === item.id && result.has(edge.source)))
    const parent = edge ? result.get(edge.source === item.id ? edge.target : edge.source) : undefined
    const x = parent?.position.x ?? radiusX
    const y = parent?.position.y ?? 0
    const angle = Math.atan2(y, x)
    const vector = { x: Math.cos(angle), y: Math.sin(angle) }
    reserve(item, { x: x + nodeWidth / 2 + 210 * vector.x, y: y + (parent?.height ?? nodeHeight) / 2 + 150 * vector.y },
      vector, parent?.item.id ?? root.id)
  }
  return result
}

export function arrangeRelationships(root: GraphNode, neighbors: GraphNode[]) {
  const tallest = Math.max(boxHeight(root), ...neighbors.map(boxHeight))
  const depth = Math.max(350, tallest * 2, neighbors.length * Math.max(65, tallest / 3))
  return new Map<string, Placed>([root, ...neighbors].map((item, index) => {
    const angle = (index - 1) * 2 * Math.PI / Math.max(neighbors.length, 1) - Math.PI / 2
    const height = boxHeight(item)
    const x = index === 0 ? 0 : Math.cos(angle) * depth
    const y = index === 0 ? 0 : Math.sin(angle) * depth * .72
    return [item.id, { item, height, position: { x: x - nodeWidth / 2, y: y - height / 2 }, color: colors[item.kind] ?? '#375873' }]
  }))
}

export function orientation(from: Point, to: Point) {
  const x = to.x - from.x
  const y = to.y - from.y
  if (Math.abs(x) / nodeWidth >= Math.abs(y) / nodeHeight) return x >= 0 ? [Position.Right, Position.Left] : [Position.Left, Position.Right]
  return y >= 0 ? [Position.Bottom, Position.Top] : [Position.Top, Position.Bottom]
}
