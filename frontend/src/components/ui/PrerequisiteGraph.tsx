import { useMemo, useState } from 'react';
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';

export interface GraphNode {
  id: number;
  name: string;
  difficulty_level: number;
  mastery: number | null; // 0..1
  status: string;
  prerequisite_ids: number[];
}

export function PrerequisiteGraph({
  nodes,
  selectedId,
  onSelectNode,
}: {
  nodes: GraphNode[];
  selectedId: number | null;
  onSelectNode: (id: number) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });

  // Layout nodes by difficulty_level tier horizontally
  const positioned = useMemo(() => {
    const byTier = new Map<number, GraphNode[]>();
    for (const n of nodes) {
      const list = byTier.get(n.difficulty_level) || [];
      list.push(n);
      byTier.set(n.difficulty_level, list);
    }
    const tiers = Array.from(byTier.keys()).sort((a, b) => a - b);
    const map = new Map<number, { x: number; y: number; node: GraphNode }>();
    tiers.forEach((tier, tIdx) => {
      const list = byTier.get(tier) || [];
      const x = 90 + tIdx * 175;
      list.forEach((node, nIdx) => {
        const y = 70 + nIdx * 110 + (list.length === 1 ? 55 : 0);
        map.set(node.id, { x, y, node });
      });
    });
    return map;
  }, [nodes]);

  const edges = useMemo(() => {
    const res: Array<{ from: number; to: number }> = [];
    for (const n of nodes) {
      for (const pid of n.prerequisite_ids) {
        if (positioned.has(pid) && positioned.has(n.id)) {
          res.push({ from: pid, to: n.id });
        }
      }
    }
    return res;
  }, [nodes, positioned]);

  const getNodeColor = (n: GraphNode) => {
    if (n.mastery === null || n.status === 'insufficient_data') {
      return { fill: '#1e293b', stroke: '#f59e0b', text: '#fcd34d' };
    }
    if (n.mastery >= 0.75) {
      return { fill: '#064e3b', stroke: '#10b981', text: '#6ee7b7' };
    }
    if (n.mastery >= 0.5) {
      return { fill: '#1e3a8a', stroke: '#3b82f6', text: '#93c5fd' };
    }
    return { fill: '#4c1d95', stroke: '#8b5cf6', text: '#c4b5fd' };
  };

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-[#060b18]">
      {/* Controls */}
      <div className="absolute right-3 top-3 z-10 flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#0a1022]/90 p-1 backdrop-blur">
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(1.8, +(z + 0.15).toFixed(2)))}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800"
          title="Zoom In"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.15).toFixed(2)))}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800"
          title="Zoom Out"
        >
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => {
            setZoom(1);
            setPan({ x: 0, y: 0 });
          }}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800"
          title="Reset View"
        >
          <Maximize2 className="h-3.5 w-3.5" />
        </button>
      </div>

      <svg
        viewBox="0 0 920 320"
        className="h-72 w-full cursor-grab active:cursor-grabbing select-none"
        onMouseDown={(e) => {
          setDragging(true);
          setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
        }}
        onMouseMove={(e) => {
          if (!dragging) return;
          setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
        }}
        onMouseUp={() => setDragging(false)}
        onMouseLeave={() => setDragging(false)}
      >
        <defs>
          <marker id="arrow-prereq" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,1 L7,4 L0,7 Z" fill="#64748b" />
          </marker>
          <marker id="arrow-active" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,1 L7,4 L0,7 Z" fill="#60a5fa" />
          </marker>
        </defs>

        <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
          {edges.map((e) => {
            const src = positioned.get(e.from)!;
            const dst = positioned.get(e.to)!;
            const isHighlighted = selectedId === e.from || selectedId === e.to;
            return (
              <line
                key={`${e.from}-${e.to}`}
                x1={src.x + 62}
                y1={src.y}
                x2={dst.x - 66}
                y2={dst.y}
                stroke={isHighlighted ? '#60a5fa' : '#475569'}
                strokeWidth={isHighlighted ? 2.2 : 1.4}
                markerEnd={isHighlighted ? 'url(#arrow-active)' : 'url(#arrow-prereq)'}
              />
            );
          })}

          {Array.from(positioned.values()).map(({ x, y, node }) => {
            const colors = getNodeColor(node);
            const isSelected = selectedId === node.id;
            const pct = node.mastery !== null ? `${Math.round(node.mastery * 100)}%` : 'N/A';
            return (
              <g
                key={node.id}
                transform={`translate(${x}, ${y})`}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSelectNode(node.id);
                }}
                className="cursor-pointer"
              >
                <rect
                  x={-64}
                  y={-26}
                  width={128}
                  height={52}
                  rx={10}
                  fill={colors.fill}
                  stroke={isSelected ? '#f8fafc' : colors.stroke}
                  strokeWidth={isSelected ? 2.5 : 1.6}
                />
                <text
                  x={0}
                  y={-4}
                  textAnchor="middle"
                  fill="#f1f5f9"
                  fontSize="10.5"
                  fontWeight="600"
                >
                  {node.name.length > 18 ? `${node.name.slice(0, 16)}…` : node.name}
                </text>
                <text x={0} y={13} textAnchor="middle" fill={colors.text} fontSize="10">
                  {node.status === 'insufficient_data' ? `Prior ${pct}` : `Mastery ${pct}`}
                </text>
              </g>
            );
          })}
        </g>
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 px-4 py-2 text-[11px] text-slate-400">
        <span>Drag to pan · Use controls to zoom · Click any concept node to inspect</span>
        <div className="flex items-center gap-3">
          <span className="text-emerald-300">● &gt;=75%</span>
          <span className="text-blue-300">● 50–74%</span>
          <span className="text-amber-300">● Insufficient / &lt;50%</span>
        </div>
      </div>
    </div>
  );
}
