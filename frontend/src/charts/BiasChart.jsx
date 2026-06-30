import { useEffect, useRef } from 'react';
import * as d3 from 'd3';

export default function BiasChart({ bins = [] }) {
  const svgRef = useRef(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;

    const validBins = bins.filter(d => d.efficiency_ratio != null);
    if (!validBins.length) return;

    const totalW = el.parentElement?.clientWidth || 600;
    const H = 400;
    const m = { top: 36, right: 30, bottom: 58, left: 68 };
    const iw = totalW - m.left - m.right;
    const ih = H - m.top - m.bottom;

    const svg = d3.select(el).attr('width', totalW).attr('height', H);
    svg.selectAll('*').remove();

    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);

    const ratios = validBins.map(d => d.efficiency_ratio);
    const yMin = Math.min(0.55, d3.min(ratios) - 0.05);
    const yMax = Math.max(1.45, d3.max(ratios) + 0.05);

    const x = d3.scaleLinear().domain([0, 1]).range([0, iw]);
    const y = d3.scaleLinear().domain([yMin, yMax]).range([ih, 0]);

    // Plot background
    g.append('rect')
      .attr('width', iw).attr('height', ih)
      .attr('fill', '#0f172a').attr('rx', 4);

    // Shaded zone below 1 (longshot overpricing)
    const area = d3.area()
      .x(d => x(d.bucket_center))
      .y0(y(Math.max(yMin, Math.min(1, d.efficiency_ratio))))
      .y1(y(1))
      .curve(d3.curveMonotoneX);

    const belowOne = validBins.filter(d => d.efficiency_ratio < 1);
    if (belowOne.length > 1) {
      g.append('path')
        .datum(validBins)
        .attr('fill', '#f97316')
        .attr('fill-opacity', 0.12)
        .attr('d', area);
    }

    // Grid lines
    g.append('g')
      .call(d3.axisLeft(y).ticks(6).tickSize(-iw).tickFormat(''))
      .call(a => a.select('.domain').remove())
      .call(a => a.selectAll('.tick line').attr('stroke', '#1e3a5f').attr('stroke-dasharray', '2,4'));

    // Reference line at y=1
    g.append('line')
      .attr('x1', x(0)).attr('y1', y(1))
      .attr('x2', x(1)).attr('y2', y(1))
      .attr('stroke', '#475569').attr('stroke-dasharray', '6,4').attr('stroke-width', 1.5);

    g.append('text')
      .attr('x', x(0.02)).attr('y', y(1) - 6)
      .attr('fill', '#64748b').attr('font-size', 10)
      .text('Fair calibration = 1.0');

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
      .call(d3.axisLeft(y).ticks(6).tickFormat(d3.format('.2f')))
      .call(a => {
        a.select('.domain').attr('stroke', '#334155');
        a.selectAll('.tick line').attr('stroke', '#334155');
        a.selectAll('.tick text').attr('fill', '#94a3b8').attr('font-size', 11);
      });

    // X label
    g.append('text')
      .attr('x', iw / 2).attr('y', ih + 48)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Fair Implied Probability Bucket (de-vigged)');

    // Y label
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('x', -(ih / 2)).attr('y', -54)
      .attr('text-anchor', 'middle').attr('fill', '#94a3b8').attr('font-size', 12)
      .text('Actual Freq / Implied Prob (efficiency ratio)');

    // Connecting line
    const line = d3.line()
      .x(d => x(d.bucket_center))
      .y(d => y(d.efficiency_ratio))
      .curve(d3.curveMonotoneX);

    g.append('path')
      .datum(validBins)
      .attr('fill', 'none')
      .attr('stroke', '#f97316')
      .attr('stroke-width', 2.5)
      .attr('d', line);

    // Data points
    g.selectAll('circle')
      .data(validBins)
      .enter().append('circle')
      .attr('cx', d => x(d.bucket_center))
      .attr('cy', d => y(d.efficiency_ratio))
      .attr('r', 5)
      .attr('fill', '#f97316')
      .attr('stroke', '#fed7aa')
      .attr('stroke-width', 1.5);

    // End labels
    g.append('text')
      .attr('x', x(0.05)).attr('y', ih - 8)
      .attr('fill', '#64748b').attr('font-size', 10).attr('text-anchor', 'start')
      .text('← longshots overpriced');

    g.append('text')
      .attr('x', x(0.95)).attr('y', 12)
      .attr('fill', '#64748b').attr('font-size', 10).attr('text-anchor', 'end')
      .text('favourites underpriced →');
  }, [bins]);

  if (!bins.length) {
    return <div className="empty-state">No bias data — run the historical ETL and populate_fair_probs first.</div>;
  }

  return <svg ref={svgRef} style={{ display: 'block', width: '100%' }} />;
}
