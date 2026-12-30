import React from "react";
import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/primitives";

export interface CanvasOverlayShape {
  id?: number;
  label: string;
  type: "restricted" | "counting_line" | "crowd" | "direction";
  points: number[][];
}

interface ZoneCanvasEditorProps {
  backgroundUrl?: string | null;
  mode: "restricted" | "counting_line" | "crowd" | "direction" | "calibration_2pt" | "calibration_4pt";
  draftPoints: number[][];
  onChangePoints: (pts: number[][]) => void;
  existingShapes?: CanvasOverlayShape[];
  aspectWidth?: number;
  aspectHeight?: number;
}

export function ZoneCanvasEditor({
  backgroundUrl,
  mode,
  draftPoints,
  onChangePoints,
  existingShapes = [],
  aspectWidth = 640,
  aspectHeight = 360,
}: ZoneCanvasEditorProps) {
  const maxPoints =
    mode === "counting_line" || mode === "calibration_2pt"
      ? 2
      : mode === "calibration_4pt"
      ? 4
      : 20;

  const handleClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (draftPoints.length >= maxPoints) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    onChangePoints([...draftPoints, [Number(nx.toFixed(4)), Number(ny.toFixed(4))]]);
  };

  const toSvg = (pt: number[]) => [pt[0] * aspectWidth, pt[1] * aspectHeight];

  const colorFor = (type: string) => {
    if (type === "counting_line") return "#38BDF8";
    if (type === "crowd") return "#F59E0B";
    if (type === "direction") return "#A78BFA";
    return "#F87171";
  };

  const draftColor =
    mode === "calibration_2pt" || mode === "calibration_4pt" ? "#34D399" : colorFor(mode);

  return (
    <div className="space-y-2">
      <div className="relative overflow-hidden rounded-md border border-border-strong bg-black">
        {backgroundUrl ? (
          <img
            src={backgroundUrl}
            alt="Camera reference"
            className="block w-full select-none object-contain"
            draggable={false}
          />
        ) : (
          <div
            className="flex w-full items-center justify-center bg-[#0D1117] text-xs text-muted"
            style={{ aspectRatio: `${aspectWidth} / ${aspectHeight}` }}
          >
            Click to place normalized coordinates (start the camera to draw directly over live video)
          </div>
        )}

        <svg
          viewBox={`0 0 ${aspectWidth} ${aspectHeight}`}
          className="absolute inset-0 h-full w-full cursor-crosshair"
          onClick={handleClick}
        >
          {/* Subtle coordinate grid */}
          {[0.25, 0.5, 0.75].map((f) => (
            <g key={f} opacity={0.18}>
              <line x1={f * aspectWidth} y1={0} x2={f * aspectWidth} y2={aspectHeight} stroke="#64748B" strokeDasharray="4 4" />
              <line x1={0} y1={f * aspectHeight} x2={aspectWidth} y2={f * aspectHeight} stroke="#64748B" strokeDasharray="4 4" />
            </g>
          ))}

          {existingShapes.map((sh, idx) => {
            const c = colorFor(sh.type);
            if (sh.type === "counting_line" && sh.points.length >= 2) {
              const [x1, y1] = toSvg(sh.points[0]);
              const [x2, y2] = toSvg(sh.points[1]);
              return (
                <g key={sh.id ?? idx}>
                  <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={c} strokeWidth={2.5} />
                  <text x={(x1 + x2) / 2 + 6} y={(y1 + y2) / 2 - 6} fill={c} fontSize={12} fontFamily="JetBrains Mono">
                    {sh.label}
                  </text>
                </g>
              );
            }
            if (sh.points.length >= 3) {
              const ptsStr = sh.points.map((p) => toSvg(p).join(",")).join(" ");
              const [lx, ly] = toSvg(sh.points[0]);
              return (
                <g key={sh.id ?? idx}>
                  <polygon points={ptsStr} fill={c} fillOpacity={0.14} stroke={c} strokeWidth={2} />
                  <text x={lx + 4} y={Math.max(14, ly - 6)} fill={c} fontSize={12} fontFamily="JetBrains Mono">
                    {sh.label}
                  </text>
                </g>
              );
            }
            return null;
          })}

          {draftPoints.length >= 2 &&
          (mode === "counting_line" || mode === "calibration_2pt") ? (
            <line
              x1={toSvg(draftPoints[0])[0]}
              y1={toSvg(draftPoints[0])[1]}
              x2={toSvg(draftPoints[1])[0]}
              y2={toSvg(draftPoints[1])[1]}
              stroke={draftColor}
              strokeWidth={3}
              strokeDasharray="6 3"
            />
          ) : null}

          {draftPoints.length >= 3 &&
          mode !== "counting_line" &&
          mode !== "calibration_2pt" ? (
            <polygon
              points={draftPoints.map((p) => toSvg(p).join(",")).join(" ")}
              fill={draftColor}
              fillOpacity={0.22}
              stroke={draftColor}
              strokeWidth={2.5}
              strokeDasharray="6 3"
            />
          ) : null}

          {draftPoints.map((p, i) => {
            const [cx, cy] = toSvg(p);
            return (
              <g key={i}>
                <circle cx={cx} cy={cy} r={5} fill={draftColor} stroke="#090B0E" strokeWidth={1.5} />
                <text x={cx + 7} y={cy - 6} fill="#E6ECF2" fontSize={11} fontFamily="JetBrains Mono">
                  P{i + 1}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="flex items-center justify-between text-xs text-muted">
        <span className="font-mono">
          Points: {draftPoints.length}
          {maxPoints < 20 ? ` / ${maxPoints}` : " (min 3 for polygon)"}
        </span>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onChangePoints(draftPoints.slice(0, -1))}
            disabled={draftPoints.length === 0}
          >
            Undo
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onChangePoints([])}
            disabled={draftPoints.length === 0}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Clear
          </Button>
        </div>
      </div>
    </div>
  );
}
