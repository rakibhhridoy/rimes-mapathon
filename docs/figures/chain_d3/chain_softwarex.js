/* Processing chain for the SoftwareX article (revision 2), drawn with D3.
   Redrawn after review: larger text, full dataset names, the Sentinel-1
   flood mapping and the accuracy assessment as their own panels, and the
   trained model named with its settings. Flow is top -> bottom; every count
   comes from counts_national.json, which build_national.py writes.
   drawChainSX(svg, d3, n): svg is a D3 selection of an <svg>, n the counts. */
function drawChainSX(svg, d3, n) {
  const W = 960, H = 1450;
  svg.attr("viewBox", `0 0 ${W} ${H}`).attr("width", W).attr("height", H)
    .attr("font-family", "Helvetica, Arial, sans-serif");

  const C = {
    text: "#1F2D3A", muted: "#4A5866", arrow: "#7F8C95",
    panel: "#F3F6F8", panelStroke: "#B8C4CC",
    src: "#E5E8E8", srcStroke: "#AAB7B8",
    s1: "#D6E6F4", pre: "#E8EDF0",
    model: "#F4A582", calib: "#86B0DD", acc: "#FFFFFF",
    terrain: "#A6CEE3", demo: "#D3E4F5", access: "#86B0DD", type: "#D7B8A0",
    label: "#4A5866", train: "#D6DEE3", calibBlk: "#86B0DD", test: "#3F77B8",
    risk: "#E89B6C", out: "#3F77B8",
  };
  const fmt = d3.format(",");
  const FS = 18;                                   // base font size

  const defs = svg.append("defs");
  defs.append("marker").attr("id", "arr").attr("viewBox", "0 0 10 10")
    .attr("refX", 8).attr("refY", 5).attr("markerWidth", 7).attr("markerHeight", 7)
    .attr("orient", "auto-start-reverse")
    .append("path").attr("d", "M0,0 L10,5 L0,10 z").attr("fill", C.arrow);
  svg.append("rect").attr("width", W).attr("height", H).attr("fill", "#ffffff");

  function rrect(x, y, w, h, fill, { r = 8, stroke = null, dash = false } = {}) {
    const e = svg.append("rect").attr("x", x).attr("y", y).attr("width", w).attr("height", h)
      .attr("rx", r).attr("ry", r).attr("fill", fill);
    if (stroke) e.attr("stroke", stroke).attr("stroke-width", 1.2);
    if (dash) e.attr("stroke-dasharray", "6 4");
    return e;
  }
  // lines: array of strings or [text, {weight, size, fill, italic}] pairs.
  function text(x, y, lines, { size = FS, weight = "normal", fill = C.text, anchor = "middle" } = {}) {
    const arr = (Array.isArray(lines) ? lines : [lines]).map(l => Array.isArray(l) ? l : [l, {}]);
    const lh = 1.22;
    const t = svg.append("text").attr("x", x).attr("y", y).attr("text-anchor", anchor)
      .attr("dominant-baseline", "middle").attr("fill", fill);
    arr.forEach(([s, o], i) => {
      const sz = o.size ?? size;
      const sp = t.append("tspan").attr("x", x)
        .attr("dy", i === 0 ? -((arr.length - 1) * size * lh) / 2 : size * lh)
        .attr("font-size", sz).attr("font-weight", o.weight ?? weight).text(s);
      if (o.fill) sp.attr("fill", o.fill);
      if (o.italic) sp.attr("font-style", "italic");
    });
    return t;
  }
  function box(x, y, w, h, fill, lines, opt = {}) {
    rrect(x, y, w, h, fill, opt);
    text(x + w / 2, y + h / 2, lines, opt);
  }
  function line(pts, { dash = false, head = true } = {}) {
    const p = svg.append("path").attr("fill", "none").attr("stroke", C.arrow)
      .attr("stroke-width", 1.7).attr("d", "M " + pts.map(q => `${q.x} ${q.y}`).join(" L "));
    if (head) p.attr("marker-end", "url(#arr)");
    if (dash) p.attr("stroke-dasharray", "5 4");
  }
  const down = (x, y0, y1, o) => line([{ x, y: y0 }, { x, y: y1 }], o);
  function stage(yTop, yBot, s) {
    const y = (yTop + yBot) / 2;
    text(22, y, s, { size: 19, weight: "700", fill: C.muted }).attr("transform", `rotate(-90 22 ${y})`);
  }
  function panelTitle(x, y, s) {
    text(x + 12, y + 18, s, { size: 18, weight: "700", fill: C.muted, anchor: "start" });
  }

  const L = 48, R = W - 10, colGap = 20, colW = (R - L - colGap) / 2;
  const xL = L, xR = L + colW + colGap;

  // ===================== INPUT DATA =====================
  const dTop = 12, dH = 70, dGap = 6;
  const bold = s => [s, { weight: "700" }];
  const dataL = [
    [bold("Sentinel-1 synthetic aperture radar"), "C-band, ground-range detected,", `interferometric wide swath · ${n.events} flood events`],
    [bold("Global Surface Water"), "Joint Research Centre (JRC)", `water occurrence 1984–2021 · ${n.jrc_m} m`],
    [bold("Shuttle Radar Topography Mission"), "(SRTM) digital elevation model", `${n.srtm_m} m`],
  ];
  const dataR = [
    [bold("OpenStreetMap (OSM)"), `${fmt(n.assets)} assets`, "roads · facilities · channels"],
    [bold("WorldPop"), "population density", `${n.worldpop_m} m grid`],
    [bold("geoBoundaries"), "administrative units", `districts to ${fmt(n.unions)} unions`],
  ];
  dataL.forEach((d, i) => box(xL, dTop + i * (dH + dGap), colW, dH, C.src, d,
    { stroke: C.srcStroke, size: 17 }));
  dataR.forEach((d, i) => box(xR, dTop + i * (dH + dGap), colW, dH, C.src, d,
    { stroke: C.srcStroke, size: 17 }));
  const dBot = dTop + 3 * dH + 2 * dGap;
  stage(dTop, dBot, "Input data");

  // ===================== S1 MAPPING | PREPROCESSING =====================
  const pTop = dBot + 30, stepH = 44, stepGap = 9, pHead = 40;
  const pBot = pTop + pHead + 5 * stepH + 4 * stepGap + 14;
  stage(pTop, pBot, "Processing");
  // SRTM also feeds the terrain derivatives: route under the data rows.
  const busY = dBot + 15;
  down(xL + colW / 2, dBot, pTop);
  down(xR + colW / 2, dBot, pTop);
  line([{ x: xL + colW - 40, y: dBot }, { x: xL + colW - 40, y: busY },
        { x: xR + 40, y: busY }, { x: xR + 40, y: pTop }]);

  rrect(xL, pTop, colW, pBot - pTop, C.panel, { r: 12, stroke: C.panelStroke });
  panelTitle(xL, pTop, "Sentinel-1 flood mapping (Google Earth Engine)");
  const s1Steps = [
    ["vertical-vertical (VV) polarisation: flood-", "window minimum, dry-season median"],
    "speckle filter: 50 m focal mean",
    ["change detection: below −16 decibels (dB) during", "the flood and at least 3 dB below the dry season"],
    ["remove permanent water (JRC occurrence ≥ 50 %),", "slopes > 5° and patches < 8 pixels"],
    "event flood masks → flood frequency, 100 m",
  ];
  rrect(xR, pTop, colW, pBot - pTop, C.panel, { r: 12, stroke: C.panelStroke });
  panelTitle(xR, pTop, "Preprocessing");
  const preSteps = [
    ["clip to the region's districts; reproject to", "Universal Transverse Mercator (UTM) zone 46N"],
    ["SRTM → slope, topographic wetness index (TWI),", "height above nearest drainage (HAND), flow"],
    ["OSM → distance to hospital, school,", "flood shelter, road and irrigation channel"],
    "WorldPop → population density",
    "sample every layer at each asset",
  ];
  const stepsTop = pTop + pHead;
  [[xL, s1Steps, C.s1], [xR, preSteps, C.pre]].forEach(([x0, steps, fill]) => {
    steps.forEach((s, i) => {
      const y = stepsTop + i * (stepH + stepGap);
      box(x0 + 14, y, colW - 28, stepH, fill, s, { size: 17, stroke: C.panelStroke });
      if (i) down(x0 + colW / 2, y - stepGap, y);
    });
  });

  // ===================== FEATURES =====================
  const fTop = pBot + 24, fH = 122, midX = (L + R) / 2;
  stage(fTop, fTop + fH, "Features");
  down(xL + colW / 2, pBot, fTop);
  down(xR + colW / 2, pBot, fTop);
  rrect(L, fTop, R - L, fH, "#FAFBFC", { r: 12, stroke: C.panelStroke });
  const chipY = fTop + 14, chipH = 34;
  const groups = [
    { toks: ["y"], w: 34, fill: C.label, tcol: "#fff", cap: "Label" },
    { toks: ["elevation", "slope", "TWI", "HAND", "flow"], w: 70, fill: C.terrain, cap: "Topographic" },
    { toks: ["pop"], w: 50, fill: C.demo, cap: "Demographic" },
    { toks: ["hospital", "school", "shelter", "road", "channel"], w: 64, fill: C.access, cap: "Accessibility" },
    { toks: ["type"], w: 52, fill: C.type, cap: "Asset" },
  ];
  const gIn = 4, gSep = 14;
  const gw = g => g.toks.length * g.w + (g.toks.length - 1) * gIn;
  let x = midX - (groups.reduce((a, g) => a + gw(g), 0) + (groups.length - 1) * gSep) / 2;
  groups.forEach(g => {
    const start = x;
    g.toks.forEach(t => {
      rrect(x, chipY, g.w, chipH, g.fill, { r: 6 });
      text(x + g.w / 2, chipY + chipH / 2, t, { size: 15, weight: "600", fill: g.tcol ?? C.text });
      x += g.w + gIn;
    });
    text((start + x - gIn) / 2, chipY + chipH + 17, g.cap, { size: 16, weight: "700", fill: C.muted });
    x += gSep - gIn;
  });
  text(midX, fTop + fH - 24,
    ["y = 1 where the asset's cell was flooded in at least m of the mapped events",
     "(m = 2 in the four riverine and haor regions, 1 elsewhere); twelve features per asset"],
    { size: 17, fill: C.muted });

  // ===================== MODEL + ACCURACY =====================
  const bkY = fTop + fH + 24, bkH = 34;
  const mTop = bkY + bkH + 22, mBot = mTop + 340;
  stage(bkY, mBot, "Training and assessment");
  down(midX, fTop + fH, bkY);
  const tw = (R - L) * n.train_pct / 100, rw = (R - L - tw) / 2;
  const seg = (x0, w, fill, s, col = C.text) => {
    svg.append("rect").attr("x", x0).attr("y", bkY).attr("width", w).attr("height", bkH).attr("fill", fill);
    text(x0 + w / 2, bkY + bkH / 2, s, { size: 17, weight: "600", fill: col });
  };
  seg(L, tw, C.train, `${n.block_km} km spatial blocks, randomly assigned: ${n.train_pct} % training`);
  seg(L + tw, rw, C.calibBlk, "calibration");
  seg(L + tw + rw, rw, C.test, "test", "#fff");
  svg.append("rect").attr("x", L).attr("y", bkY).attr("width", R - L).attr("height", bkH)
    .attr("rx", 6).attr("fill", "none").attr("stroke", C.panelStroke);

  const mW = 520, aL = L + mW + colGap, aW = R - aL;
  rrect(L, mTop, mW, mBot - mTop, C.panel, { r: 12, stroke: C.panelStroke });
  panelTitle(L, mTop, "Model training");
  const mx = L + 16, mw = mW - 32, mcx = L + mW / 2;
  box(mx, mTop + 40, mw, 76, C.model,
    [bold("Gradient-boosted decision trees"),
     ["scikit-learn HistGradientBoostingClassifier", { size: 17 }],
     [`${n.boost_iterations} iterations · learning rate ${n.boost_lr} · class-weighted`, { size: 17 }]],
    { size: 17 });
  box(mx, mTop + 130, mw, 54, C.calib,
    [bold("Isotonic calibration on calibration blocks"), "→ flood probability for every asset"],
    { size: 17 });
  down(mcx, mTop + 116, mTop + 130);
  box(mx, mTop + 198, mw, 70, "#FFFFFF",
    ["Compared on the same blocks: random forest, logistic", "regression, GraphSAGE graph network. Terrain hazard",
     "model: logistic regression on 30 m cells \u2192 H"],
    { size: 17, stroke: C.panelStroke, dash: true, fill: C.muted });
  down(mcx - 150, bkY + bkH, mTop + 40);

  rrect(aL, mTop, aW, mBot - mTop, C.acc, { r: 12, stroke: C.arrow, dash: true });
  panelTitle(aL, mTop, "Accuracy assessment");
  text(aL + aW / 2, mTop + 186,
    [["on held-out test blocks", { weight: "700" }],
     "area under the receiver operating", "characteristic curve (AUC), lift in",
     "average precision (AP), precision,", "recall, F1 score, Brier score",
     ["repeated over 20 block", { weight: "700" }], ["assignments; mean and standard", { weight: "700" }], ["deviation (SD),", { weight: "700" }],
     ["corrected resampled t-test", { weight: "700" }],
     "baselines: wetness index alone;", "terrain-threshold labels;",
     "earlier floods → latest year"],
    { size: 17 });
  // test blocks -> assessment; model scores -> assessment
  line([{ x: L + tw + rw + rw / 2, y: bkY + bkH }, { x: L + tw + rw + rw / 2, y: mTop }], { dash: true });
  line([{ x: mx + mw, y: mTop + 164 }, { x: aL, y: mTop + 164 }], { dash: true });

  // ===================== RISK =====================
  const rTop = mBot + 24, rH = 56, rGap = 12, nS = 5;
  const rW = (R - L - (nS - 1) * rGap) / nS;
  stage(rTop, rTop + rH, "Risk");
  const rx = i => L + i * (rW + rGap);
  box(rx(0), rTop, rW, rH, C.calib, [bold("Asset probability"), "calibrated"], { size: 17 });
  box(rx(1), rTop, rW, rH, C.terrain, [bold("Hazard H"), "terrain, 30 m"], { size: 17 });
  box(rx(2), rTop, rW, rH, C.demo, [bold("Exposure E"), "assets \u00b7 people"], { size: 17 });
  box(rx(3), rTop, rW, rH, C.access, [bold("Vulnerability V"), "population, access"], { size: 17 });
  box(rx(4), rTop, rW, rH, C.risk, [bold("Risk \u221b(H\u00b7E\u00b7V)"), "quintile classes"], { size: 17 });
  down(rx(0) + rW / 2, mBot, rTop);
  for (const i of [1, 2, 3]) line([{ x: rx(i) + rW, y: rTop + rH / 2 }, { x: rx(i + 1), y: rTop + rH / 2 }]);

  // ===================== OUTPUTS =====================
  const oTop = rTop + rH + 32, oH = 62, oGap = 14;
  stage(oTop, oTop + oH, "Outputs");
  const oW = (R - L - 3 * oGap) / 4, ox = i => L + i * (oW + oGap);
  const outs = [
    [bold("Ranked assets"), "GeoJSON \u00b7 CSV"],
    [bold("Area summaries"), "GeoJSON \u00b7 CSV"],
    [bold("Rasters and metrics"), "GeoTIFF \u00b7 JSON"],
    [bold("Dashboard and report"), "web map \u00b7 PDF"],
  ];
  outs.forEach((o, i) => box(ox(i), oTop, oW, oH, C.out, o, { size: 17, fill: "#FFFFFF" }));
  const obus = oTop - 16;
  for (const i of [0, 4]) line([{ x: rx(i) + rW / 2, y: rTop + rH }, { x: rx(i) + rW / 2, y: obus }], { head: false });
  line([{ x: rx(0) + rW / 2, y: obus }, { x: rx(4) + rW / 2, y: obus }], { head: false });
  outs.forEach((_, i) => down(ox(i) + oW / 2, obus, oTop));
  svg.attr("height", oTop + oH + 10).attr("viewBox", `0 0 ${W} ${oTop + oH + 10}`);
}

if (typeof globalThis !== "undefined") globalThis.drawChainSX = drawChainSX;
