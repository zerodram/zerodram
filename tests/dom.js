// A small DOM for the tests in node: as much of it as the functions of src/page.inc need that make files out of an answer
class Style { setProperty(k, v) { this[k] = v; } }
class N {
  constructor(type) { this.nodeType = type; this.parentNode = null; }
  get parentElement() { return this.parentNode; }
  remove() { if (this.parentNode) { const p = this.parentNode; p.childNodes.splice(p.childNodes.indexOf(this), 1); this.parentNode = null; } }
  replaceWith(...all) { const p = this.parentNode; if (!p) return; const i = p.childNodes.indexOf(this); this.remove(); p.put(i, all); }
  before(...all) { this.parentNode.put(this.parentNode.childNodes.indexOf(this), all); }
  after(...all) { this.parentNode.put(this.parentNode.childNodes.indexOf(this) + 1, all); }
  get nextElementSibling() { const l = this.parentNode?.children || []; return l[l.indexOf(this) + 1] || null; }
  get previousElementSibling() { const l = this.parentNode?.children || []; return l[l.indexOf(this) - 1] || null; }
  get nextSibling() { const l = this.parentNode?.childNodes || []; return l[l.indexOf(this) + 1] || null; }
  get previousSibling() { const l = this.parentNode?.childNodes || []; return l[l.indexOf(this) - 1] || null; }
}
class T extends N { constructor(s) { super(3); this.data = String(s); } get textContent() { return this.data; } set textContent(s) { this.data = s; } get nodeName() { return '#text'; } cloneNode() { return new T(this.data); } }
class E extends N {
  constructor(tag) { super(1); this.localName = tag; this.childNodes = []; this.attrs = {}; this.style = new Style(); }
  get tagName() { return this.localName.toUpperCase(); }
  get nodeName() { return this.tagName; }
  put(i, all) { for (const x of all) { const e = x instanceof N ? x : new T(x); e.remove(); this.childNodes.splice(i++, 0, e); e.parentNode = this; } }
  append(...all) { this.put(this.childNodes.length, all); }
  appendChild(x) { this.append(x); return x; }
  prepend(...all) { this.put(0, all); }
  replaceChildren(...all) { for (const c of [...this.childNodes]) c.remove(); this.append(...all); }
  get children() { return this.childNodes.filter(c => c.nodeType === 1); }
  get childElementCount() { return this.children.length; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes.at(-1) || null; }
  get firstElementChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children.at(-1) || null; }
  get textContent() { return this.childNodes.map(c => c.textContent).join(''); }
  set textContent(s) { this.replaceChildren(...(s === '' ? [] : [String(s)])); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  hasAttribute(k) { return k in this.attrs; }
  removeAttribute(k) { delete this.attrs[k]; }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = v; }
  get id() { return this.attrs.id || ''; }
  get href() { return this.attrs.href !== undefined ? new URL(this.attrs.href).href : ''; }
  get hidden() { return 'hidden' in this.attrs; }
  set hidden(v) { v ? this.attrs.hidden = '' : delete this.attrs.hidden; }
  get classList() { const e = this, l = () => e.className.split(/\s+/).filter(Boolean); return {contains: c => l().includes(c), add: (...c) => e.className = [...new Set([...l(), ...c])].join(' '), remove: (...c) => e.className = l().filter(x => !c.includes(x)).join(' '),
    toggle: c => { const has = l().includes(c); e.className = has ? l().filter(x => x !== c).join(' ') : [...l(), c].join(' '); return !has; }, get length() { return l().length; }}; }
  matches(s) { return s.split(/,(?![^(]*\))/).some(one => hits(this, one.trim().split(/\s+(?![^(]*\))/))); }
  closest(s) { for (let e = this; e; e = e.parentNode) if (e.nodeType === 1 && e.matches(s)) return e; return null; }
  querySelectorAll(s) { const out = []; const go = e => e.children.forEach(c => (c.matches(s) && out.push(c), go(c))); go(this); return out; }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  cloneNode(deep) { const e = made(this.localName); Object.assign(e.attrs, this.attrs); if (deep) e.append(...this.childNodes.map(c => c.cloneNode(true))); return e; }
  addEventListener() {}
  removeEventListener() {}
}
class Table extends E { get rows() { const own = tag => this.children.filter(c => c.localName === tag).flatMap(c => c.children.filter(r => r.localName === 'tr')); return [...own('thead'), ...this.children.filter(c => c.localName === 'tr'), ...own('tbody'), ...own('tfoot')]; } }
class Row extends E { get cells() { return this.children.filter(c => /^t[dh]$/.test(c.localName)); } }
class List extends E { get start() { return this.attrs.start !== undefined ? parseInt(this.attrs.start) : 1; } set start(v) { this.attrs.start = String(v); } }
const made = t => new ({table: Table, tr: Row, ol: List}[t] || E)(t);
const simple = (e, s) => { const m = /^([\w*-]*)((?:[.#][\w-]+|\[[^\]]+\]|:not\([^)]*\))*)$/.exec(s); if (!m) throw new Error('selector ' + s);
  return (!m[1] || m[1] === '*' || e.localName === m[1]) && (m[2].match(/[.#][\w-]+|\[[^\]]+\]|:not\([^)]*\)/g) || []).every(p => p[0] === '.' ? e.classList.contains(p.slice(1)) : p[0] === '#' ? e.id === p.slice(1) : p[0] === '[' ? e.hasAttribute(p.slice(1, -1).split('=')[0]) : !e.matches(p.slice(5, -1))); };
const hits = (e, path) => { if (!simple(e, path.at(-1))) return false; let k = path.length - 2; for (let p = e.parentNode; k >= 0 && p; p = p.parentNode) if (p.nodeType === 1 && simple(p, path[k])) k--; return k < 0; };
const nodocument = {documentElement: new E('html'), body: new E('body'), createElement: t => made(t.toLowerCase()), createElementNS: (_, t) => made(t), createTextNode: s => new T(s), title: '', getElementById: () => null, querySelector: () => null, querySelectorAll: () => []};
