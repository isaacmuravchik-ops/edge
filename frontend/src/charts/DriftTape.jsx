import { useEffect, useRef, useState } from 'react';
import * as d3 from 'd3';

// Colour by outcome; books are distinguished by weight/dash (sharp = bold solid).
const OUTCOME_COLOR = { H: '#38bdf8', D: '#f59e0b', A: '#f472b6' };
const OUTCOME_LABEL = { H: 'Home', D: 'Draw', A: 'Away' };

/**
 * Animated Drift Tape (FR-13).
 *
 * x = time from first capture to kickoff, y = implied prob (or decimal odds).
 * One line per (bookmaker, outcome). A clip-path reveals the lines left→right as
 * the scrubber / play head advances; steam markers pulse in when the head
 * reaches them. Sharp books are bold solid, soft books thin dashed.
 */
export default function DriftTape({ data, metric = 'prob' }) {
  const svgRef = useRef(null);
  const applyRef = useRef(() => {});     // set by the draw effect; moves the playhead
  const rafRef = useRef(null);
  const [progress, setProgress] = useState(1);   // 0 → 1 across the capture window
  const [playing, setPlaying] = useState(false);

  const series = data?.series || [];
  const markers = data?.steam_markers || [];

  // ── Draw (static geometry + a playhead updater stashed in applyRef) ──────────
  useEffect(() => {
    const el = svgRef.current;
    if (!el || !series.length) return;

    const totalW = el.parentElement?.clientWidth || 720;
    const H = 460;
    const m = { top: 24, right: 96, bottom: 42, left: 56 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el).attr('width', totalW).attr('height', H);
    svg.selectAll('*').remove();
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    // Domains
    const allPts = series.flatMap(s => s.points);
    const times = allPts.map(p => new Date(p.t));
    let tMin = d3.min(times);
    let tMax = d3.max(times);
    const kickoff = data.kickoff_utc ? new Date(data.kickoff_utc) : null;
    if (kickoff && kickoff > tMax) tMax = kickoff;
    if (+tMin === +tMax) tMax = new Date(+tMin + 3600e3); // avoid zero-width domain

    const valueOf = metric === 'odds'
      ? p => p.decimal_odds
      : p => p.implied_prob;
    const yVals = allPts.map(valueOf).filter(v => v != null);
    const yPad = (d3.max(yVals) - d3.min(yVals)) * 0.08 || 0.02;

    const x = d3.scaleTime().domain([tMin, tMax]).range([0, iw]);
    const y = d3.scaleLinear()
      .domain([d3.min(yVals) - yPad, d3.max(yVals) + yPad])
      .range([ih, 0])
      .nice();

    // Plot background
    g.append('rect').attr('width', iw).attr('height', ih).attr('fill', '#0f172a').attr('rx', 4);

    // Grid
    g.append('g')
      .call(d3.axisLeft(y).ticks(6).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    // Axes
    g.append('g')
      .attr('transform', `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(6).tickFormat(d3.timeFormat('%a %H:%M')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 10);
      });
    g.append('g')
      .call(d3.axisLeft(y).ticks(6).tickFormat(metric === 'odds' ? d3.format('.2f') : d3.format('.0%')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 10);
      });

    // Y label
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -ih / 2).attr('y', -42)
      .attr('text-anchor', 'middle').attr('fill', '#64748b').attr('font-size', 11)
      .text(metric === 'odds' ? 'Decimal odds' : 'Implied probability');

    // Kickoff marker
    if (kickoff && kickoff >= tMin && kickoff <= tMax) {
      g.append('line')
        .attr('x1', x(kickoff)).attr('x2', x(kickoff)).attr('y1', 0).attr('y2', ih)
        .attr('stroke', '#475569').attr('stroke-dasharray', '4,4').attr('stroke-width', 1);
      g.append('text')
        .attr('x', x(kickoff) - 4).attr('y', 12).attr('text-anchor', 'end')
        .attr('fill', '#64748b').attr('font-size', 10).text('KO');
    }

    // Clip that grows with the play head → reveals lines left-to-right
    const clipId = `tape-clip-${Math.random().toString(36).slice(2)}`;
    const clipRect = svg.append('defs').append('clipPath').attr('id', clipId)
      .append('rect').attr('x', 0).attr('y', -4).attr('width', iw).attr('height', ih + 8);

    const line = d3.line()
      .defined(p => valueOf(p) != null)
      .x(p => x(new Date(p.t)))
      .y(p => y(valueOf(p)))
      .curve(d3.curveMonotoneX);

    const linesLayer = g.append('g').attr('clip-path', `url(#${clipId})`);
    linesLayer.selectAll('path.series')
      .data(series)
      .enter().append('path')
      .attr('class', 'series')
      .attr('fill', 'none')
      .attr('stroke', s => OUTCOME_COLOR[s.outcome] || '#94a3b8')
      .attr('stroke-width', s => (s.kind === 'sharp' ? 2.5 : 1.3))
      .attr('stroke-opacity', s => (s.kind === 'sharp' ? 0.95 : 0.55))
      .attr('stroke-dasharray', s => (s.kind === 'sharp' ? null : '4,3'))
      .attr('d', s => line(s.points));

    // End-point value labels (right gutter)
    const labelLayer = g.append('g');
    const endLabels = labelLayer.selectAll('text.endlbl')
      .data(series.filter(s => s.points.length))
      .enter().append('text')
      .attr('class', 'endlbl')
      .attr('x', iw + 6)
      .attr('fill', s => OUTCOME_COLOR[s.outcome] || '#94a3b8')
      .attr('font-size', 9.5)
      .attr('dominant-baseline', 'middle');

    // Steam markers
    const steamLayer = g.append('g');
    const steamSel = steamLayer.selectAll('g.steam')
      .data(markers.filter(mk => x(new Date(mk.t)) >= 0))
      .enter().append('g')
      .attr('class', 'steam')
      .attr('transform', mk => `translate(${x(new Date(mk.t))},${ih})`);
    steamSel.append('line')
      .attr('y1', 0).attr('y2', -ih)
      .attr('stroke', '#22c55e').attr('stroke-width', 1).attr('stroke-opacity', 0.35);
    steamSel.append('circle')
      .attr('cy', mk => {
        const s = series.find(ss => ss.bookmaker_id === mk.bookmaker_id && ss.outcome === mk.outcome);
        const pt = s?.points?.reduce((a, b) =>
          Math.abs(new Date(b.t) - new Date(mk.t)) < Math.abs(new Date(a.t) - new Date(mk.t)) ? b : a);
        return pt ? y(valueOf(pt)) : -ih / 2;
      })
      .attr('r', 4)
      .attr('fill', '#22c55e').attr('stroke', '#064e3b').attr('stroke-width', 1.5);

    // Play head
    const head = g.append('line')
      .attr('y1', 0).attr('y2', ih)
      .attr('stroke', '#e2e8f0').attr('stroke-width', 1).attr('stroke-opacity', 0.6);

    // applyProgress: move the reveal clip, head, end labels, and marker fade-in
    applyRef.current = (p) => {
      const clamped = Math.max(0, Math.min(1, p));
      const px = iw * clamped;
      const tNow = x.invert(px);
      clipRect.attr('width', px);
      head.attr('x1', px).attr('x2', px);

      // markers appear once the head passes them
      steamSel.attr('opacity', mk => (new Date(mk.t) <= tNow ? 1 : 0.12));

      // end labels track the last revealed point per series
      endLabels
        .attr('y', s => {
          const vis = s.points.filter(pt => new Date(pt.t) <= tNow);
          const pt = vis.length ? vis[vis.length - 1] : s.points[0];
          return y(valueOf(pt));
        })
        .text(s => {
          const vis = s.points.filter(pt => new Date(pt.t) <= tNow);
          const pt = vis.length ? vis[vis.length - 1] : s.points[0];
          const v = valueOf(pt);
          const tag = OUTCOME_LABEL[s.outcome]?.[0] || s.outcome;
          return `${tag} ${metric === 'odds' ? v.toFixed(2) : (v * 100).toFixed(1) + '%'}`;
        });
    };

    applyRef.current(progress);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, metric]);

  // Push scrubber/animation changes to the drawing without a full redraw.
  useEffect(() => { applyRef.current(progress); }, [progress]);

  // Play loop
  useEffect(() => {
    if (!playing) { cancelAnimationFrame(rafRef.current); return; }
    let start = null;
    const DURATION = 6000;
    const from = progress >= 1 ? 0 : progress;
    const step = (ts) => {
      if (start == null) start = ts;
      const p = from + (ts - start) / DURATION;
      if (p >= 1) { setProgress(1); setPlaying(false); return; }
      setProgress(p);
      rafRef.current = requestAnimationFrame(step);
    };
    rafRef.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing]);

  if (!series.length) {
    return (
      <div className="empty-state">
        No live snapshots for this match yet. Run the poller
        (<code>python -m backend.poller.poll_odds</code>) during the 48h before kickoff.
      </div>
    );
  }

  return (
    <div>
      <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />

      <div className="tape-controls">
        <button
          className="run-btn"
          onClick={() => setPlaying(p => !p)}
          style={{ minWidth: 78 }}
        >
          {playing ? '❚❚ Pause' : (progress >= 1 ? '↻ Replay' : '▶ Play')}
        </button>
        <input
          type="range"
          min={0} max={1} step={0.001}
          value={progress}
          onChange={e => { setPlaying(false); setProgress(parseFloat(e.target.value)); }}
          style={{ flex: 1, accentColor: '#38bdf8' }}
        />
      </div>

      <div className="tape-legend">
        {['H', 'D', 'A'].map(o => (
          <span key={o} className="legend-item">
            <span className="legend-swatch" style={{ background: OUTCOME_COLOR[o] }} />
            {OUTCOME_LABEL[o]}
          </span>
        ))}
        <span className="legend-item"><span className="legend-line solid" /> Sharp book</span>
        <span className="legend-item"><span className="legend-line dashed" /> Soft book</span>
        <span className="legend-item"><span className="legend-swatch" style={{ background: '#22c55e' }} /> Steam move</span>
      </div>
    </div>
  );
}
