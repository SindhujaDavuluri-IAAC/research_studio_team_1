// 14 Dec 2026: arrows of the "How the system fits together" graphic (research.html, pipeline card).
// The boxes are an HTML grid; one SVG overlay holds the arrows, drawn here from the boxes' positions on load and
// whenever the graphic changes size. Elbow lines (horizontal, vertical, horizontal). Under 860 px the CSS stacks
// the boxes and hides the SVG, so nothing is drawn.
(function () {
  const NS = "http://www.w3.org/2000/svg";

  function draw() {
    const root = document.getElementById("sysarch");
    if (!root) return;
    const svg = root.querySelector(".sysarch-arrows");
    if (!svg || getComputedStyle(svg).display === "none" || !root.offsetWidth) return;
    const o = root.getBoundingClientRect();
    const box = (id) => {
      const r = document.getElementById("sa-" + id).getBoundingClientRect();
      return { l: r.left - o.left, r: r.right - o.left, t: r.top - o.top, b: r.bottom - o.top,
               cx: (r.left + r.right) / 2 - o.left, cy: (r.top + r.bottom) / 2 - o.top, h: r.height };
    };
    const B = {};
    for (const id of ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "x1", "x2", "x3"]) B[id] = box(id);
    svg.setAttribute("viewBox", `0 0 ${o.width} ${o.height}`);
    svg.replaceChildren();

    const defs = document.createElementNS(NS, "defs");
    for (const [id, col] of [["sa-head", "#70887a"], ["sa-head-ai", "#4a6fa5"]]) {
      const m = document.createElementNS(NS, "marker");
      for (const [k, v] of Object.entries({ id, viewBox: "0 0 8 8", refX: "7", refY: "4", markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" }))
        m.setAttribute(k, v);
      const p = document.createElementNS(NS, "path");
      p.setAttribute("d", "M0 0.5L7.5 4L0 7.5z");
      p.setAttribute("fill", col);
      p.setAttribute("stroke", "none");
      m.appendChild(p);
      defs.appendChild(m);
    }
    svg.appendChild(defs);

    const line = (pts, ai) => {
      const p = document.createElementNS(NS, "path");
      p.setAttribute("d", pts.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + " " + q[1].toFixed(1)).join(""));
      if (ai) p.setAttribute("class", "dash");
      p.setAttribute("marker-end", `url(#${ai ? "sa-head-ai" : "sa-head"})`);
      svg.appendChild(p);
    };
    // straight left-to-right arrow at the source's middle (the target spans that height)
    const across = (s, t, ai) => line([[B[s].r, B[s].cy], [B[t].l - 1, B[s].cy]], ai);
    // elbow: right from the source at y1, along x, then right into the target at y2
    const elbow = (s, y1, x, t, y2, ai) => line([[B[s].r, y1], [x, y1], [x, y2], [B[t].l - 1, y2]], ai);

    across("a", "f"); across("b", "f");
    across("c", "g"); across("d", "h"); across("e", "i", true);
    across("g", "j"); across("h", "k"); across("i", "l", true);
    const gap = (B.j.r + B.m.l) / 2;              // the lane between the results column and the analysis column
    const m = B.m;
    elbow("f", B.f.cy, gap - 8, "m", m.t + m.h * 0.3);
    elbow("j", B.j.cy, gap + 8, "m", m.t + m.h * 0.82);
    // dashed from the demand-profile model's top edge, over the results column, into the balance
    const gx = B.g.r - 18, gy = (B.f.b + B.g.t) / 2;
    line([[gx, B.g.t], [gx, gy], [gap, gy], [gap, m.t + m.h * 0.56], [m.l - 1, m.t + m.h * 0.56]], true);
    // the balance splits into the three items, which feed the investment scenarios
    for (const k of ["x1", "x2", "x3"]) {
      line([[B[k].cx, m.b], [B[k].cx, B[k].t - 1]]);
      line([[B[k].cx, B[k].b], [B[k].cx, B.n.t - 1]]);
    }
    across("k", "n");
    across("l", "n", true);
    // dashed from the fast estimates up to the balance
    const lx = gap + 16;
    line([[B.l.r, B.l.t + 12], [lx, B.l.t + 12], [lx, m.b - 10], [m.l - 1, m.b - 10]], true);
  }

  function start() {
    const root = document.getElementById("sysarch");
    if (!root) return;
    draw();
    if (window.ResizeObserver) new ResizeObserver(draw).observe(root);
    window.addEventListener("resize", draw);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(draw);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
