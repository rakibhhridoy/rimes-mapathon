/* Headless render of the chain diagram: node render.mjs
   Writes chain.svg; make_figures.py (or rsvg-convert) turns it into
   ../fig_chain.pdf. Counts come from counts.json. */
import * as d3 from "d3";
import { JSDOM } from "jsdom";
import fs from "fs";

const dom = new JSDOM("<!DOCTYPE html><body></body>", { pretendToBeVisual: true });
globalThis.document = dom.window.document;
eval(fs.readFileSync(new URL("./chain.js", import.meta.url), "utf8"));
eval(fs.readFileSync(new URL("./chain_softwarex.js", import.meta.url), "utf8"));
// --softwarex draws the SoftwareX revision figure (national counts).
const sx = process.argv.includes("--softwarex");

// --national draws the national partition's counts (counts_national.json),
// for the SoftwareX article; the default counts are the validation regions'.
const national = sx || process.argv.includes("--national");
const counts = JSON.parse(fs.readFileSync(
  new URL(national ? "./counts_national.json" : "./counts.json", import.meta.url), "utf8"));
// --flood-only drops the landslide inventory, for the flood paper's version.
const floodOnly = process.argv.includes("--flood-only");
if (floodOnly) counts.landslides = null;
const outName = sx ? "./chain_softwarex.svg" : floodOnly ? "./chain_flood.svg" : national ? "./chain_national.svg" : "./chain.svg";
const svg = d3.select(dom.window.document.body).append("svg")
  .attr("xmlns", "http://www.w3.org/2000/svg");
(sx ? globalThis.drawChainSX : globalThis.drawChain)(svg, d3, counts);

fs.writeFileSync(new URL(outName, import.meta.url),
  '<?xml version="1.0" encoding="UTF-8"?>\n' + dom.window.document.body.innerHTML);
console.log("wrote " + outName.slice(2));
