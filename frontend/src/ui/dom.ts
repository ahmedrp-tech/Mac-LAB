export const esc = (v: unknown) => String(v ?? '—').replace(/[&<>"']/g, s => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]!));
export const fmt = (v: number | null | undefined, digits=1) => v == null || !Number.isFinite(v) ? '—' : v.toFixed(digits);
export const $ = <T extends HTMLElement = HTMLElement>(root: ParentNode, selector: string): T => {const e=root.querySelector<T>(selector);if(!e)throw new Error(`Missing ${selector}`);return e;};
export function notice(el:HTMLElement, message:string, type='info'){el.textContent=message;el.className=`notice ${type}`;el.hidden=!message;}
export function errorText(e:unknown){if(e && typeof e==='object' && 'detail' in e && Array.isArray(e.detail))return e.detail.map(x=>`${x.loc?.join('.')}: ${x.msg}`).join('; ');return e instanceof Error?e.message:String(e);}
export const terminal=(state:string)=>['completed','stopped','failed'].includes(state);
const icons = {
  side: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M9 5v14m3-10h5m-5 4h5"/>',
  account: '<circle cx="12" cy="8" r="3"/><path d="M5 19c0-3 3-5 7-5s7 2 7 5"/>',
  chevron: '<path d="m7 10 5 5 5-5"/>',
  lab: '<circle cx="12" cy="12" r="9"/><path d="m10 8 6 4-6 4z"/>',
  results: '<path d="M4 19V13m5 6V9m6 10V5m5 14V2"/>',
  play: '<path d="m8 5 11 7-11 7z"/>',
  pause: '<path d="M9 5v14m6-14v14"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="1"/>',
  reset: '<path d="M3 11a9 9 0 1 1 3 7m-3-7V5m0 6h6"/>',
  camera: '<path d="M4 7h4l2-3h4l2 3h4v13H4z"/><circle cx="12" cy="13" r="3"/>',
  top: '<path d="m12 4 9 5-9 5-9-5zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>',
  cockpit: '<circle cx="12" cy="12" r="9"/><path d="M4 10h16m-8 2v8m-3-8 3 3 3-3"/>',
  orbit: '<circle cx="12" cy="12" r="3"/><path d="M20.4 8a9.3 9.3 0 0 1-1.8 10.5M3.6 16a9.3 9.3 0 0 1 1.8-10.5M15.5 3.5h4.8v4.8M3.7 15.7v4.8h4.8"/>',
  fullscreen: '<path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/>',
  collapse: '<path d="M4 9h5V4m6 0v5h5M9 20v-5H4m16 0h-5v5"/>',
  adjust: '<path d="M4 6h16m-16 6h16m-16 6h16M8 4v4m8 2v4m-6 2v4"/>',
  fault: '<path d="m13 2-8 12h6l-1 8 9-12h-6z"/>',
  agents: '<rect x="9" y="2" width="6" height="6" rx="1"/><path d="M12 8v5m-7 3v-3h14v3"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/>',
  shield: '<path d="m12 3 8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6l8-3Zm-3 9 2 2 4-4"/>',
  radar: '<path d="M5 5a10 10 0 0 0 0 14m14-14a10 10 0 0 1 0 14M8 8a6 6 0 0 0 0 8m8-8a6 6 0 0 1 0 8"/><circle cx="12" cy="12" r="1"/>',
  speed: '<path d="M4 17a9 9 0 1 1 16 0m-8-3 4-5m-8 2-1-1m5-2V6"/>',
  road: '<path d="m9 3-6 18M15 3l6 18M12 4v4m0 3v3m0 3v4"/>',
  time: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  temp: '<path d="M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0Zm3-5v8"/>',
  event: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M8 3v4m8-4v4M4 10h16m-12 5h3m-3 3h5"/>',
  message: '<path d="M4 5h16v11H9l-5 4zm4 4h8m-8 3h5"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
};
export const icon = (name: keyof typeof icons) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${icons[name]}</svg>`;

export const brand = `<span class="brand" translate="no" aria-label="MAC LAB">
  <svg class="brand-mark" viewBox="0 0 74 26" fill="none" aria-hidden="true">
    <path d="M2 21c5-5 12-8 23-9l12-7C45 1 58 1 72 3M10 21c7-4 13-5 22-5h28M33 12l12-6c5-1 12-1 18 0M21 22h51" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>
  </svg>
  <strong>MAC <span>LAB</span></strong>
</span>`;
