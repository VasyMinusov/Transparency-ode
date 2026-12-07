// Интерактивный граф всей сети: force-directed, зум, перетаскивание узлов,
// поиск и подсветка, режим «только соседи», экспорт SVG/PNG.
// Использует существующий эндпоинт /graph.
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import * as d3 from "d3";
import { primarySource } from "../data/sources";
import type { GraphEdge, GraphNode } from "../data/types";

const COLORS = { low: "#34c77b", medium: "#f0a832", high: "#ef5350" };
const LEVEL_RU: Record<string, string> = { low: "Низкий", medium: "Средний", high: "Высокий" };
const HIGHLIGHT = "#e8c15a";

type RiskFilter = "all" | "low" | "medium" | "high";

interface SimNode extends GraphNode {
  x?: number;
  y?: number;
  fx?: number | null;
  fy?: number | null;
}

interface SimLink {
  source: number | SimNode;
  target: number | SimNode;
  weight: number;
  relation_type: string;
}

export default function NetworkGraph({ onOpenEntity }: { onOpenEntity: (id: number) => void }) {
  const { data, isLoading } = useQuery({
    queryKey: ["network-graph"],
    queryFn: () => primarySource().getGraph(),
  });

  const svgRef = useRef<SVGSVGElement>(null);
  const positions = useRef(new Map<number, { x: number; y: number }>());
  const openEntityRef = useRef(onOpenEntity);
  openEntityRef.current = onOpenEntity;

  const [filter, setFilter] = useState<RiskFilter>("all");
  const [query, setQuery] = useState("");
  const [neighborsOnly, setNeighborsOnly] = useState(false);
  const [topN, setTopN] = useState(0);
  const [focusedId, setFocusedId] = useState<number | null>(null);
  const [hovered, setHovered] = useState<{ name: string; score: number; level: string } | null>(null);

  const nameById = useMemo(() => {
    const map = new Map<number, string>();
    data?.nodes.forEach((n) => map.set(n.id, n.name));
    return map;
  }, [data]);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!data || !q) return new Set<number>();
    return new Set(data.nodes.filter((n) => n.name.toLowerCase().includes(q)).map((n) => n.id));
  }, [data, query]);

  useEffect(() => {
    if (!data || !svgRef.current) return;
    const svgEl = svgRef.current;
    const svg = d3.select(svgEl);
    svg.selectAll("*").remove();

    const width = svgEl.clientWidth || 1100;
    const height = svgEl.clientHeight || 680;

    // 1. Фильтр по степени риска.
    let nodes: SimNode[] = data.nodes.filter((n) => filter === "all" || n.risk_level === filter);

    // 2. Ограничение top-N по оценке риска.
    if (topN > 0 && nodes.length > topN) {
      nodes = [...nodes].sort((a, b) => b.risk_score - a.risk_score).slice(0, topN);
    }

    // 3. Режим «только соседи» вокруг выбранной или найденной сущности.
    const focusId = focusedId ?? (matches.size > 0 ? [...matches][0] : null);
    let edges: GraphEdge[] = data.edges;
    if (neighborsOnly && focusId != null) {
      const keep = new Set<number>([focusId]);
      data.edges.forEach((e) => {
        if (e.source === focusId) keep.add(e.target);
        if (e.target === focusId) keep.add(e.source);
      });
      nodes = nodes.filter((n) => keep.has(n.id));
      // Выбранная сущность остаётся на графе, даже если не прошла фильтр или top-N.
      if (!nodes.some((n) => n.id === focusId)) {
        const node = data.nodes.find((n) => n.id === focusId);
        if (node) nodes = [node, ...nodes];
      }
      edges = edges.filter((e) => keep.has(e.source) && keep.has(e.target));
    }

    const nodeIds = new Set(nodes.map((n) => n.id));
    const links: SimLink[] = edges
      .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
      .map((e) => ({ source: e.source, target: e.target, weight: e.weight, relation_type: e.relation_type }));

    // Сохраняем позиции между перерисовками, чтобы граф не «прыгал».
    nodes = nodes.map((n) => {
      const saved = positions.current.get(n.id);
      return saved ? { ...n, x: saved.x, y: saved.y } : { ...n };
    });

    const isDimmed = (id: number) => matches.size > 0 && !matches.has(id);
    const isFocus = (id: number) => focusId === id;

    const g = svg.append("g");

    const zoom = d3.zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.3, 5])
      .on("zoom", (event) => g.attr("transform", event.transform));
    svg.call(zoom);

    const simulation = d3.forceSimulation(nodes as d3.SimulationNodeDatum[])
      .force("link", d3.forceLink(links as d3.SimulationLinkDatum<d3.SimulationNodeDatum>[])
        .id((d: any) => d.id).distance(70))
      .force("charge", d3.forceManyBody().strength(-140))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collision", d3.forceCollide().radius(14));

    const link = g.append("g")
      .selectAll("line")
      .data(links)
      .join("line")
      .attr("stroke", "#2a3a5c")
      .attr("stroke-opacity", (d) => {
        const s = typeof d.source === "number" ? d.source : d.source.id;
        const t = typeof d.target === "number" ? d.target : d.target.id;
        return matches.size > 0 && !(matches.has(s) && matches.has(t)) ? 0.08 : 0.5;
      })
      .attr("stroke-width", (d) => Math.max(0.5, Math.min(3, d.weight / 5)));

    link.append("title").text((d) => {
      const s = typeof d.source === "number" ? d.source : d.source.id;
      const t = typeof d.target === "number" ? d.target : d.target.id;
      return `${nameById.get(s) ?? s} — ${nameById.get(t) ?? t}\n${d.relation_type}, вес ${d.weight}`;
    });

    const node = g.append("g")
      .selectAll("g")
      .data(nodes)
      .join("g")
      .style("cursor", "pointer")
      .style("opacity", (d) => (isDimmed(d.id) ? 0.22 : 1));

    (node as any).call(d3.drag<SVGGElement, SimNode>()
      .on("start", (event, d) => {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x; d.fy = d.y;
      })
      .on("drag", (event, d) => { d.fx = event.x; d.fy = event.y; })
      .on("end", (event, d) => {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null; d.fy = null;
      })
    );

    node.append("circle")
      .attr("r", (d) => 5 + d.risk_score * 14)
      .attr("fill", (d) => COLORS[d.risk_level])
      .attr("stroke", (d) => (isFocus(d.id) || matches.has(d.id) ? HIGHLIGHT : "#0b1220"))
      .attr("stroke-width", (d) => (isFocus(d.id) || matches.has(d.id) ? 3 : 1.5));

    node.append("title").text((d) =>
      `${d.name}\nриск: ${d.risk_score.toFixed(2)} (${LEVEL_RU[d.risk_level]})\nклик — выбрать, двойной клик — открыть отчёт`
    );

    node.append("text")
      .text((d) => d.name.length > 22 ? d.name.slice(0, 21) + "…" : d.name)
      .attr("dy", (d) => 12 + d.risk_score * 14)
      .attr("text-anchor", "middle")
      .attr("fill", (d) => (isFocus(d.id) || matches.has(d.id) ? HIGHLIGHT : "#8ea0c2"))
      .attr("font-size", 10)
      .attr("pointer-events", "none");

    node.on("click", (event, d) => {
      event.stopPropagation();
      setFocusedId((prev) => (prev === d.id ? null : d.id));
    });
    node.on("dblclick", (event, d) => {
      event.stopPropagation();
      openEntityRef.current(d.id);
    });
    node.on("mouseenter", (_event, d) =>
      setHovered({ name: d.name, score: d.risk_score, level: d.risk_level })
    );
    node.on("mouseleave", () => setHovered(null));

    simulation.on("tick", () => {
      link
        .attr("x1", (d: any) => d.source.x)
        .attr("y1", (d: any) => d.source.y)
        .attr("x2", (d: any) => d.target.x)
        .attr("y2", (d: any) => d.target.y);
      node.attr("transform", (d: any) => {
        positions.current.set(d.id, { x: d.x, y: d.y });
        return `translate(${d.x},${d.y})`;
      });
    });

    return () => { simulation.stop(); };
  }, [data, filter, topN, neighborsOnly, focusedId, matches, nameById]);

  if (isLoading) return <div className="card skeleton">Строим граф сети…</div>;
  if (!data) return <div className="card">Нет данных для графа.</div>;

  const counts = { low: 0, medium: 0, high: 0 };
  data.nodes.forEach((n) => counts[n.risk_level]++);

  const focusId = focusedId ?? (matches.size > 0 ? [...matches][0] : null);
  const focusName = focusId != null ? nameById.get(focusId) : null;

  const exportSvg = () => {
    const svg = svgRef.current;
    if (!svg) return;
    const clone = svg.cloneNode(true) as SVGSVGElement;
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", String(svg.clientWidth || 1100));
    clone.setAttribute("height", String(svg.clientHeight || 680));
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("width", "100%");
    rect.setAttribute("height", "100%");
    rect.setAttribute("fill", "#0a0f1c");
    clone.insertBefore(rect, clone.firstChild);
    const blob = new Blob([new XMLSerializer().serializeToString(clone)], {
      type: "image/svg+xml;charset=utf-8",
    });
    download(blob, "graph.svg");
  };

  const exportPng = () => {
    const svg = svgRef.current;
    if (!svg) return;
    const width = svg.clientWidth || 1100;
    const height = svg.clientHeight || 680;
    const clone = svg.cloneNode(true) as SVGSVGElement;
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", String(width));
    clone.setAttribute("height", String(height));
    const source = new XMLSerializer().serializeToString(clone);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = width * 2;
      canvas.height = height * 2;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.fillStyle = "#0a0f1c";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => { if (blob) download(blob, "graph.png"); }, "image/png");
    };
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(source);
  };

  return (
    <div>
      <div className="card">
        <h3>Граф сети</h3>
        <p className="muted">
          {data.nodes.length} сущностей, {data.edges.length} связей.
          Перетаскивайте узлы, зумьте колесом мыши. Клик — выбрать сущность и подсветить,
          двойной клик — открыть отчёт.
        </p>
        <div className="graph-toolbar">
          <div className="chips-row">
            {(["all", "high", "medium", "low"] as const).map((lvl) => (
              <button
                key={lvl}
                className={`chip chip-btn ${filter === lvl ? "active" : ""}`}
                onClick={() => setFilter(lvl)}
              >
                {lvl === "all" ? `все (${data.nodes.length})` :
                  `${LEVEL_RU[lvl]} (${counts[lvl]})`}
              </button>
            ))}
          </div>
          {hovered && (
            <div className="graph-hover">
              <b>{hovered.name}</b>
              <span className="muted"> — риск {hovered.score.toFixed(2)} ({LEVEL_RU[hovered.level]})</span>
            </div>
          )}
        </div>

        <div className="filters-row graph-filters">
          <input
            className="input"
            type="search"
            placeholder="Поиск сущности по названию…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Поиск сущности на графе"
          />
          <select
            className="input"
            value={topN}
            onChange={(e) => setTopN(Number(e.target.value))}
            aria-label="Ограничить число узлов"
          >
            <option value={0}>все узлы</option>
            <option value={10}>top-10 по риску</option>
            <option value={20}>top-20 по риску</option>
            <option value={50}>top-50 по риску</option>
          </select>
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={neighborsOnly}
              onChange={(e) => setNeighborsOnly(e.target.checked)}
            />
            только соседи {focusName ? `«${focusName}»` : "(выберите узел)"}
          </label>
          <div className="btn-row">
            <button className="btn ghost" onClick={exportSvg}>Экспорт SVG</button>
            <button className="btn ghost" onClick={exportPng}>Экспорт PNG</button>
          </div>
        </div>

        {query.trim() && (
          <p className="muted graph-search-hint">
            Найдено: {matches.size}
            {matches.size === 0 && " — попробуйте другую часть названия"}
            {focusedId != null && (
              <>
                {" · "}
                <button className="link-btn" onClick={() => setFocusedId(null)}>снять выбор</button>
              </>
            )}
          </p>
        )}
        {neighborsOnly && focusId == null && (
          <p className="muted graph-search-hint">
            Выберите узел кликом или найдите сущность по названию, чтобы оставить только её соседей.
          </p>
        )}
      </div>
      <div className="card graph-card">
        <svg ref={svgRef} className="graph-svg" role="img" aria-label="Граф связей организаций" />
      </div>
      <div className="card">
        <div className="graph-legend">
          <span><i style={{ background: COLORS.high }} /> высокая степень риска</span>
          <span><i style={{ background: COLORS.medium }} /> средняя</span>
          <span><i style={{ background: COLORS.low }} /> низкая</span>
          <span className="muted">размер узла — оценка риска · толщина линии — вес контракта</span>
        </div>
      </div>
    </div>
  );
}

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
