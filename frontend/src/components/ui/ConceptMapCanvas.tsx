import { useState } from 'react';
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';

export interface MapNode {
  id: string;
  label: string;
  x?: number;
  y?: number;
}

export interface MapEdge {
  from: string;
  to: string;
  label: string;
}

export function ConceptMapCanvas({
  nodes,
  edges,
  missingLinks = [],
  incorrectLinks = [],
  circularLinks = [],
  onMoveNode,
}: {
  nodes: MapNode[];
  edges: MapEdge[];
  missingLinks?: Array<{ from: string; to: string; reason?: string }>;
  incorrectLinks?: Array<{ from: string; to: string; reason?: string }>;
  circularLinks?: Array<{ from: string; to: string }>;
  onMoveNode?: (label: string, x: number, y: number) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [draggingNode, setDraggingNode] = useState<string | null>(null);
  const [panning, setPanning] = useState(false);
  const [dragOrigin, setDragOrigin] = useState({ x: 0, y: 0 });

  // Deterministic fallback coordinates if x/y not yet set
  const posMap = new Map<string, { x: number; y: number }>();
  nodes.forEach((n, idx) => {
    const col = idx % 3;
    const row = Math.floor(idx / 3);
    posMap.set(n.label, {
      x: n.x ?? 140 + col * 240,
      y: n.y ?? 80 + row * 120,
    });
  });

  const incorrectSet = new Set(incorrectLinks.map((l) => `${l.from}->${l.to}`));
  const circularSet = new Set(circularLinks.map((l) => `${l.from}->${l.to}`));

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-[#060b18]">
      <div className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-lg border border-slate-800 bg-[#0a1022]/90 p-1">
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(1.8, +(z + 0.15).toFixed(2)))}
          className="rounded p-1 text-slate-300 hover:bg-slate-800"
          title="Zoom In"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.15).toFixed(2)))}
          className="rounded p-1 text-slate-300 hover:bg-slate-800"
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
          className="rounded p-1 text-slate-300 hover:bg-slate-800"
          title="Reset View"
        >
          <Maximize2 className="h-3.5 w-3.5" />
        </button>
      </div>

      <svg
        viewBox="0 0 760 320"
        className="h-72 w-full select-none cursor-grab active:cursor-grabbing"
        onMouseDown={(e) => {
          setPanning(true);
          setDragOrigin({ x: e.clientX - pan.x, y: e.clientY - pan.y });
        }}
        onMouseMove={(e) => {
          if (draggingNode && onMoveNode) {
            const svgRect = e.currentTarget.getBoundingClientRect();
            const svgX = ((e.clientX - svgRect.left) / svgRect.width) * 760;
            const svgY = ((e.clientY - svgRect.top) / svgRect.height) * 320;
            onMoveNode(
              draggingNode,
              Math.round((svgX - pan.x) / zoom),
              Math.round((svgY - pan.y) / zoom)
            );
          } else if (panning) {
            setPan({ x: e.clientX - dragOrigin.x, y: e.clientY - dragOrigin.y });
          }
        }}
        onMouseUp={() => {
          setDraggingNode(null);
          setPanning(false);
        }}
        onMouseLeave={() => {
          setDraggingNode(null);
          setPanning(false);
        }}
      >
        <defs>
          <marker id="cm-arrow-ok" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,1 L7,4 L0,7 Z" fill="#3b82f6" />
          </marker>
          <marker id="cm-arrow-err" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,1 L7,4 L0,7 Z" fill="#f43f5e" />
          </marker>
          <marker id="cm-arrow-miss" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,1 L7,4 L0,7 Z" fill="#f59e0b" />
          </marker>
        </defs>

        <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
          {/* Missing prerequisite ghost links */}
          {missingLinks.map((m, i) => {
            const p1 = posMap.get(m.from);
            const p2 = posMap.get(m.to);
            if (!p1 || !p2) return null;
            return (
              <line
                key={`miss-${i}`}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke="#f59e0b"
                strokeWidth={1.6}
                strokeDasharray="5 4"
                markerEnd="url(#cm-arrow-miss)"
              />
            );
          })}

          {/* Learner edges */}
          {edges.map((e, i) => {
            const p1 = posMap.get(e.from);
            const p2 = posMap.get(e.to);
            if (!p1 || !p2) return null;
            const key = `${e.from}->${e.to}`;
            const isBad = incorrectSet.has(key) || circularSet.has(key);
            const mx = (p1.x + p2.x) / 2;
            const my = (p1.y + p2.y) / 2;
            return (
              <g key={`edge-${i}`}>
                <line
                  x1={p1.x}
                  y1={p1.y}
                  x2={p2.x}
                  y2={p2.y}
                  stroke={isBad ? '#f43f5e' : '#3b82f6'}
                  strokeWidth={2}
                  markerEnd={isBad ? 'url(#cm-arrow-err)' : 'url(#cm-arrow-ok)'}
                />
                <text x={mx} y={my - 6} textAnchor="middle" fill={isBad ? '#fda4af' : '#93c5fd'} fontSize="9.5">
                  {e.label || 'prerequisite'}
                </text>
              </g>
            );
          })}

          {/* Concept Nodes */}
          {nodes.map((n) => {
            const pos = posMap.get(n.label) || { x: 100, y: 100 };
            return (
              <g
                key={n.id}
                transform={`translate(${pos.x}, ${pos.y})`}
                onMouseDown={(ev) => {
                  ev.stopPropagation();
                  setDraggingNode(n.label);
                }}
                className="cursor-move"
              >
                <rect
                  x={-68}
                  y={-22}
                  width={136}
                  height={44}
                  rx={10}
                  fill="#0f172a"
                  stroke="#3b82f6"
                  strokeWidth={1.8}
                />
                <text x={0} y={4} textAnchor="middle" fill="#f1f5f9" fontSize="10.5" fontWeight="600">
                  {n.label.length > 20 ? `${n.label.slice(0, 18)}…` : n.label}
                </text>
              </g>
            );
          })}
        </g>
      </svg>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 px-3 py-2 text-[11px] text-slate-400">
        <span>Drag nodes to reposition · Drag background to pan · Zoom controls top-right</span>
        <div className="flex gap-3">
          <span className="text-blue-300">― Valid Link</span>
          <span className="text-amber-300">┄ Missing Prerequisite</span>
          <span className="text-rose-300">― Reversed / Circular</span>
        </div>
      </div>
    </div>
  );
}
