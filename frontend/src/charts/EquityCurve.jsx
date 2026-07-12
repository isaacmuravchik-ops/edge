import { useEffect, useRef } from 'react';
import * as d3 from 'd3';

/**
 * Bankroll equity curve from the flat-stake / Kelly simulation. A dashed line
 * marks the starting bankroll so the reader instantly sees profit vs. loss.
 */
export default function EquityCurve({ curve = [], startingBankroll }) {
  const svgRef = useRef(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el || curve.length < 2) return;

    const totalW = el.parentElement?.clientWidth || 600;
    const H = 320;
    const m = { top: 24, right: 24, bottom: 46, left: 62 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el).attr('width', totalW).attr('height', H);
    svg.selectAll('*').remove();
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    const x = d3.scaleLinear().domain([0, curve.length - 1]).range([0, iw]);
    const yMin = d3.min(curve, d => d.bankroll);
    const yMax = d3.max(curve, d => d.bankroll);
    const pad = (yMax - yMin) * 0.1 || 1;
    const y = d3.scaleLinear().domain([yMin - pad, yMax + pad]).range([ih, 0]);

    g.append('rect').attr('width', iw).attr('height', ih).attr('fill', '#0f172a').attr('rx', 4);

    g.append('g')
      .call(d3.axisLeft(y).ticks(5).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    if (startingBankroll != null) {
      g.append('line')
        .attr('x1', 0).attr('x2', iw).attr('y1', y(startingBankroll)).attr('y2', y(startingBankroll))
        .attr('stroke', '#64748b').attr('stroke-dasharray', '5,4').attr('stroke-width', 1);
    }

    const finalUp = curve[curve.length - 1].bankroll >= (startingBankroll ?? 0);
    const line = d3.line().x((d, i) => x(i)).y(d => y(d.bankroll)).curve(d3.curveMonotoneX);
    g.append('path')
      .datum(curve)
      .attr('fill', 'none')
      .attr('stroke', finalUp ? '#22c55e' : '#ef4444')
      .attr('stroke-width', 2)
      .attr('d', line);

    g.append('g')
      .attr('transform', `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(8).tickFormat(d3.format('d')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });
    g.append('g')
      .call(d3.axisLeft(y).ticks(5))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    g.append('text')
      .attr('x', iw / 2).attr('y', ih + 40)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Bet number (chronological)');
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -(ih / 2)).attr('y', -46)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Bankroll (units)');
  }, [curve, startingBankroll]);

  if (curve.length < 2) return null;
  return <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />;
}
