import { useEffect, useRef } from 'react';
import * as d3 from 'd3';

export default function CalibrationChart({ bins = [], brierScore, logLoss, n = 0 }) {
  const svgRef = useRef(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el || !bins.length) return;

    const totalW = el.parentElement?.clientWidth || 600;
    const H = 420;
    const m = { top: 50, right: 30, bottom: 58, left: 62 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el)
      .attr('width', totalW)
      .attr('height', H);
    svg.selectAll('*').remove();

    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    const x = d3.scaleLinear().domain([0, 1]).range([0, iw]);
    const y = d3.scaleLinear().domain([0, 1]).range([ih, 0]);

    // Plot area background
    g.append('rect')
      .attr('width', iw).attr('height', ih)
      .attr('fill', '#0f172a').attr('rx', 4);

    // Grid lines
    g.append('g')
      .attr('class', 'grid')
      .call(d3.axisLeft(y).ticks(5).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    // Perfect calibration diagonal
    g.append('line')
      .attr('x1', x(0)).attr('y1', y(0))
      .attr('x2', x(1)).attr('y2', y(1))
      .attr('stroke', '#475569').attr('stroke-dasharray', '6,4').attr('stroke-width', 1.5);

    // Diagonal label
    g.append('text')
      .attr('x', x(0.75)).attr('y', y(0.78))
      .attr('fill', '#475569').attr('font-size', 10)
      .attr('transform', `rotate(-45, ${x(0.75)}, ${y(0.78)})`)
      .text('Perfect calibration');

    // X axis
    g.append('g')
      .attr('transform', `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(10).tickFormat(d3.format('.0%')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    // Y axis
    g.append('g')
      .call(d3.axisLeft(y).ticks(10).tickFormat(d3.format('.0%')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    // X label
    g.append('text')
      .attr('x', iw / 2).attr('y', ih + 48)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Implied Probability (de-vigged fair)');

    // Y label
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -(ih / 2)).attr('y', -48)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Actual Outcome Frequency');

    // Size circles by observation count (sqrt scale for area)
    const maxCount = d3.max(bins, d => d.count) || 1;
    const r = d3.scaleSqrt().domain([0, maxCount]).range([3, 14]);

    // Draw calibration points
    g.selectAll('circle.bin')
      .data(bins)
      .enter().append('circle')
      .attr('class', 'bin')
      .attr('cx', d => x(d.mean_implied_prob))
      .attr('cy', d => y(d.actual_frequency))
      .attr('r', d => r(d.count))
      .attr('fill', '#3b82f6')
      .attr('fill-opacity', 0.75)
      .attr('stroke', '#93c5fd')
      .attr('stroke-width', 1.5);

    // Stats annotation
    const parts = [];
    if (brierScore != null) parts.push(`Brier score: ${brierScore}`);
    if (logLoss != null) parts.push(`Log loss: ${logLoss}`);
    parts.push(`n = ${n.toLocaleString()}`);

    svg.append('text')
      .attr('x', m.left + iw / 2)
      .attr('y', 28)
      .attr('text-anchor', 'middle')
      .attr('fill', '#94a3b8')
      .attr('font-size', 11.5)
      .text(parts.join('  ·  '));
  }, [bins, brierScore, logLoss, n]);

  if (!bins.length) {
    return <div className="empty-state">No calibration data — run the historical ETL and populate_fair_probs first.</div>;
  }

  return <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />;
}
