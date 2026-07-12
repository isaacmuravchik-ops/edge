import { useEffect, useRef } from 'react';
import * as d3 from 'd3';

/**
 * FR-10: CLV distribution. Histogram of per-bet closing-line value (%), with a
 * reference line at 0. Mass to the right of 0 = the rule consistently beats the
 * close. Bars are coloured green right of 0, red left of 0.
 */
export default function ClvHistogram({ bins = [], meanPct }) {
  const svgRef = useRef(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el || !bins.length) return;

    const totalW = el.parentElement?.clientWidth || 600;
    const H = 360;
    const m = { top: 34, right: 24, bottom: 52, left: 56 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el).attr('width', totalW).attr('height', H);
    svg.selectAll('*').remove();
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    const span = d3.max(bins, d => Math.abs(d.bin_center)) || 0.05;
    const x = d3.scaleLinear().domain([-span, span]).range([0, iw]);
    const y = d3.scaleLinear()
      .domain([0, d3.max(bins, d => d.count) || 1]).nice()
      .range([ih, 0]);

    g.append('rect').attr('width', iw).attr('height', ih).attr('fill', '#0f172a').attr('rx', 4);

    g.append('g')
      .call(d3.axisLeft(y).ticks(5).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    const barW = iw / bins.length;
    g.selectAll('rect.bar')
      .data(bins)
      .enter().append('rect')
      .attr('class', 'bar')
      .attr('x', d => x(d.bin_center) - barW / 2 + 0.5)
      .attr('y', d => y(d.count))
      .attr('width', Math.max(barW - 1, 1))
      .attr('height', d => ih - y(d.count))
      .attr('fill', d => (d.bin_center >= 0 ? '#22c55e' : '#ef4444'))
      .attr('fill-opacity', 0.8);

    // Zero reference line.
    g.append('line')
      .attr('x1', x(0)).attr('x2', x(0)).attr('y1', 0).attr('y2', ih)
      .attr('stroke', '#e2e8f0').attr('stroke-width', 1.5).attr('stroke-dasharray', '4,3');
    g.append('text')
      .attr('x', x(0) + 4).attr('y', 12)
      .attr('fill', '#94a3b8').attr('font-size', 10).text('break-even');

    // Mean marker.
    if (meanPct != null) {
      g.append('line')
        .attr('x1', x(meanPct)).attr('x2', x(meanPct)).attr('y1', 0).attr('y2', ih)
        .attr('stroke', '#f59e0b').attr('stroke-width', 1.5);
      g.append('text')
        .attr('x', x(meanPct) + 4).attr('y', 26)
        .attr('fill', '#f59e0b').attr('font-size', 10)
        .text(`mean ${(meanPct * 100).toFixed(2)}%`);
    }

    g.append('g')
      .attr('transform', `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(9).tickFormat(d3.format('+.0%')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    g.append('text')
      .attr('x', iw / 2).attr('y', ih + 44)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Closing-line value  (price taken vs. close, %)');

    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -(ih / 2)).attr('y', -40)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Number of bets');
  }, [bins, meanPct]);

  if (!bins.length) {
    return <div className="empty-state">No bets matched this rule — loosen the EV threshold or widen the filters.</div>;
  }
  return <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />;
}
