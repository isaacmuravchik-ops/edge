import { useEffect, useRef } from 'react';
import * as d3 from 'd3';

/**
 * FR-10: price-taken vs. closing-price scatter with a y = x diagonal. Points
 * below the diagonal (closing price < price taken) beat the close and are drawn
 * green; points above are red. This is the geometric view of CLV.
 */
export default function ClvScatter({ bets = [] }) {
  const svgRef = useRef(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el || !bets.length) return;

    const totalW = el.parentElement?.clientWidth || 600;
    const H = 380;
    const m = { top: 24, right: 24, bottom: 52, left: 56 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el).attr('width', totalW).attr('height', H);
    svg.selectAll('*').remove();
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    const prices = bets.flatMap(b => [b.price_taken, b.closing_price]);
    const lo = Math.max(1, d3.min(prices) - 0.2);
    const hi = d3.max(prices) + 0.2;
    const x = d3.scaleLinear().domain([lo, hi]).range([0, iw]);
    const y = d3.scaleLinear().domain([lo, hi]).range([ih, 0]);

    g.append('rect').attr('width', iw).attr('height', ih).attr('fill', '#0f172a').attr('rx', 4);

    g.append('g')
      .call(d3.axisLeft(y).ticks(6).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    // y = x reference (no CLV line).
    g.append('line')
      .attr('x1', x(lo)).attr('y1', y(lo)).attr('x2', x(hi)).attr('y2', y(hi))
      .attr('stroke', '#475569').attr('stroke-dasharray', '6,4').attr('stroke-width', 1.5);
    g.append('text')
      .attr('x', x(hi) - 6).attr('y', y(hi) + 16).attr('text-anchor', 'end')
      .attr('fill', '#475569').attr('font-size', 10).text('no CLV (taken = close)');

    g.selectAll('circle.pt')
      .data(bets)
      .enter().append('circle')
      .attr('class', 'pt')
      .attr('cx', d => x(d.price_taken))
      .attr('cy', d => y(d.closing_price))
      .attr('r', 3.5)
      .attr('fill', d => (d.closing_price < d.price_taken ? '#22c55e' : '#ef4444'))
      .attr('fill-opacity', 0.55)
      .attr('stroke', d => (d.closing_price < d.price_taken ? '#4ade80' : '#f87171'))
      .attr('stroke-width', 0.75);

    g.append('g')
      .attr('transform', `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(7))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    g.append('g')
      .call(d3.axisLeft(y).ticks(6))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    g.append('text')
      .attr('x', iw / 2).attr('y', ih + 44)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Price taken (opening decimal odds)');
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -(ih / 2)).attr('y', -40)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Closing price (decimal odds)');
  }, [bets]);

  if (!bets.length) return null;
  return <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />;
}
