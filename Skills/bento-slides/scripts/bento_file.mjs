// What the skill's scripts share about a .bento.html file and the release channel.
import { inflateRawSync } from "node:zlib";

export const DOC_BLOCK = /(<script type="application\/bento\+json" id="bento-doc">)([\s\S]*?)(<\/script>)/;
// Older saves parked the preview in <noscript>; current ones use a <div> plus a remover <script>.
// The div holds nested divs, so the match ends on the remover, never on a </div>.
export const PREVIEW_BLOCK = /<div data-bento-preview[^>]*>[\s\S]*?<script data-bento-preview[^>]*>[\s\S]*?<\/script>|<noscript data-bento-preview[^>]*>[\s\S]*?<\/noscript>/;
export const ENCRYPTED_DOC = /"format"\s*:\s*"bento\/enc"/;
export const LANG_BLOCKS = /<script\b[^>]*type="application\/bento\+lang"[^>]*>[\s\S]*?<\/script>/g;

// The manifest the app's own self-update reads. Its signature is not checked here: this answers "what is latest",
// and the sha256 it pins is compared against the download by upgrade_deck.mjs.
const MANIFEST = "https://bento.page/releases/slides/manifest.json";

export async function latestRelease() {
  // Short, because render_check.mjs waits on this and only prints the answer.
  const res = await fetch(MANIFEST, { signal: AbortSignal.timeout(5000) });
  if (!res.ok) throw new Error(`${MANIFEST} returned ${res.status}`);
  const release = JSON.parse((await res.json()).payload);
  if (release.app !== "bento-slides" || ![release.version, release.sha256, release.url].every((v) => typeof v === "string")) {
    throw new Error(`${MANIFEST} is malformed`);
  }
  return release;
}

export function compareVersions(a, b) {
  const [x, y] = [a, b].map((v) => v.split(".").map(Number));
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? 0) - (y[i] ?? 0);
    if (d) return Math.sign(d);
  }
  return 0;
}

// Base86 as defined by the loader script inside every deck: 5 chars encode 4 bytes, a short tail pads with 85.
const B86 = "!#$%()*+,./0123456789:;=?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz|}~";
const b86v = new Int16Array(128).fill(-1);
for (let q = 0; q < 86; q++) b86v[B86.charCodeAt(q)] = q;
function b86decode(t) {
  const n = t.length, full = (n / 5) | 0, rest = n - full * 5;
  const out = new Uint8Array(full * 4 + (rest ? rest - 1 : 0));
  let o = 0, i = 0, v;
  const c = (j) => {
    const x = t.charCodeAt(j), y = x < 128 ? b86v[x] : -1;
    if (y < 0) throw new Error(`base86: bad character code ${x} at index ${j}`);
    return y;
  };
  for (; i + 5 <= n; i += 5) {
    v = (((c(i) * 86 + c(i + 1)) * 86 + c(i + 2)) * 86 + c(i + 3)) * 86 + c(i + 4);
    out[o++] = (v / 16777216) & 255; out[o++] = (v >>> 16) & 255; out[o++] = (v >>> 8) & 255; out[o++] = v & 255;
  }
  if (rest) {
    v = 0;
    for (let k = 0; k < 5; k++) v = v * 86 + (k < rest ? c(i + k) : 85);
    const tail = [(v / 16777216) & 255, (v >>> 16) & 255, (v >>> 8) & 255, v & 255];
    for (let k = 0; k < rest - 1; k++) out[o++] = tail[k];
  }
  return out;
}

// Base91 as defined by the loader script inside current decks: printable ASCII minus < > {, 2 chars encode 13 bits.
const B91 = Array.from({ length: 94 }, (_, k) => String.fromCharCode(33 + k)).filter((ch) => !"<>{".includes(ch)).join("");
const b91v = new Int16Array(128).fill(-1);
for (let q = 0; q < 91; q++) b91v[B91.charCodeAt(q)] = q;
function b91decode(t) {
  const n = t.length;
  const out = new Uint8Array(((n >> 1) * 13 + (n & 1) * 6) >> 3);
  const c = (j) => {
    const x = t.charCodeAt(j), y = x < 128 ? b91v[x] : -1;
    if (y < 0) throw new Error(`base91: bad character code ${x} at index ${j}`);
    return y;
  };
  let o = 0, acc = 0, bits = 0;
  for (let i = 0; i < n; i += 2) {
    if (i + 1 < n) { acc = (acc << 13) | (c(i) * 91 + c(i + 1)); bits += 13; }
    else { acc = (acc << 6) | c(i); bits += 6; }
    while (bits >= 8 && o < out.length) { bits -= 8; out[o++] = (acc >>> bits) & 255; }
  }
  return out;
}

// LZMA as packed by Bento: 4-byte little-endian output length, then a range-coded stream with
// lc=3 lp=0 pb=0. A port of the loader's own decoder; probability offsets match its table layout.
function lzmaDecode(e) {
  const size = (e[0] | (e[1] << 8) | (e[2] << 16) | (e[3] << 24)) >>> 0;
  const out = new Uint8Array(size);
  const prob = new Uint16Array(8004).fill(1024);
  let range = -1, code = 0, pos = 5, i = 0, state = 0, rep0 = 0, rep1 = 0, rep2 = 0, rep3 = 0, len, v;
  for (let k = 0; k < 4; k++) code = (code << 8) | e[pos++];
  const normalise = () => { if (!(range >>> 24)) { range <<= 8; code = (code << 8) | e[pos++]; } };
  const bit = (d) => {
    const p = prob[d], bound = Math.imul(range >>> 11, p);
    if (code >>> 0 < bound >>> 0) { range = bound; prob[d] = p + ((2048 - p) >> 5); normalise(); return 0; }
    range = (range - bound) | 0; code = (code - bound) | 0; prob[d] = p - (p >> 5); normalise(); return 1;
  };
  const tree = (d, n) => { let m = 1; for (let z = n; z--;) m = m * 2 + bit(d + m); return m - (1 << n); };
  const reverse = (d, n) => { let m = 1, r = 0; for (let k = 0; k < n; k++) { const b = bit(d + m); m = m * 2 + b; r |= b << k; } return r; };
  const length = (d) => (bit(d) ? (bit(d + 1) ? 16 + tree(d + 258, 8) : 8 + tree(d + 130, 3)) : tree(d + 2, 3));
  while (i < size) {
    if (!bit(state << 4)) {
      const base = 1860 + 768 * ((i ? out[i - 1] : 0) >> 5);
      let s = 1;
      if (state > 6) {
        let match = out[i - rep0 - 1], g, y;
        do { g = (match >> 7) & 1; match <<= 1; y = bit(base + ((1 + g) << 8) + s); s = s * 2 + y; } while (g === y && s < 256);
      }
      while (s < 256) s = s * 2 + bit(base + s);
      out[i++] = s;
      state = state < 4 ? 0 : state < 10 ? state - 3 : state - 6;
      continue;
    }
    if (bit(192 + state)) {
      if (bit(204 + state)) {
        if (bit(216 + state)) {
          if (bit(228 + state)) { v = rep3; rep3 = rep2; } else v = rep2;
          rep2 = rep1;
        } else v = rep1;
        rep1 = rep0; rep0 = v;
      } else if (!bit(240 + (state << 4))) {
        state = state < 7 ? 9 : 11;
        out[i] = out[i - rep0 - 1]; i++;
        continue;
      }
      len = length(1346);
      state = state < 7 ? 8 : 11;
    } else {
      rep3 = rep2; rep2 = rep1; rep1 = rep0;
      len = length(832);
      state = state < 7 ? 7 : 10;
      rep0 = tree(432 + ((len < 4 ? len : 3) << 6), 6);
      if (rep0 > 3) {
        const slot = rep0, n = (slot >> 1) - 1;
        rep0 = (2 | (slot & 1)) * 2 ** n;
        if (slot < 14) rep0 += reverse(688 + rep0 - slot, n);
        else {
          v = 0;
          for (let k = n - 4; k--;) { range >>>= 1; v *= 2; if (code >>> 0 >= range) { code = (code - range) | 0; v++; } normalise(); }
          rep0 += v * 16 + reverse(816, 4);
        }
        if (rep0 === 4294967295) break;
      }
    }
    if (rep0 >= i) throw new Error("lzma: distance beyond the start of the output");
    for (len += 2; len-- && i < size;) { out[i] = out[i - rep0 - 1]; i++; }
  }
  if (i !== size) throw new Error(`lzma: the stream ended at ${i} of ${size} bytes`);
  if (pos > e.length) throw new Error("lzma: the stream is truncated");
  return out;
}

// A release that changes the packing must fail here, not read as "no version" (upgrade_deck.mjs would then re-upgrade every run).
const PACKINGS = new Set(["deflate-b64", "deflate-b86", "lzma-b91"]);

export function inflateBlocks(html) {
  for (const [, type] of html.matchAll(/<script\b[^>]*\btype="bento\/([^"]+)"/g)) {
    if (!PACKINGS.has(type)) {
      throw new Error(`Runtime block packed as "bento/${type}", which bento_file.mjs cannot decode. Port the decoder from the deck's loader <script> (the plain one) into bento_file.mjs.`);
    }
  }
  const re = /<script\b([^>]*)type="bento\/(deflate-b64|deflate-b86|lzma-b91)"([^>]*)>([\s\S]*?)<\/script>/g;
  return [...html.matchAll(re)].map((m, i) => {
    const payload = m[4].replace(/\s+/g, "");
    const text =
      m[2] === "lzma-b91" ? Buffer.from(lzmaDecode(b91decode(payload))).toString("utf8")
      : inflateRawSync(m[2] === "deflate-b64" ? Buffer.from(payload, "base64") : Buffer.from(b86decode(payload))).toString("utf8");
    return { id: /id="([^"]+)"/.exec(m[1] + m[3])?.[1] || `block-${i + 1}`, encoding: m[2], text };
  });
}

// Read from the file so no browser is needed; null for a shell that does not carry the marker.
export function runtimeVersion(html) {
  for (const { text } of inflateBlocks(html)) {
    const m = /__bentoRuntime",\{value:"([0-9.]+)"/.exec(text);
    if (m) return m[1];
  }
  return null;
}
