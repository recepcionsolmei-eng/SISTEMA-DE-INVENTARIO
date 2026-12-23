/* Sistema Integral de Control de Inventarios · Solmei · Frontend */
"use strict";

const S = { me: null, meta: null, unread: 0, timers: [] };
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 2 });
const mf = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });
const num = (v) => (v === null || v === undefined || v === "" ? "—" : nf.format(v));
const money = (v) => (v === null || v === undefined ? "—" : mf.format(v));
const dt = (v) => (v ? new Date(v.replace(" ", "T")).toLocaleString("es-MX", { dateStyle: "short", timeStyle: "short" }) : "—");
const d10 = (v) => (v ? new Date(v.slice(0, 10) + "T12:00").toLocaleDateString("es-MX", { dateStyle: "medium" }) : "—");
const today = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }; // fecha local (no UTC)
const can = {
  cost: () => S.me.see_cost,
  stock: () => ["admin", "almacen"].includes(S.me.role),
  buy: () => ["admin", "compras"].includes(S.me.role),
  po: () => ["admin", "compras", "almacen", "contabilidad", "gerencia"].includes(S.me.role),
  reports: () => ["admin", "gerencia", "contabilidad", "compras", "almacen"].includes(S.me.role),
  approveCount: () => ["admin", "gerencia"].includes(S.me.role),
  close: () => ["admin", "contabilidad"].includes(S.me.role),
  sync: () => ["admin", "contabilidad", "compras"].includes(S.me.role),
  admin: () => S.me.role === "admin",
  allRequests: () => ["admin", "almacen", "gerencia", "contabilidad", "compras"].includes(S.me.role),
  counts: () => ["admin", "almacen", "gerencia", "contabilidad"].includes(S.me.role),
  perm: (p) => (S.me.perms || []).includes(p),
};

// ---------------------------------------------------------------- iconos
const I = {
  print: '<path d="M6 9V3h12v6M6 18H4a1 1 0 0 1-1-1v-6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v6a1 1 0 0 1-1 1h-2M6 14h12v7H6z"/>',
  home: '<path d="M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
  box: '<path d="M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8"/>',
  req: '<path d="M9 3h6l1 2h3v16H5V5h3zM9 12h6M9 16h4"/>',
  wh: '<path d="M3 21V9l9-6 9 6v12M7 21v-8h10v8M7 17h10"/>',
  cart: '<path d="M3 4h2l2.4 11h11l2-8H6.2M9 20a1 1 0 1 0 0-.01M18 20a1 1 0 1 0 0-.01"/>',
  count: '<path d="M4 4h16v16H4zM8 8h3M8 12h8M8 16h5"/>',
  money: '<path d="M3 6h18v12H3zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M6 9v.01M18 15v.01"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  sync: '<path d="M20 11a8 8 0 0 0-14-5L4 8M4 4v4h4M4 13a8 8 0 0 0 14 5l2-2M20 20v-4h-4"/>',
  gear: '<path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  xls: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5M9 13l4 5M13 13l-4 5"/>',
  x: '<path d="M18 6L6 18M6 6l12 12"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  scan: '<path d="M3 7V4h3M21 7V4h-3M3 17v3h3M21 17v3h-3M7 12h10"/>',
  empty: '<path d="M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  power: '<path d="M18.4 6.6a9 9 0 1 1-12.8 0M12 2v10"/>',
  tool: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  truck: '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2M15 18H9M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.62l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/>',
  chev: '<path d="M6 9l6 6 6-6"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0zM12 9v4M12 17h.01"/>',
  pin: '<path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  dollar: '<circle cx="12" cy="12" r="9"/><path d="M15 9.5c0-1.4-1.3-2.5-3-2.5s-3 1-3 2.3c0 3.2 6 1.8 6 5 0 1.4-1.3 2.4-3 2.4s-3-1-3-2.4M12 5.5V7M12 17v1.5"/>',
  wallet: '<path d="M20 7V5a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V6M17 14h.01"/>',
  piggy: '<path d="M4 12a8 7 0 0 1 14-4.6L21 6v5l-1.5.8A7 7 0 0 1 17 17v3h-3v-2h-4v2H7v-3.3A7 7 0 0 1 4 12zM15 10h.01"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  dash: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
};
const APP_VERSION = "2.1.0";

// Ilustraciones a color del menú principal (64×64). Las clases internas (needle, gear, wheel…) se animan desde styles.css.
const ART = {
  tablero: `<path d="M8 42a24 24 0 0 1 48 0" fill="none" stroke="#E6ECF5" stroke-width="10"/>
    <path d="M8 42a24 24 0 0 1 7-17" fill="none" stroke="#F0503C" stroke-width="10"/>
    <path d="M15 25a24 24 0 0 1 17-7" fill="none" stroke="#FFC93C" stroke-width="10"/>
    <path d="M32 18a24 24 0 0 1 24 24" fill="none" stroke="#34C27A" stroke-width="10"/>
    <g class="needle"><path d="M32 42V21" stroke="#2D3748" stroke-width="4" stroke-linecap="round"/></g>
    <circle cx="32" cy="42" r="5.5" fill="#2D3748"/><circle cx="32" cy="42" r="2" fill="#fff"/>
    <rect x="18" y="50" width="28" height="7" rx="3.5" fill="#4C8DFF"/><rect x="24" y="52.5" width="16" height="2" rx="1" fill="#fff" opacity=".8"/>`,
  materiales: `<g class="hop"><path d="M32 8 54 19v26L32 56 10 45V19z" fill="#E0A86B"/>
    <path d="M32 30 54 19v26L32 56z" fill="#C8894A"/>
    <path d="M32 8 54 19 32 30 10 19z" fill="#F2C48D"/>
    <path d="M18.5 14.8 23.5 12.3 45.5 23.3 40.5 25.8z" fill="#FFE7C2"/>
    <path d="M40.5 25.8 45.5 23.3v8l-5 2.5z" fill="#F5D6A6"/>
    <path d="M14 30.5 24 35.5v8l-10-5z" fill="#fff" opacity=".9"/>
    <path d="M16 34l6 3M16 37.5l4 2" stroke="#C8894A" stroke-width="1.4" stroke-linecap="round"/></g>`,
  solicitudes: `<rect x="8" y="10" width="36" height="46" rx="6" fill="#34C27A"/>
    <rect x="12" y="15" width="28" height="37" rx="3" fill="#fff"/>
    <rect x="19" y="6" width="14" height="9" rx="3" fill="#1F9D5C"/><circle cx="26" cy="9.5" r="2" fill="#fff"/>
    <path class="draw" d="M16 25l2.5 2.5L23 23" fill="none" stroke="#34C27A" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    <path class="draw" d="M16 34l2.5 2.5L23 32" fill="none" stroke="#34C27A" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="19.5" cy="43" r="3.2" fill="none" stroke="#C9D1DC" stroke-width="2"/>
    <rect x="26" y="24" width="11" height="3" rx="1.5" fill="#C9D1DC"/><rect x="26" y="33" width="9" height="3" rx="1.5" fill="#C9D1DC"/><rect x="26" y="42" width="10" height="3" rx="1.5" fill="#C9D1DC"/>
    <g class="pencil"><g transform="rotate(35 50 38)"><rect x="46" y="20" width="8" height="26" rx="2" fill="#FFC93C"/><rect x="46" y="20" width="8" height="5" rx="1.5" fill="#FF5C8A"/>
    <path d="M46 46h8l-4 8z" fill="#F5D6A6"/><path d="M48.7 51.5h2.6L50 54z" fill="#2D3748"/></g></g>`,
  almacen: `<path d="M7 27 32 12l25 15v27a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2z" fill="#4C8DFF"/>
    <path d="M4 28 32 10l28 18" fill="none" stroke="#2F6BE0" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <rect x="25" y="20" width="14" height="5" rx="2.5" fill="#fff"/>
    <rect x="16" y="30" width="32" height="26" fill="#E3ECFF"/>
    <path d="M16 34h32M16 38h32" stroke="#B9CCF5" stroke-width="2"/>
    <g class="hop"><rect x="19" y="44" width="12" height="12" rx="1.5" fill="#E0A86B"/><rect x="23.5" y="44" width="3" height="4" fill="#FFE7C2"/>
    <rect x="32" y="47" width="10" height="9" rx="1.5" fill="#C8894A"/><rect x="21" y="35" width="9" height="9" rx="1.5" fill="#F2C48D"/></g>`,
  herramientas: `<g transform="rotate(45 32 32)"><rect x="30.5" y="7" width="3" height="25" fill="#C9D1DC"/><rect x="31" y="4" width="2" height="4" rx="1" fill="#8C99AB"/>
    <rect x="27.5" y="29" width="9" height="4" rx="1.5" fill="#E0436F"/><rect x="26.5" y="32" width="11" height="24" rx="4" fill="#FF5C8A"/>
    <rect x="29" y="36" width="2" height="16" rx="1" fill="#fff" opacity=".45"/><rect x="33" y="36" width="2" height="16" rx="1" fill="#fff" opacity=".45"/></g>
    <g class="wrench"><g transform="rotate(-45 32 32)"><path d="M28.5 8A7.5 7.5 0 1 0 35.5 8" fill="none" stroke="#6B7A90" stroke-width="6.5" stroke-linecap="round"/>
    <rect x="28.5" y="20" width="7" height="37" rx="3.5" fill="#6B7A90"/><rect x="30.5" y="25" width="2" height="26" rx="1" fill="#fff" opacity=".35"/></g></g>`,
  compras: `<g class="hop"><rect x="22" y="11" width="10" height="11" rx="2" fill="#FFC93C"/><rect x="33" y="7" width="9" height="15" rx="2" fill="#34C27A"/><circle cx="47" cy="16" r="5" fill="#FF5C8A"/></g>
    <path d="M15.5 20H54l-6 20H19.5z" fill="#8B6CFF"/>
    <path d="M25 20v20M34 20v20M43 20v18" stroke="#fff" stroke-opacity=".35" stroke-width="2"/>
    <path d="M5 12h7l7 28h29l6-20" fill="none" stroke="#4A5568" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
    <g class="wheel"><circle cx="23" cy="50" r="5" fill="#4A5568"/><circle cx="23" cy="50" r="1.8" fill="#fff"/></g>
    <g class="wheel"><circle cx="44" cy="50" r="5" fill="#4A5568"/><circle cx="44" cy="50" r="1.8" fill="#fff"/></g>`,
  proveedores: `<g class="truck"><rect x="4" y="15" width="34" height="27" rx="3" fill="#FF5C8A"/>
    <path d="M38 23h11.5l8.5 10v9H38z" fill="#E0436F"/><path d="M41 26.5h7l5.5 6.5H41z" fill="#E3ECFF"/>
    <rect x="14" y="21" width="13" height="12" rx="1.5" fill="#fff" opacity=".92"/><path d="M20.5 21v5" stroke="#FF5C8A" stroke-width="2.2"/>
    <rect x="4" y="40" width="54" height="5" rx="2" fill="#4A5568"/>
    <g class="wheel"><circle cx="15" cy="47" r="6" fill="#2D3748"/><circle cx="15" cy="47" r="2.4" fill="#C9D1DC"/></g>
    <g class="wheel"><circle cx="47" cy="47" r="6" fill="#2D3748"/><circle cx="47" cy="47" r="2.4" fill="#C9D1DC"/></g></g>`,
  conteos: `<rect x="5" y="10" width="42" height="32" rx="4" fill="#fff"/>
    <path d="M11 16v20M14 16v20M18 16v20M20 16v20M24 16v20M28 16v20M30 16v20M34 16v20M37 16v20M41 16v20" stroke="#2D3748" stroke-width="1.8"/>
    <rect x="5" y="10" width="42" height="32" rx="4" fill="none" stroke="#C9D1DC" stroke-width="1.5"/>
    <g class="scan"><circle cx="41" cy="40" r="11" fill="#fff" fill-opacity=".6" stroke="#0E8F8A" stroke-width="5"/>
    <path d="M49 48 57 56" stroke="#0E8F8A" stroke-width="7" stroke-linecap="round"/>
    <path class="draw" d="M36 40l3.5 3.5L46 37" fill="none" stroke="#1F9D5C" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`,
  costos: `<g class="wiggle"><path d="M20 23h24c8 6 13 14 13 21 0 8-6 12-14 12H21c-8 0-14-4-14-12 0-7 5-15 13-21z" fill="#FFB020"/>
    <path d="M23 12c3 2 6 3 9 3s6-1 9-3l-4 10H27z" fill="#F29A00"/><rect x="21" y="20" width="22" height="5" rx="2.5" fill="#C86F00"/>
    <path d="M37.5 33.5c-1.2-1.8-3.2-2.8-5.5-2.8-3.2 0-5.3 1.6-5.3 4s2.6 3.2 5.3 3.7 5.5 1.5 5.5 4.1-2.3 4.2-5.5 4.2c-2.6 0-4.7-1.1-5.8-3M32 27.5v3M32 47v3" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/></g>
    <ellipse cx="54" cy="55" rx="7" ry="3" fill="#E89B00"/><ellipse cx="54" cy="52" rx="7" ry="3" fill="#FFC93C"/>`,
  reportes: `<rect x="7" y="7" width="46" height="50" rx="6" fill="#fff"/><rect x="7" y="7" width="46" height="50" rx="6" fill="none" stroke="#DCD3FF" stroke-width="1.5"/>
    <rect class="bar" x="14" y="38" width="8" height="13" rx="2" fill="#C4B5FF"/><rect class="bar" x="26" y="30" width="8" height="21" rx="2" fill="#8B6CFF"/><rect class="bar" x="38" y="23" width="8" height="28" rx="2" fill="#6A4BE0"/>
    <path class="draw" d="M13 30l11-9 8 5 15-12" fill="none" stroke="#34C27A" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M41 13.5h6.5V20" fill="none" stroke="#34C27A" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>`,
  contpaqi: `<rect x="5" y="7" width="26" height="32" rx="4" fill="#fff"/><path d="M10 15h16M10 21h16M10 27h11" stroke="#C9D1DC" stroke-width="3" stroke-linecap="round"/>
    <rect x="33" y="25" width="26" height="32" rx="4" fill="#1F9D5C"/><path d="M33 35h26M33 45h26M44 25v32" stroke="#fff" stroke-opacity=".55" stroke-width="2"/>
    <g class="spin"><path d="M38 10a17 17 0 0 1 13 10" fill="none" stroke="#4C8DFF" stroke-width="4" stroke-linecap="round"/><path d="M46.5 19.5l5 1.5 1.5-5" fill="none" stroke="#4C8DFF" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M26 54a17 17 0 0 1-13-10" fill="none" stroke="#4C8DFF" stroke-width="4" stroke-linecap="round"/><path d="M17.5 44.5l-5-1.5-1.5 5" fill="none" stroke="#4C8DFF" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></g>`,
  usuarios: `<circle cx="41" cy="18" r="8" fill="#7FB0FF"/><path d="M27 45c0-9 6-15 14-15s14 6 14 15z" fill="#7FB0FF"/>
    <circle cx="25" cy="23" r="9" fill="#F5C6A5"/><path d="M16 22a9 9 0 0 1 18 0c-3-2.6-6-3.6-9-3.6s-6 1-9 3.6z" fill="#4A5568"/>
    <path d="M9 54c0-11 7-18 16-18s16 7 16 18z" fill="#2F6BE0"/>
    <g class="gear"><circle cx="50" cy="48" r="9" fill="none" stroke="#FFB020" stroke-width="4.5" stroke-dasharray="3.4 3.67"/><circle cx="50" cy="48" r="7" fill="#FFB020"/><circle cx="50" cy="48" r="2.6" fill="#fff"/></g>`,
  gastos: `<rect x="6" y="12" width="40" height="44" rx="5" fill="#fff"/><rect x="6" y="12" width="40" height="44" rx="5" fill="none" stroke="#FFD9B8" stroke-width="1.5"/>
    <path d="M6 18a6 6 0 0 1 6-6h28a6 6 0 0 1 6 6v2H6z" fill="#F2762E"/>
    <rect x="12" y="27" width="20" height="3" rx="1.5" fill="#C9D1DC"/><rect x="12" y="34" width="15" height="3" rx="1.5" fill="#C9D1DC"/><rect x="12" y="41" width="18" height="3" rx="1.5" fill="#C9D1DC"/>
    <rect x="34" y="27" width="7" height="3" rx="1.5" fill="#F2762E"/><rect x="34" y="34" width="7" height="3" rx="1.5" fill="#F2762E"/><rect x="34" y="41" width="7" height="3" rx="1.5" fill="#F2762E"/>
    <g class="hop"><circle cx="48" cy="46" r="11" fill="#34C27A"/><path d="M51.5 42c-.8-1.2-2-1.8-3.5-1.8-2 0-3.3 1-3.3 2.4s1.6 2 3.3 2.3 3.5 1 3.5 2.6-1.4 2.6-3.5 2.6c-1.6 0-3-.7-3.7-1.9M48 38.5v2M48 51.5v2" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></g>`,
  proyectos: `<rect x="5" y="16" width="54" height="38" rx="5" fill="#2BB3A3"/><path d="M5 22a6 6 0 0 1 6-6h13l5 5h25a5 5 0 0 1 5 5v1H5z" fill="#1E8F82"/>
    <rect x="12" y="29" width="40" height="19" rx="3" fill="#fff"/>
    <rect class="bar" x="16" y="33" width="20" height="3.4" rx="1.7" fill="#2BB3A3"/><rect class="bar" x="22" y="38.5" width="22" height="3.4" rx="1.7" fill="#FFC93C"/><rect class="bar" x="28" y="44" width="18" height="2.6" rx="1.3" fill="#FF5C8A"/>
    <g class="ping"><circle cx="50" cy="13" r="7" fill="#8C2A45"/><path d="M47 13l2 2 4-4" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>`,
  presupuesto: `<circle cx="28" cy="34" r="22" fill="#E6ECF5"/><path d="M28 34V12a22 22 0 0 1 21 15.5z" fill="#34C27A"/><path d="M28 34l21-6.5a22 22 0 0 1-6 19z" fill="#FFC93C"/>
    <path d="M28 34l15 12.5A22 22 0 0 1 28 56z" fill="#F2762E"/><circle cx="28" cy="34" r="8" fill="#fff"/>
    <g class="needle"><rect x="48" y="40" width="12" height="18" rx="6" fill="#2D3748"/><circle cx="54" cy="45" r="2.6" fill="#F0503C"/><circle cx="54" cy="52" r="2.6" fill="#34C27A"/></g>`,
  perfil: `<rect x="6" y="13" width="52" height="38" rx="6" fill="#fff"/><rect x="6" y="13" width="52" height="38" rx="6" fill="none" stroke="#EBD3DA" stroke-width="1.5"/>
    <path d="M6 19a6 6 0 0 1 6-6h40a6 6 0 0 1 6 6v3H6z" fill="#8C2A45"/>
    <circle cx="21" cy="34" r="7" fill="#F5C6A5"/><path d="M14 33a7 7 0 0 1 14 0c-2.3-2-4.6-2.8-7-2.8s-4.7.8-7 2.8z" fill="#4A5568"/>
    <path d="M11 50c0-6 4.5-9 10-9s10 3 10 9z" fill="#8C2A45"/>
    <rect x="35" y="29" width="17" height="3.4" rx="1.7" fill="#2D3748"/><rect x="35" y="36" width="12" height="3" rx="1.5" fill="#C9D1DC"/><rect x="35" y="42" width="14" height="3" rx="1.5" fill="#C9D1DC"/>
    <circle class="ping" cx="52" cy="15" r="6" fill="#34C27A" stroke="#fff" stroke-width="2"/><path d="M49.5 15l1.8 1.8 3.2-3.4" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>`,
};
const art = (n) => `<svg class="art art-${n}" viewBox="0 0 64 64" aria-hidden="true">${ART[n]}</svg>`;
const icon = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n]}</svg>`;

// ---------------------------------------------------------------- API
async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: {}, credentials: "same-origin" };
  if (opts.body instanceof FormData) o.body = opts.body;
  else if (opts.body !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(opts.body); }
  let res;
  try { res = await fetch(path, o); } catch (e) { throw new Error("No hay conexión con el servidor. Revisa la red e inténtalo de nuevo."); }
  if (res.status === 401 && path !== "/api/login") { S.me = null; renderLogin("Tu sesión terminó. Vuelve a ingresar."); throw new Error("Sesión terminada"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}
const post = (p, b) => api(p, { method: "POST", body: b ?? {} });
const put = (p, b) => api(p, { method: "PUT", body: b ?? {} });
const qs = (o) => { const p = new URLSearchParams(); Object.entries(o).forEach(([k, v]) => { if (v !== "" && v != null) p.set(k, v); }); const s = p.toString(); return s ? "?" + s : ""; };

function toast(msg, type = "") {
  const t = document.createElement("div");
  t.className = "toast " + type;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), type === "bad" ? 6500 : 3800);
}
async function run(btn, fn) {
  if (btn) btn.disabled = true;
  try { return await fn(); } catch (e) { if (e.message !== "Sesión terminada") toast(e.message, "bad"); } finally { if (btn) btn.disabled = false; }
}

// ---------------------------------------------------------------- modal
function modal({ title, body, actions = [], wide = false, onOpen }) {
  return new Promise((resolve) => {
    const ov = document.createElement("div");
    ov.className = "overlay";
    ov.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-labelledby="mt">
      <header><h2 id="mt">${esc(title)}</h2><button class="icon-btn" style="margin-left:auto" data-x aria-label="Cerrar">${icon("x")}</button></header>
      <div class="body">${body}</div>
      <footer>${actions.map((a, i) => `<button class="btn ${a.cls || ""}" data-i="${i}">${esc(a.label)}</button>`).join("")}</footer></div>`;
    const prev = document.activeElement;
    const close = (v) => { ov.remove(); document.removeEventListener("keydown", onKey); prev?.focus?.(); resolve(v); };
    const onKey = (e) => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", onKey);
    ov.addEventListener("click", (e) => { if (e.target === ov) close(null); });
    $("[data-x]", ov).onclick = () => close(null);
    actions.forEach((a, i) => {
      $(`[data-i="${i}"]`, ov).onclick = async (e) => {
        if (!a.run) return close(a.value ?? null);
        const btn = e.currentTarget;
        btn.disabled = true;
        try { const r = await a.run(ov); if (r !== false) close(r ?? true); }
        catch (err) { toast(err.message, "bad"); }
        finally { btn.disabled = false; }
      };
    });
    document.body.appendChild(ov);
    onOpen?.(ov);
    ($("input,select,textarea", $(".body", ov)) || $("[data-i]", ov) || $("[data-x]", ov)).focus();
  });
}
const confirmBox = (title, text, label = "Confirmar", cls = "primary") =>
  modal({ title, body: `<p>${esc(text)}</p>`, actions: [{ label: "Cancelar" }, { label, cls, value: true }] });
async function askReason(title) {
  return modal({ title, body: `<div class="field"><label for="rz">Motivo</label><textarea id="rz" required></textarea></div>`,
    actions: [{ label: "Cancelar" }, { label: "Rechazar", cls: "danger", run: (ov) => { const v = $("#rz", ov).value.trim(); if (!v) { $("#rz", ov).classList.add("invalid"); toast("Escribe el motivo.", "bad"); return false; } return v; } }] });
}

// ---------------------------------------------------------------- pequeños componentes
const loading = () => `<div class="loading" role="status"><div class="spinner"></div>Cargando…</div>`;
const emptyState = (txt) => `<div class="empty">${icon("empty")}<p>${esc(txt)}</p></div>`;
function table(cols, data, { onRow, empty = "No hay registros.", foot } = {}) {
  if (!data.length) return `<div class="table-wrap">${emptyState(empty)}</div>`;
  const head = cols.map((c) => `<th class="${c.num ? "num" : ""} ${c.cls || ""}" scope="col">${esc(c.label)}</th>`).join("");
  const body = data.map((r, i) => `<tr ${onRow ? `class="click" tabindex="0" data-row="${i}"` : ""}>${cols
    .map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.html ? c.html(r) : esc(c.get ? c.get(r) : r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody>${foot || ""}</table></div>`;
}
function bindRows(el, data, fn) {
  $$("tr[data-row]", el).forEach((tr) => {
    const go = () => fn(data[+tr.dataset.row]);
    tr.onclick = (e) => { if (!e.target.closest("button,a,input")) go(); };
    tr.onkeydown = (e) => { if (e.key === "Enter") go(); };
  });
}
const STATUS_CLS = { pendiente_jefe: "warn", pendiente_almacen: "warn", autorizada: "info", en_preparacion: "info", entregada_parcial: "warn", entregada: "vino", recibida: "ok", rechazada: "bad",
  abierta: "info", llegada: "warn", parcial: "warn", recibida_oc: "ok", cancelada: "bad", abierto: "info", capturado: "warn", aplicado: "ok", cancelado: "bad" };
const PO_LABEL = { abierta: "Abierta", llegada: "Llegó · sin cargar", parcial: "Carga parcial", recibida: "Recibida", cancelada: "Cancelada" };
const reqBadge = (r) => `<span class="badge ${STATUS_CLS[r.status]}">${esc(S.meta.status_labels[r.status])}</span>`;
const poBadge = (s) => `<span class="badge ${s === "recibida" ? "ok" : STATUS_CLS[s]}">${esc(PO_LABEL[s])}</span>`;
const stockBadge = (m) => m.status === "agotado" ? `<span class="badge bad">Agotado</span>` : m.status === "minimo" ? `<span class="badge warn">En mínimo</span>` : `<span class="badge ok">Disponible</span>`;
const MOV_LABEL = { entrada: "Entrada", salida: "Salida", devolucion: "Devolución", ajuste_pos: "Ajuste +", ajuste_neg: "Ajuste −", carga_inicial: "Carga inicial",
  transferencia_sal: "Transferencia (sale)", transferencia_ent: "Transferencia (entra)" };
const movBadge = (t) => `<span class="badge ${t === "salida" || t === "ajuste_neg" ? "vino" : t.startsWith("transferencia") ? "info" : "ok"}">${MOV_LABEL[t] || esc(t)}</span>`;
const opts = (list, sel, { value = "id", label = "name", blank } = {}) =>
  (blank !== undefined ? `<option value="">${esc(blank)}</option>` : "") +
  list.map((o) => `<option value="${esc(o[value])}" ${String(o[value]) === String(sel ?? "") ? "selected" : ""}>${esc(typeof label === "function" ? label(o) : o[label])}</option>`).join("");
function bars(data, { valueKey = "value", fmt = money, labelKey = "label", max = 10 } = {}) {
  const d = data.slice(0, max);
  if (!d.length) return emptyState("Sin datos en el periodo.");
  const top = Math.max(...d.map((x) => x[valueKey] || 0)) || 1;
  return `<div class="bars" role="list">${d.map((x) => `<div class="bar-row" role="listitem"><span class="lbl" title="${esc(x[labelKey])}">${esc(x[labelKey])}</span>
    <span class="track"><span class="fill" style="display:block;width:${((x[valueKey] || 0) / top) * 100}%"></span></span><b class="nowrap">${fmt(x[valueKey])}</b></div>`).join("")}</div>`;
}
function columns(data, { valueKey = "value", fmt = money, labelKey = "label" } = {}) {
  if (!data.length) return emptyState("Sin datos en el periodo.");
  const top = Math.max(...data.map((x) => x[valueKey] || 0)) || 1;
  return `<div class="cols" role="list">${data.map((x) => `<div class="col" role="listitem"><span class="v">${fmt(x[valueKey])}</span>
    <span class="b" style="height:${Math.max(2, ((x[valueKey] || 0) / top) * 130)}px"></span><span>${esc(x[labelKey])}</span></div>`).join("")}</div>`;
}
function download(path) { const a = document.createElement("a"); a.href = path; a.rel = "noopener"; document.body.appendChild(a); a.click(); a.remove(); }

// Selector de materiales con búsqueda y existencia visible
function materialPicker(container, { onPick, placeholder = "Busca por código o descripción" }) {
  container.classList.add("picker");
  container.innerHTML = `<input type="search" placeholder="${esc(placeholder)}" aria-label="Buscar material" autocomplete="off"><div class="picker-list" hidden></div>`;
  const input = $("input", container), list = $(".picker-list", container);
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { list.hidden = true; return; }
    timer = setTimeout(async () => {
      const data = await api("/api/materials" + qs({ q, limit: 25 }));
      list.innerHTML = data.length ? data.map((m, i) => `<button type="button" data-i="${i}"><b class="nowrap">${esc(m.code)}</b><span style="flex:1">${esc(m.description)}</span>
        <span class="small muted nowrap">${num(m.stock)} ${esc(m.unit)}</span></button>`).join("") : `<div class="empty small">Sin coincidencias</div>`;
      list.hidden = false;
      $$("button", list).forEach((b) => (b.onclick = () => { const m = data[+b.dataset.i]; input.value = `${m.code} · ${m.description}`; list.hidden = true; onPick(m); }));
    }, 220);
  });
  input.addEventListener("keydown", (e) => { if (e.key === "ArrowDown") $("button", list)?.focus(); if (e.key === "Escape") list.hidden = true; });
  document.addEventListener("click", (e) => { if (!container.contains(e.target)) list.hidden = true; });
  return input;
}

// Selector de empleados activos con búsqueda. El departamento se toma del catálogo de empleados.
function employeePicker(container, { onPick, selected, placeholder = "Busca por nombre, ID o puesto" } = {}) {
  container.classList.add("picker");
  const list0 = S.meta.employees || [];
  container.innerHTML = `<input type="search" placeholder="${esc(placeholder)}" aria-label="Buscar empleado" autocomplete="off"><div class="picker-list" hidden></div>`;
  const input = $("input", container), list = $(".picker-list", container);
  const label = (e) => `${e.name} · ${e.department || "Sin departamento"}`;
  if (selected) { const e = list0.find((x) => x.id === +selected); if (e) { input.value = label(e); container.dataset.id = e.id; } }
  const show = () => {
    const q = input.value.trim().toLowerCase();
    const data = list0.filter((e) => !q || `${e.name} ${e.code} ${e.position || ""} ${e.department || ""}`.toLowerCase().includes(q)).slice(0, 40);
    list.innerHTML = data.length ? data.map((e, i) => `<button type="button" data-i="${i}"><b style="flex:1">${esc(e.name)}</b><span class="small muted nowrap">${esc(e.department || "")}${e.position ? " · " + esc(e.position) : ""}</span></button>`).join("")
      : `<div class="empty small">${list0.length ? "Sin coincidencias" : "Todavía no hay empleados activos. Dalos de alta en Administración › Empleados."}</div>`;
    list.hidden = false;
    $$("button", list).forEach((b) => (b.onclick = () => { const e = data[+b.dataset.i]; input.value = label(e); container.dataset.id = e.id; list.hidden = true; onPick?.(e); }));
  };
  input.addEventListener("focus", show);
  input.addEventListener("input", () => { delete container.dataset.id; onPick?.(null); show(); });
  input.addEventListener("keydown", (e) => { if (e.key === "ArrowDown") $("button", list)?.focus(); if (e.key === "Escape") list.hidden = true; });
  document.addEventListener("click", (e) => { if (!container.contains(e.target)) list.hidden = true; });
  return { get value() { return container.dataset.id ? +container.dataset.id : null; } };
}

// Búsqueda de proveedores: primero por nombre o razón social; la clave y el RFC también encuentran, pero quedan al final.
const normTxt = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9ñ&]+/g, " ").trim();
function supRank(x, q) {
  const qq = normTxt(q); if (!qq) return 0;
  const name = normTxt(x.name), legal = normTxt(x.legal_name), code = normTxt(x.code), rfc = normTxt(x.rfc).replace(/ /g, "");
  const words = qq.split(" ");
  const inName = words.every((w) => `${name} ${legal}`.includes(w));
  if (name.startsWith(qq) || legal.startsWith(qq)) return 0;
  if (inName && words.every((w) => ` ${name} ${legal}`.includes(" " + w))) return 1;
  if (inName) return 2;
  if (code && code.startsWith(qq)) return 3;
  if (rfc && rfc.includes(qq.replace(/ /g, ""))) return 4;
  if (words.every((w) => `${name} ${legal} ${code} ${rfc}`.includes(w))) return 5;
  return -1;
}
const supFilter = (list, q, max = Infinity) => list.map((x) => [supRank(x, q), x]).filter(([r]) => r >= 0)
  .sort((a, b) => a[0] - b[0] || String(a[1].name).localeCompare(String(b[1].name), "es")).slice(0, max).map(([, x]) => x);

// Convierte un <select> de proveedores en búsqueda predictiva. El <select> sigue guardando el valor,
// así que los formularios lo leen igual que antes.
function supplierCombo(sel) {
  if (sel.dataset.supOk) return; sel.dataset.supOk = "1";
  const list0 = (S.meta.suppliers || []).filter((x) => [...sel.options].some((o) => o.value === String(x.id)));
  const blank = [...sel.options].find((o) => o.value === "");
  const box = document.createElement("div"); box.className = "picker";
  const iid = sel.id ? sel.id + "_buscar" : "";
  box.innerHTML = `<input type="search" ${iid ? `id="${iid}"` : ""} placeholder="Escribe el nombre o razón social" aria-label="Buscar proveedor por nombre o razón social" autocomplete="off"><div class="picker-list" hidden></div>`;
  sel.hidden = true; sel.tabIndex = -1; sel.after(box); box.appendChild(sel);
  const lab = sel.id && document.querySelector(`label[for="${sel.id}"]`); if (lab) lab.htmlFor = iid;
  const input = $("input", box), list = $(".picker-list", box);
  const label = (x) => x.name + (x.legal_name && normTxt(x.legal_name) !== normTxt(x.name) ? ` (${x.legal_name})` : "");
  const syncText = () => { const x = list0.find((s) => String(s.id) === sel.value); input.value = x ? label(x) : ""; input.placeholder = x || !blank || !blank.textContent.trim() || blank.textContent === "Selecciona…" ? "Escribe el nombre o razón social" : `${blank.textContent} · escribe para buscar`; };
  const set = (v) => { sel.value = v; sel.dispatchEvent(new Event("change", { bubbles: true })); };
  const show = () => {
    const q = input.value.trim(), cur = list0.find((s) => String(s.id) === sel.value);
    const data = supFilter(list0, cur && q === label(cur) ? "" : q, 30);
    list.innerHTML = (blank && sel.value ? `<button type="button" data-v=""><span class="muted">${esc(blank.textContent || "Sin proveedor")}</span></button>` : "") +
      (data.length ? data.map((x, i) => `<button type="button" data-i="${i}"><span style="flex:1"><b>${esc(x.name)}</b>${x.legal_name && normTxt(x.legal_name) !== normTxt(x.name) ? `<br><span class="small muted">${esc(x.legal_name)}</span>` : ""}</span><span class="small muted nowrap">${x.rfc ? "RFC " + esc(x.rfc) : esc(x.code || "")}</span></button>`).join("")
        : `<div class="empty small">${list0.length ? "Sin coincidencias. Prueba con otra parte del nombre o con el RFC." : "Todavía no hay proveedores activos."}</div>`);
    list.hidden = false;
    $$("button", list).forEach((b) => (b.onclick = () => { set(b.dataset.v === "" ? "" : String(data[+b.dataset.i].id)); syncText(); list.hidden = true; input.focus(); }));
  };
  syncText();
  sel.addEventListener("change", syncText);
  input.addEventListener("focus", () => { input.select(); show(); });
  input.addEventListener("input", () => { if (sel.value) set(""); show(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); $("button", list)?.focus(); }
    if (e.key === "Enter") { const b = $("button[data-i]", list); if (!list.hidden && b) { e.preventDefault(); b.click(); } }
    if (e.key === "Escape") { list.hidden = true; syncText(); }
  });
  list.addEventListener("keydown", (e) => { const b = document.activeElement; if (e.key === "ArrowDown") { e.preventDefault(); b.nextElementSibling?.focus(); } if (e.key === "ArrowUp") { e.preventDefault(); (b.previousElementSibling || input).focus(); } });
  document.addEventListener("click", (e) => { if (!box.contains(e.target) && !list.hidden) { list.hidden = true; if (!sel.value) input.value = ""; } });
}
new MutationObserver(() => $$("select[data-sup]:not([data-sup-ok]), select#f_sup:not([data-sup-ok])").forEach(supplierCombo))
  .observe(document.documentElement, { childList: true, subtree: true });

// Rack, sección y caja dependientes del catálogo de ubicaciones activas; muestra el código R1-A1.
function locationSelects(container, { selected = "", onChange, allowBlank = true, list } = {}) {
  const locs = list || S.meta.locations || [];
  const uniq = (a) => [...new Set(a)];
  container.classList.add("loc-select");
  container.innerHTML = `<div class="field"><label>Rack</label><select data-k="rack"></select></div>
    <div class="field"><label>Sección</label><select data-k="section"></select></div>
    <div class="field"><label>Caja</label><select data-k="box"></select></div>
    <div class="field"><label>Código</label><output class="loc-code">—</output></div>`;
  const [r, sct, b] = ["rack", "section", "box"].map((k) => $(`[data-k="${k}"]`, container));
  const cur = locs.find((l) => l.code === selected) || {};
  const fill = (sel, values, val, fmt) => { sel.innerHTML = (allowBlank ? `<option value="">—</option>` : "") + values.map((v) => `<option value="${esc(v)}" ${String(v) === String(val ?? "") ? "selected" : ""}>${esc(fmt(v))}</option>`).join(""); };
  const refresh = (changed) => {
    if (changed !== "section" && changed !== "box") fill(sct, uniq(locs.filter((l) => String(l.rack) === r.value).map((l) => l.section)), changed ? "" : cur.section, (v) => v);
    if (changed !== "box") fill(b, uniq(locs.filter((l) => String(l.rack) === r.value && l.section === sct.value).map((l) => l.box)), changed ? "" : cur.box, (v) => v);
    const loc = locs.find((l) => String(l.rack) === r.value && l.section === sct.value && String(l.box) === b.value);
    $(".loc-code", container).textContent = loc ? loc.code : "—";
    container.dataset.id = loc ? loc.id : "";
    if (changed) onChange?.(loc || null);
  };
  fill(r, uniq(locs.map((l) => l.rack)), cur.rack, (v) => `Rack ${v}`);
  refresh();
  r.onchange = () => refresh("rack"); sct.onchange = () => refresh("section"); b.onchange = () => refresh("box");
  return { get value() { return locs.find((l) => String(l.id) === container.dataset.id) || null; } };
}

// Identificador único por formulario para que un doble clic no duplique el registro
const formToken = () => (window.crypto?.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);

// Reduce fotos del celular (4-8 MB) a 1600 px para que suban rápido por la red
async function shrinkImage(file, max = 1600) {
  if (!file || !/^image\//.test(file.type) || file.type === "image/gif") return file;
  try {
    const url = URL.createObjectURL(file);
    const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = url; });
    URL.revokeObjectURL(url);
    const k = Math.min(1, max / Math.max(img.width, img.height));
    if (k === 1 && file.size < 1.5e6) return file;
    const cv = document.createElement("canvas"); cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    const blob = await new Promise((ok) => cv.toBlob(ok, "image/jpeg", 0.85));
    return blob ? new File([blob], (file.name || "foto").replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }) : file;
  } catch { return file; }
}
function lightbox(src, title = "Fotografía") {
  modal({ title, wide: true, body: `<img src="${esc(src)}" alt="${esc(title)}" style="width:100%;max-height:75vh;object-fit:contain;border-radius:8px;background:#fff">`, actions: [{ label: "Cerrar" }] });
}
const noPhoto = (txt = "Sin imagen todavía") => `<div class="no-photo" role="img" aria-label="${esc(txt)}">${icon("box")}<span>${esc(txt)}</span></div>`;
const AV = { disponible: ["Disponible", "ok"], en_minimo: ["En inventario mínimo", "warn"], por_debajo: ["Por debajo del mínimo", "warn"],
  agotado: ["Agotado", "bad"], reservado_parcial: ["Reservado parcialmente", "info"], no_disponible: ["No disponible", "bad"] };
const avBadge = (m) => { if (m.inventoriable === 0) return `<span class="badge">No inventariable</span>`; const a = AV[m.availability] || AV.disponible; return `<span class="badge ${a[1]}">${a[0]}</span>`; };
const qty = (v, u) => `${num(v)} <span class="small muted">${esc(u || "")}</span>`;
// Datos provisionales (existencia, costo o ubicación capturados de forma temporal)
const PEND = { existencia: "Existencia", costo: "Costo", ubicacion: "Ubicación", codigo: "Código CONTPAQi" };
const pendBadge = (list) => (list && list.length ? ` <span class="badge warn" title="Dato provisional: ${esc(list.map((k) => PEND[k] || k).join(", "))} pendiente de validar">Por validar</span>` : "");

// Lector de QR o código de barras con la cámara (si el navegador lo permite)
async function scanCode() {
  if (!("BarcodeDetector" in window)) { toast("Este navegador no lee códigos con la cámara. Usa un lector USB o escribe el código.", "bad"); return null; }
  return modal({ title: "Escanear código", body: `<video id="cam" playsinline style="width:100%;border-radius:8px;background:#000"></video><p class="muted small">Apunta la cámara al QR del material, herramienta o ubicación. Solo abre la ficha: nada se registra sin que lo confirmes.</p>`,
    actions: [{ label: "Cancelar" }],
    onOpen: async (ov) => {
      const video = $("#cam", ov);
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        video.srcObject = stream; await video.play();
        const det = new BarcodeDetector();
        const tick = async () => {
          if (!document.body.contains(video)) { stream.getTracks().forEach((t) => t.stop()); return; }
          const codes = await det.detect(video).catch(() => []);
          if (codes.length) {
            stream.getTracks().forEach((t) => t.stop()); ov.remove();
            const raw = codes[0].rawValue, mm = raw.match(/\/m\/(\d+)\b/), hh = raw.match(/\/h\/(\d+)\b/), ll = raw.match(/\/l\/(\d+)\b/), hs = raw.match(/#(\/catalogo\?.*)$/);
            location.hash = mm ? `#/catalogo/${mm[1]}` : hh ? `#/herramientas/${hh[1]}` : ll ? `#/ubicacion/${ll[1]}` : hs ? "#" + hs[1] : `#/catalogo?code=${encodeURIComponent(raw)}`; return;
          }
          requestAnimationFrame(tick);
        };
        tick();
      } catch { toast("No se pudo abrir la cámara.", "bad"); }
    } });
}

// Lectura de QR para llenar formularios. Con cámara en vivo cuando el navegador lo permite (HTTPS o
// localhost); si no, con una foto del código (funciona en cualquier celular por la red de la oficina).
let jsqrReady = null;
const loadJsQR = () => (jsqrReady ??= new Promise((ok, bad) => { const sc = document.createElement("script"); sc.src = "/static/vendor/jsQR.js"; sc.onload = ok; sc.onerror = () => { jsqrReady = null; bad(new Error("No se pudo cargar el lector de QR.")); }; document.head.append(sc); }));
async function qrFromImage(file) {
  await loadJsQR();
  const img = await createImageBitmap(file), k = Math.min(1, 1600 / Math.max(img.width, img.height));
  const cv = document.createElement("canvas"); cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
  const cx = cv.getContext("2d"); cx.drawImage(img, 0, 0, cv.width, cv.height);
  const r = window.jsQR(cx.getImageData(0, 0, cv.width, cv.height).data, cv.width, cv.height);
  return r ? r.data : null;
}
async function readQR() {
  const live = "BarcodeDetector" in window && window.isSecureContext && navigator.mediaDevices;
  let result = null;
  const finish = (ov, raw) => { result = raw; $("[data-x]", ov).click(); };
  await modal({ title: "Escanear código QR", body: live ? `<video id="qcam" playsinline style="width:100%;border-radius:8px;background:#000"></video><p class="muted small">Apunta la cámara a la etiqueta QR del material o de la caja.</p>`
    : `<p>Toma una foto de la etiqueta QR del material o de la caja. El sistema identifica el producto y llena los datos.</p><label class="btn primary">${icon("scan")}Tomar foto del QR<input id="qfile" type="file" accept="image/*" capture="environment" class="sr-only"></label><p class="small muted mt" id="qmsg" aria-live="polite"></p>`,
    actions: [{ label: "Cancelar" }],
    onOpen: async (ov) => {
      if (live) {
        const video = $("#qcam", ov);
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
          video.srcObject = stream; await video.play();
          const det = new BarcodeDetector({ formats: ["qr_code"] });
          const tick = async () => {
            if (!document.body.contains(video)) { stream.getTracks().forEach((t) => t.stop()); return; }
            const codes = await det.detect(video).catch(() => []);
            if (codes.length) { stream.getTracks().forEach((t) => t.stop()); finish(ov, codes[0].rawValue); return; }
            requestAnimationFrame(tick);
          };
          tick();
        } catch { toast("No se pudo abrir la cámara.", "bad"); }
        return;
      }
      $("#qfile", ov).onchange = async (e) => {
        const f = e.target.files[0]; if (!f) return;
        $("#qmsg", ov).textContent = "Leyendo el código…";
        try {
          const raw = await qrFromImage(f);
          if (raw) finish(ov, raw); else $("#qmsg", ov).textContent = "No se encontró un QR en la foto. Acércate a la etiqueta y vuelve a intentarlo.";
        } catch (err) { $("#qmsg", ov).textContent = err.message; }
      };
    } });
  return result;
}

// ---------------------------------------------------------------- login y shell
function renderLogin(msg) {
  S.timers.forEach(clearInterval); S.timers = [];
  $("#root").innerHTML = `<div class="login"><div class="card">
    <img class="login-logo" src="/static/logo.png" alt="Solmei · We'll make it happen">
    <h1>Control de Inventarios</h1><p class="muted">Solmei · Soluciones Mecatrónicas Industriales</p>
    ${msg ? `<div class="alert warn">${esc(msg)}</div>` : ""}
    <form id="lf" novalidate>
      <div class="field"><label for="u">Usuario</label><input id="u" type="text" autocomplete="username" required></div>
      <div class="field"><label for="p">Contraseña</label><input id="p" type="password" autocomplete="current-password" required></div>
      <div class="err" id="le" role="alert" style="color:var(--bad);font-size:14px"></div>
      <button class="btn primary" type="submit">Ingresar</button>
    </form></div></div>`;
  $("#u").focus();
  $("#lf").onsubmit = async (e) => {
    e.preventDefault();
    const b = $("button", e.target);
    b.disabled = true;
    try { S.me = await post("/api/login", { username: $("#u").value, password: $("#p").value }); await boot(); }
    catch (err) { $("#le").textContent = err.message; }
    finally { b.disabled = false; }
  };
}

// Botones del menú principal: [enlace, ilustración, título, color, qué hace, contador de pendientes]
function menuTiles(d = {}) {
  // Orden fijo de 16 módulos; cada quien ve solo los que su rol y permisos le permiten.
  const r = S.me.role, w = d.warehouse || {}, mine = d.my_requests || {}, buy = d.purchases || {};
  const reqPending = (d.head_pending || 0) + (w.to_authorize || 0) + (w.to_prepare || 0) + (w.to_deliver || 0) + (mine.entregada || 0);
  const all = [
    [true, "#/tablero", "tablero", "Tablero", "#3B82F6", "Resumen, alertas y pendientes"],
    [true, "#/catalogo", "materiales", "Materiales", "#F08C2E", "Fichas, fotos, existencias y ubicación"],
    [true, "#/solicitudes", "solicitudes", "Solicitudes", "#22A861", "Pide material y sigue su estatus", reqPending],
    [canWh(), "#/almacen", "almacen", "Almacén", "#2F6BE0", "Entradas, salidas, devoluciones y control diario", (w.pending_loads || 0) + (w.returns || 0)],
    [canWh() || can.perm("admin_herramientas") || can.perm("registrar_prestamos"), "#/herramientas", "herramientas", "Herramientas", "#E8467C", "Préstamos, resguardos y estatus"],
    [can.po(), "#/compras", "compras", "Compras", "#7C5CFA", "Órdenes de compra y reabasto", buy.late || 0],
    [can.po(), "#/compras/proveedores", "proveedores", "Proveedores", "#E0436F", "Directorio e historial de compras"],
    [canExp(), "#/gastos", "gastos", "Control de gastos", "#F2762E", "Registro, autorización y pagos", d.expenses_pending || 0],
    [canPrj(), "#/proyectos", "proyectos", "Proyectos", "#1E9E90", "Datos, responsable y presupuesto"],
    [canBudget(), "#/presupuesto", "presupuesto", "Control presupuestal", "#8C2A45", "Asignado contra ejercido y semáforo", d.budget_over || 0],
    [can.counts(), "#/conteos", "conteos", "Inventario físico", "#12A3A0", "Conteos y ajustes autorizados"],
    [can.cost(), "#/contabilidad", "costos", "Costos y valorización", "#F2A100", "Valor del inventario y cierres"],
    [can.reports(), "#/reportes", "reportes", "Indicadores y reportes", "#6A4BE0", "Metas, gráficas y Excel"],
    [can.sync(), "#/contpaqi", "contpaqi", "CONTPAQi", "#1F9D5C", "Importar y exportar datos"],
    [r === "admin" || r === "gerencia", "#/admin", "usuarios", "Usuarios y administración", "#2F6BE0", "Usuarios, permisos, catálogos y metas"],
    [true, "#/perfil", "perfil", "Mi perfil", "#8C2A45", "Tus datos, solicitudes y herramientas"]];
  const MOD = ["mod_tablero", "mod_materiales", "mod_solicitudes", "mod_almacen", "mod_herramientas", "mod_compras", "mod_proveedores", "mod_gastos", "mod_proyectos",
    "mod_presupuesto", "mod_inventario_fisico", "mod_costos", "mod_reportes", "mod_contpaqi", "mod_admin", null];
  return all.filter((x, i) => x[0] && (!MOD[i] || can.perm(MOD[i]))).map((x) => x.slice(1));
}
// Pantallas de cada módulo: si al usuario se le quitó el módulo, no se abren aunque escriba la dirección.
const ROUTE_MOD = [[/^\/tablero/, "mod_tablero"], [/^\/catalogo/, "mod_materiales"], [/^\/solicitudes/, "mod_solicitudes"], [/^\/almacen/, "mod_almacen"],
  [/^\/herramientas/, "mod_herramientas"], [/^\/compras\/proveedores/, "mod_proveedores"], [/^\/compras/, "mod_compras"], [/^\/gastos/, "mod_gastos"], [/^\/proyectos/, "mod_proyectos"],
  [/^\/presupuesto/, "mod_presupuesto"], [/^\/conteos/, "mod_inventario_fisico"], [/^\/contabilidad/, "mod_costos"], [/^\/reportes/, "mod_reportes"], [/^\/contpaqi/, "mod_contpaqi"], [/^\/admin/, "mod_admin"]];

// Navegación lateral: agrupa los mismos módulos del menú principal. Cada liga abre una pantalla que ya existía;
// solo se muestran las que el perfil puede abrir (misma regla que las tarjetas del inicio).
const NAV = [
  { id: "inicio", label: "Inicio", icon: "home", href: "#/inicio", items: [["#/tablero", "Tablero", "dash"], ["#/reportes", "Indicadores y reportes", "chart"]] },
  { id: "almacen", label: "Gestión de almacén", icon: "box", items: [["#/catalogo", "Materiales", "box"], ["#/solicitudes", "Solicitudes", "req"], ["#/almacen", "Almacén", "wh"],
    ["#/herramientas", "Herramientas", "tool"], ["#/conteos", "Inventario físico", "count"], ["#/almacen/ubicaciones", "Ubicaciones", "pin", "#/almacen"],
    ["qr", "Códigos QR", "qr", "#/catalogo"], ["#/almacen/movimientos", "Historial de movimientos", "history", "#/almacen"], ["#/catalogo?status=minimo", "Alertas de stock", "alert", "#/catalogo"]] },
  { id: "compras", label: "Gestión de compras", icon: "cart", items: [["#/compras", "Compras", "cart"], ["#/compras/proveedores", "Proveedores", "truck"]] },
  { id: "finanzas", label: "Gestión financiera", icon: "dollar", items: [["#/gastos", "Control de gastos", "wallet"], ["#/presupuesto", "Control presupuestal", "piggy"], ["#/contabilidad", "Costos y valorización", "money"]] },
  { id: "proyectos", label: "Gestión de proyectos", icon: "folder", items: [["#/proyectos", "Proyectos", "folder"]] },
  { id: "sistema", label: "Administración del sistema", icon: "gear", items: [["#/contpaqi", "CONTPAQi", "sync"], ["#/admin", "Usuarios y administración", "users"], ["#/perfil", "Mi perfil", "user"]] }];
const lsGet = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
const initials = (n) => String(n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();

function sidebarHTML(d = {}) {
  const tiles = menuTiles(d), vis = new Map(tiles.map((t) => [t[0], t[5] || 0]));
  const open = JSON.parse(lsGet("sb_open") || '["inicio","almacen"]');
  const cnt = (n) => (n ? `<span class="sb-cnt">${n > 99 ? "99+" : n}</span>` : "");
  return NAV.map((g) => {
    const items = g.items.filter(([h, , , need]) => (need ? vis.has(need) : vis.has(h)));
    if (!items.length && !g.href) return "";
    const isOpen = open.includes(g.id);
    const total = items.reduce((a, [h]) => a + (vis.get(h) || 0), 0);
    const headInner = `${icon(g.icon)}<span class="sb-l">${esc(g.label)}</span>`;
    const head = g.href
      ? `<div class="sb-head"><a class="sb-link sb-top" href="${g.href}" data-nav="${g.href}" title="${esc(g.label)}">${headInner}</a>${items.length ? `<button class="sb-chev" type="button" aria-label="Mostrar u ocultar ${esc(g.label)}" aria-expanded="${isOpen}" data-g="${g.id}">${icon("chev")}</button>` : ""}</div>`
      : `<button class="sb-link sb-grp" type="button" aria-expanded="${isOpen}" data-g="${g.id}" title="${esc(g.label)}">${headInner}${!isOpen ? cnt(total) : ""}<span class="sb-chev-i">${icon("chev")}</span></button>`;
    return `<div class="sb-group ${isOpen ? "open" : ""}" data-gid="${g.id}">${head}<div class="sb-items">${items.map(([h, l, ic]) =>
      h === "qr" ? `<button type="button" class="sb-link sb-sub" id="sb_qr" title="${esc(l)}">${icon(ic)}<span class="sb-l">${esc(l)}</span></button>`
        : `<a class="sb-link sb-sub" href="${h}" data-nav="${h}" title="${esc(l)}">${icon(ic)}<span class="sb-l">${esc(l)}</span>${cnt(vis.get(h))}</a>`).join("")}</div></div>`;
  }).join("");
}
function bindSidebar() {
  const nav = $("#sbnav");
  $$("[data-g]", nav).forEach((b) => (b.onclick = () => {
    if (document.body.classList.contains("sb-min") && innerWidth > 1024) { document.body.classList.remove("sb-min"); lsSet("sb_min", "0"); }
    const g = b.dataset.g, box = b.closest(".sb-group"), on = !box.classList.contains("open");
    box.classList.toggle("open", on); b.setAttribute("aria-expanded", on);
    const open = new Set(JSON.parse(lsGet("sb_open") || '["inicio","almacen"]')); on ? open.add(g) : open.delete(g); lsSet("sb_open", JSON.stringify([...open]));
  }));
  if ($("#sb_qr")) $("#sb_qr").onclick = async () => {
    closeSidebar();
    const raw = await readQR(); if (!raw) return;
    const mm = raw.match(/\/m\/(\d+)\b/), hh = raw.match(/\/h\/(\d+)\b/), ll = raw.match(/\/l\/(\d+)\b/), hs = raw.match(/#(\/catalogo\?.*)$/);
    location.hash = mm ? `#/catalogo/${mm[1]}` : hh ? `#/herramientas/${hh[1]}` : ll ? `#/ubicacion/${ll[1]}` : hs ? "#" + hs[1] : `#/catalogo?code=${encodeURIComponent(raw)}`;
  };
  markNav();
}
function refreshSidebar(d) { const nav = $("#sbnav"); if (!nav) return; nav.innerHTML = sidebarHTML(d); bindSidebar(); }
// Marca la opción de la pantalla abierta (la coincidencia más larga) y abre su grupo.
function markNav() {
  const cur = location.hash || "#/inicio", [cp, cq] = cur.split("?");
  let best = null, bl = -1;
  $$("#sbnav [data-nav]").forEach((a) => {
    const [hp, hq] = a.dataset.nav.split("?");
    const ok = hq ? cp === hp && (cq || "").includes(hq) : cp === hp || cp.startsWith(hp + "/");
    const len = hp.length + (hq ? 100 : 0);
    if (ok && len > bl) { best = a; bl = len; }
    a.classList.remove("active"); a.removeAttribute("aria-current");
  });
  $$("#sbnav .sb-group").forEach((g) => g.classList.remove("has-active"));
  if (best) { best.classList.add("active"); best.setAttribute("aria-current", "page"); const g = best.closest(".sb-group"); g?.classList.add("open", "has-active"); }
}
const closeSidebar = () => document.body.classList.remove("sb-open");

function renderShell() {
  const me = S.me;
  if (lsGet("sb_min") === "1") document.body.classList.add("sb-min");
  $("#root").innerHTML = `<div class="app">
    <aside class="sidebar" id="sidebar" aria-label="Navegación principal">
      <a class="sb-brand" href="#/inicio" aria-label="Inicio"><img src="/static/logo-oscuro.png" alt="Solmei"></a>
      <nav class="sb-nav" id="sbnav">${sidebarHTML()}</nav>
      <div class="sb-foot" aria-hidden="true"><span class="sb-tag">We'll make it happen</span><span class="sb-stripes"></span></div>
    </aside>
    <div class="sb-scrim" id="sbscrim"></div>
    <div class="app-col">
      <header class="topbar">
        <button class="icon-btn tb-burger" id="sbtoggle" aria-label="Mostrar u ocultar el menú lateral">${icon("menu")}</button>
        <a class="tb-app" href="#/inicio"><span class="tb-mark">${icon("box")}</span><span class="tb-titles"><b>Control de Inventarios</b><small>Consulta, controla y optimiza tus recursos</small></span></a>
        <div class="gsearch" role="search">${icon("search")}<input id="gq" type="search" autocomplete="off" placeholder="Buscar materiales, órdenes, solicitudes... (Ctrl + K)" aria-label="Búsqueda general"><div class="gs-res" id="gres" hidden></div></div>
        <div class="top-actions">
          <button class="icon-btn tb-srch" id="gsbtn" aria-label="Buscar">${icon("search")}</button>
          <button class="icon-btn" id="theme" aria-label="Cambiar modo claro u oscuro" title="Modo claro u oscuro">${icon("moon")}</button>
          <span class="tb-div" aria-hidden="true"></span>
          <button class="icon-btn tb-bell" id="bell" aria-label="Notificaciones">${icon("bell")}<span class="dot" id="unread" hidden></span></button>
          <div class="um">
            <button class="um-btn" id="umbtn" aria-haspopup="menu" aria-expanded="false"><span class="um-av">${esc(initials(me.name))}</span><span class="um-t"><b>${esc(me.name)}</b><small>${esc(me.role_label)}${me.is_head ? " · Jefe de área" : ""}</small></span>${icon("chev")}</button>
            <div class="um-menu" id="ummenu" role="menu" hidden>
              <div class="um-hd"><b>${esc(me.name)}</b><small>${esc(me.role_label)}</small></div>
              <a role="menuitem" href="#/perfil">${icon("user")}Mi perfil</a>
              <button role="menuitem" type="button" id="theme2">${icon("moon")}Modo claro u oscuro</button>
              <button role="menuitem" type="button" id="logout" class="um-out">${icon("logout")}Cerrar sesión</button>
            </div>
          </div>
        </div>
      </header>
      <main id="main" tabindex="-1"></main>
      <footer class="statusbar">
        <a href="#/perfil" class="sb-item">${icon("users")}<span><b>Bienvenido:</b> ${esc(me.name)}</span></a>
        <span class="sb-item">${icon("shield")}<span><b>Rol:</b> ${esc(me.role_label)}${me.is_head ? " · Jefe de área" : ""}</span></span>
        ${can.sync() ? `<a class="sb-item" id="sbcq" href="#/contpaqi">${icon("sync")}<span><b>CONTPAQi:</b> consultando…</span></a>` : ""}
        <span class="sb-item sb-ver">${icon("info")}<span>Versión <b>${APP_VERSION}</b></span></span>
      </footer>
    </div></div>`;
  const toggleTheme = () => { const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = t; lsSet("theme", t); };
  $("#theme").onclick = toggleTheme;
  $("#theme2").onclick = () => { toggleTheme(); $("#ummenu").hidden = true; };
  $("#bell").onclick = openNotifications;
  $("#logout").onclick = async () => { await post("/api/logout"); S.me = null; document.body.classList.remove("sb-open"); renderLogin(); };
  $("#sbtoggle").onclick = () => {
    if (innerWidth <= 1024) document.body.classList.toggle("sb-open");
    else { const m = document.body.classList.toggle("sb-min"); lsSet("sb_min", m ? "1" : "0"); }
  };
  $("#sbscrim").onclick = closeSidebar;
  $("#sidebar").addEventListener("click", (e) => { if (e.target.closest("a[href]") && innerWidth <= 1024) closeSidebar(); });
  const um = $("#ummenu");
  $("#umbtn").onclick = (e) => { e.stopPropagation(); um.hidden = !um.hidden; $("#umbtn").setAttribute("aria-expanded", !um.hidden); };
  document.addEventListener("click", (e) => { if (!e.target.closest(".um")) { um.hidden = true; $("#umbtn")?.setAttribute("aria-expanded", "false"); } });
  um.addEventListener("click", (e) => { if (e.target.closest("a")) um.hidden = true; });
  bindSidebar();
  bindGlobalSearch();
  refreshContpaqi();
  api("/api/dashboard").then(refreshSidebar).catch(() => {});
}

// Estado del intercambio con CONTPAQi en el pie (solo para perfiles que lo usan)
async function refreshContpaqi() {
  const el = $("#sbcq"); if (!el) return;
  try {
    const [pend, log] = await Promise.all([api("/api/contpaqi/pending"), api("/api/contpaqi/log")]);
    const last = log[0], n = pend.pending || 0;
    el.className = `sb-item ${n ? "cq-warn" : "cq-ok"}`;
    el.title = last ? `Último intercambio: ${dt(last.created_at)}` : "Sin intercambios registrados";
    el.innerHTML = `${icon("sync")}<span><b>CONTPAQi:</b> ${n ? `${num(n)} movimiento${n === 1 ? "" : "s"} por exportar` : "al día"}${last ? ` · último ${esc(d10(last.created_at))}` : ""}</span>`;
  } catch { el.remove(); }
}

// Búsqueda general del encabezado: materiales, herramientas, órdenes de compra, solicitudes, proveedores y ubicaciones
const GS_ICON = { materiales: "box", herramientas: "tool", compras: "cart", solicitudes: "req", proveedores: "truck", ubicaciones: "pin" };
function bindGlobalSearch() {
  const input = $("#gq"), res = $("#gres"); let tm, seq = 0;
  const close = () => { res.hidden = true; };
  const items = () => $$("a", res);
  const run = async () => {
    const q = input.value.trim(), my = ++seq;
    if (q.length < 2) { res.innerHTML = q ? `<div class="gs-empty">Escribe al menos 2 letras.</div>` : ""; res.hidden = !q; return; }
    res.hidden = false; res.innerHTML = `<div class="gs-empty">Buscando…</div>`;
    let d; try { d = await api("/api/search?" + new URLSearchParams({ q })); } catch (e) { if (my === seq) res.innerHTML = `<div class="gs-empty">${esc(e.message)}</div>`; return; }
    if (my !== seq) return;
    res.innerHTML = d.groups.length ? d.groups.map((g) => `<div class="gs-g"><div class="gs-h">${icon(GS_ICON[g.key] || "search")}${esc(g.label)}</div>${g.items.map((x) =>
      `<a href="${esc(x.link)}"><b>${esc(x.title)}</b>${x.sub ? `<small>${esc(x.sub)}</small>` : ""}</a>`).join("")}</div>`).join("")
      : `<div class="gs-empty">Sin resultados para «${esc(q)}».</div>`;
    items()[0]?.classList.add("sel");
  };
  input.addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(run, 220); });
  input.addEventListener("focus", () => { if (input.value.trim()) { res.hidden = false; if (!res.innerHTML) run(); } });
  input.addEventListener("keydown", (e) => {
    const list = items(), i = list.findIndex((a) => a.classList.contains("sel"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); if (!list.length) return;
      const n = e.key === "ArrowDown" ? (i + 1) % list.length : (i - 1 + list.length) % list.length;
      list.forEach((a) => a.classList.remove("sel")); list[n].classList.add("sel"); list[n].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault(); const a = list[i] || list[0];
      if (a) location.hash = a.getAttribute("href"); else if (input.value.trim()) location.hash = `#/catalogo?q=${encodeURIComponent(input.value.trim())}`;
      close(); input.value = ""; res.innerHTML = ""; input.blur(); document.body.classList.remove("gs-on");
    } else if (e.key === "Escape") { close(); input.blur(); }
  });
  res.addEventListener("click", (e) => { if (e.target.closest("a")) { close(); input.value = ""; res.innerHTML = ""; input.blur(); document.body.classList.remove("gs-on"); } });
  document.addEventListener("click", (e) => { if (!e.target.closest(".gsearch") && !e.target.closest("#gsbtn")) { close(); document.body.classList.remove("gs-on"); } });
  document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && $("#gq")) { e.preventDefault(); document.body.classList.add("gs-on"); $("#gq").focus(); $("#gq").select(); } });
  $("#gsbtn").onclick = () => { document.body.classList.toggle("gs-on"); if (document.body.classList.contains("gs-on")) input.focus(); };
}

async function refreshUnread() {
  try { const n = await api("/api/notifications"); S.unread = n.unread; const d = $("#unread"); if (d) { d.hidden = !n.unread; d.textContent = n.unread > 99 ? "99+" : n.unread; } } catch {}
}
async function openNotifications() {
  const old = $(".panel"); if (old) { old.remove(); return; }
  const n = await api("/api/notifications");
  const p = document.createElement("aside");
  p.className = "panel"; p.setAttribute("aria-label", "Notificaciones");
  p.innerHTML = `<header><h2>Notificaciones</h2><button class="btn sm ghost" id="allread" style="margin-left:auto">Marcar todo como leído</button><button class="icon-btn" id="pc" aria-label="Cerrar">${icon("x")}</button></header>
    <div class="list">${n.items.length ? n.items.map((x) => `<a class="notif ${x.read ? "" : "unread"} ${x.kind}" href="${esc(x.link || "#/inicio")}" data-id="${x.id}"><b>${esc(x.title)}</b><p>${esc(x.body)}</p><time>${dt(x.created_at)}</time></a>`).join("") : emptyState("Sin notificaciones")}</div>`;
  document.body.appendChild(p);
  $("#pc", p).onclick = () => p.remove();
  $("#allread", p).onclick = async () => { await post("/api/notifications/read"); p.remove(); refreshUnread(); };
  $$(".notif", p).forEach((a) => (a.onclick = async () => { await post("/api/notifications/read", { ids: [+a.dataset.id] }); p.remove(); refreshUnread(); }));
}

// ---------------------------------------------------------------- router
const routes = [];
const route = (re, fn) => routes.push([re, fn]);
async function router() {
  if (!S.me) return;
  const [path, query] = (location.hash.slice(1) || "/inicio").split("?");
  const params = Object.fromEntries(new URLSearchParams(query || ""));
  if (S.me.must_change && path !== "/perfil") { location.hash = "#/perfil"; return; }
  S.timers.forEach(clearInterval); S.timers = [];
  const onHome = path === "/inicio";
  document.body.classList.toggle("on-home", onHome);
  markNav(); closeSidebar();
  const main = $("#main");
  main.innerHTML = loading();
  const blocked = ROUTE_MOD.find(([re]) => re.test(path));
  if (blocked && !can.perm(blocked[1])) { main.innerHTML = `<div class="alert warn">No tienes acceso a este módulo. Si lo necesitas, pídelo al administrador.</div>`; return; }
  for (const [re, fn] of routes) {
    const m = path.match(re);
    if (m) {
      try { await fn(main, m.slice(1), params); }
      catch (e) { if (e.message !== "Sesión terminada") main.innerHTML = `<div class="alert bad">${esc(e.message)}</div>`; }
      main.focus({ preventScroll: true });
      return;
    }
  }
  main.innerHTML = `<div class="alert warn">La página no existe.</div>`;
}
window.addEventListener("hashchange", router);
const head = (title, sub = "", actions = "", crumbs = "") =>
  `${crumbs ? `<div class="crumbs">${crumbs}</div>` : ""}<div class="page-head"><div><h1>${esc(title)}</h1>${sub ? `<p>${sub}</p>` : ""}</div><div class="actions">${actions}</div></div>`;
const tabs = (list, active) => `<nav class="tabs" aria-label="Secciones">${list.map(([h, t]) => `<a href="${h}" class="${h === active ? "active" : ""}" ${h === active ? 'aria-current="page"' : ""}>${esc(t)}</a>`).join("")}</nav>`;

// ================================================================ INICIO
function metricCard(m) {
  const has = m.value !== null && m.value !== undefined;
  let state = "";
  if (has && m.target !== null && m.target !== undefined) state = (m.lower_better ? m.value <= m.target : m.value >= m.target) ? "ok" : "bad";
  const u = m.unit === "%" ? "%" : m.unit ? " " + m.unit : "";
  return `<div class="card kpi metric ${state}"><span class="label">${esc(m.label)}</span>
    <span class="value">${has ? num(m.value) + u : "—"}</span>
    <span class="target"><span>Meta: <b>${m.target ?? "sin definir"}${m.target != null ? u : ""}</b></span><span>Línea base: <b>${m.baseline ?? "sin definir"}${m.baseline != null ? u : ""}</b></span></span>
    <span class="sub">${esc(m.detail)}</span>${state ? `<span class="sr-only">${state === "ok" ? "Cumple la meta" : "No cumple la meta"}</span>` : ""}</div>`;
}
// Menú principal: botones grandes con ícono, como la pantalla de inicio de una app de escritorio.
// Secciones del inicio: mismas tarjetas de menuTiles, agrupadas por área de trabajo.
const HOME_SECTIONS = [
  ["Tablero y métricas clave", "chart", ["#/tablero", "#/reportes"]],
  ["Gestión de almacén", "wh", ["#/catalogo", "#/solicitudes", "#/almacen", "#/herramientas", "#/conteos"]],
  ["Gestión de compras", "cart", ["#/compras", "#/compras/proveedores"]],
  ["Gestión financiera y presupuestal", "dollar", ["#/gastos", "#/presupuesto", "#/contabilidad"]],
  ["Gestión de proyectos", "folder", ["#/proyectos"]],
  ["Administración del sistema", "gear", ["#/contpaqi", "#/admin", "#/perfil"]]];
// Íconos de los indicadores (blancos sobre círculo)
const KPI_ART = {
  box: '<path d="M32 12 50 21v22L32 52 14 43V21z" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/><path d="M14 21l18 9 18-9M32 30v22" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/>',
  coins: '<ellipse cx="32" cy="20" rx="14" ry="5.5" fill="none" stroke="#fff" stroke-width="3.5"/><path d="M18 20v8c0 3 6.3 5.5 14 5.5S46 31 46 28v-8M18 28v8c0 3 6.3 5.5 14 5.5S46 39 46 36v-8M18 36v8c0 3 6.3 5.5 14 5.5S46 47 46 44v-8" fill="none" stroke="#fff" stroke-width="3.5"/>',
  warn: '<path d="M32 13 52 48H12z" fill="#fff"/><path d="M32 26v11" stroke="currentColor" stroke-width="4.5" stroke-linecap="round"/><circle cx="32" cy="43" r="2.6" fill="currentColor"/>',
  empty: '<path d="M32 12 50 21v22L32 52 14 43V21z" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/><path d="M14 21l18 9 18-9M32 30v22" fill="none" stroke="#fff" stroke-width="3.5"/><path d="M38 34l8 8M46 34l-8 8" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>' };
function sparkline(series, tone) {
  const pts = (series || []).map((v, i) => [i, v]).filter(([, v]) => v !== null && v !== undefined);
  const W = 150, H = 46;
  if (pts.length < 2) return `<svg class="spark none" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="M2 ${H - 8}H${W - 2}" stroke-dasharray="4 5"/></svg>`;
  const n = series.length - 1, vals = pts.map(([, v]) => v), lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
  const xy = pts.map(([i, v]) => [2 + (i / n) * (W - 4), hi === lo ? H / 2 : 6 + (1 - (v - lo) / span) * (H - 14)]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  const id = "sg" + Math.random().toString(36).slice(2, 8);
  return `<svg class="spark ${tone}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity=".28"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <path d="${line}L${xy[xy.length - 1][0].toFixed(1)} ${H}L${xy[0][0].toFixed(1)} ${H}Z" fill="url(#${id})" stroke="none"/><path d="${line}" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}
// Variación contra el primer día con historial (mínimo 7 días atrás). Sin historial suficiente no se muestra porcentaje.
function kpiDelta(series, cur, betterUp) {
  const s = series || [], i = s.findIndex((v) => v !== null && v !== undefined);
  if (i < 0 || s.length - 1 - i < 7) return `<span class="kd none">Sin historial previo</span>`;
  const base = s[i], days = s.length - 1 - i;
  if (!base) return cur ? `<span class="kd flat">Nuevo · ${days} días</span>` : `<span class="kd flat">Sin cambio</span>`;
  const pct = ((cur - base) / Math.abs(base)) * 100;
  if (Math.abs(pct) < 0.05) return `<span class="kd flat" title="Comparado con hace ${days} días">Sin cambio</span>`;
  const good = pct > 0 === betterUp;
  return `<span class="kd ${good ? "up" : "down"}" title="Comparado con hace ${days} días">${pct > 0 ? "↑" : "↓"} ${pct > 0 ? "+" : ""}${nf.format(Math.round(pct * 10) / 10)}%</span>`;
}
route(/^\/inicio$/, async (main) => {
  const [d, t] = await Promise.all([api("/api/dashboard").catch(() => ({})), api("/api/dashboard/trend").catch(() => ({}))]);
  refreshSidebar(d);
  const ss = d.stock_summary || { materials: 0, out_of_stock: 0, at_min: 0 };
  const sub = (a, b) => (a || []).map((v, i) => (v === null || v === undefined ? null : v - ((b || [])[i] || 0)));
  const cards = [
    { label: "Total de productos", value: num(ss.materials), raw: ss.materials, art: "box", tone: "vino", series: t.products, up: true, link: "#/catalogo" },
    d.inventory_value !== undefined
      ? { label: "Valor del inventario", value: money(d.inventory_value).replace(/\.\d\d$/, ""), raw: d.inventory_value, art: "coins", tone: "vino", series: t.value, up: true, link: can.cost() ? "#/contabilidad" : "#/catalogo" }
      : { label: "Productos con existencia", value: num(ss.materials - ss.out_of_stock), raw: ss.materials - ss.out_of_stock, art: "coins", tone: "vino", series: sub(t.products, t.out), up: true, link: "#/catalogo" },
    { label: "Stock bajo", value: num(ss.at_min), raw: ss.at_min, art: "warn", tone: ss.at_min ? "warn" : "vino", series: t.low, up: false, link: "#/catalogo?status=minimo" },
    { label: "Agotados", value: num(ss.out_of_stock), raw: ss.out_of_stock, art: "empty", tone: ss.out_of_stock ? "bad" : "vino", series: t.out, up: false, link: "#/catalogo?status=agotado" }];
  const tiles = menuTiles(d);
  let k = 0, i = 0;
  const secs = HOME_SECTIONS.map(([title, ic, hs]) => [title, ic, hs.map((h) => tiles.find((x) => x[0] === h)).filter(Boolean)]);
  const used = new Set(HOME_SECTIONS.flatMap(([, , hs]) => hs)), rest = tiles.filter((x) => !used.has(x[0]));
  if (rest.length) secs[secs.length - 1][2].push(...rest);
  const tile = ([h, a, tt, color, desc, n]) => `<a class="tile" href="${h}" style="--c:${color};--i:${i++}"><span class="tile-ic">${art(a)}</span><span class="tile-t">${esc(tt)}</span><span class="tile-d">${esc(desc)}</span>${n ? `<span class="tile-n" aria-label="${n} pendientes">${n > 99 ? "99+" : n}</span>` : ""}</a>`;
  const section = (sx) => { if (!sx || !sx[2].length) return ""; k += 1; const [title, ic, ts] = sx;
    return `<section class="hsec" style="--n:${ts.length}" aria-labelledby="hs${k}"><h2 class="hsec-h" id="hs${k}">${icon(ic)}<span>${String(k).padStart(2, "0")}. ${esc(title)}</span></h2><div class="hsec-b">${ts.map(tile).join("")}</div></section>`; };
  const row = (a, b) => { const html = section(secs[a]) + section(secs[b]); return html ? `<div class="hrow">${html}</div>` : ""; };
  const r1 = row(0, 1), r2 = row(2, 3), r3 = row(4, 5);
  const whLink = tiles.some((x) => x[0] === "#/almacen") ? "#/almacen" : "#/catalogo";
  main.innerHTML = `<h1 class="sr-only">Inicio</h1>
    <div class="kpis">${cards.map((c) => `<a class="kpi2 ${c.tone}" href="${c.link}"><span class="kpi2-ic"><svg viewBox="0 0 64 64" aria-hidden="true">${KPI_ART[c.art]}</svg></span>
      <span class="kpi2-v">${c.value}</span><span class="kpi2-l">${esc(c.label)}</span>${kpiDelta(c.series, c.raw, c.up)}${sparkline(c.series, c.tone)}</a>`).join("")}</div>
    ${r1}<div class="hbottom"><div class="hleft">${r2}${r3}</div>
      <aside class="promo" aria-label="Gestión de almacén"><div class="promo-in"><span class="promo-bar"></span><h2>Control total<br>en un solo lugar</h2>
        <p>Gestiona tu inventario de forma más eficiente y organizada.</p><a class="promo-btn" href="${whLink}">Explorar módulo ${icon("arrow")}</a></div></aside></div>`;
});

route(/^\/tablero$/, async (main) => {
  const d = await api("/api/dashboard");
  const r = S.me.role;
  let h = head(`Hola, ${S.me.name.split(" ")[0]}`, `${S.me.role_label}${S.me.department ? " · " + esc(S.me.department) : ""}`,
    `<a class="btn primary" href="#/solicitudes/nueva">${icon("plus")}Solicitar material</a>`);
  if (d.metrics) {
    h += `<h2 style="font-size:16px;margin:4px 0 10px">Métricas de éxito</h2><div class="grid g3">${d.metrics.map(metricCard).join("")}</div>`;
  }
  const k = [];
  if (d.inventory_value !== undefined) k.push(`<a class="card kpi" href="#/contabilidad"><span class="label">Valor del inventario</span><span class="value">${money(d.inventory_value)}</span><span class="sub">Costo promedio ponderado</span></a>`);
  k.push(`<a class="card kpi" href="#/catalogo"><span class="label">Materiales en catálogo</span><span class="value">${num(d.stock_summary.materials)}</span></a>`);
  k.push(`<a class="card kpi" href="#/catalogo?status=agotado"><span class="label">Agotados</span><span class="value" style="color:var(--bad)">${num(d.stock_summary.out_of_stock)}</span></a>`);
  k.push(`<a class="card kpi" href="#/catalogo?status=minimo"><span class="label">En mínimo</span><span class="value" style="color:var(--warn)">${num(d.stock_summary.at_min)}</span></a>`);
  h += `<div class="grid g4 mt">${k.join("")}</div>`;
  const tasks = [];
  if (d.head_pending !== undefined) tasks.push(["#/solicitudes?tab=jefe", can.perm("autorizar_solicitudes") ? "Solicitudes de material por autorizar" : "Solicitudes de tu área por autorizar", d.head_pending]);
  if (d.warehouse) {
    tasks.push(["#/solicitudes?tab=almacen", "Por autorizar salida", d.warehouse.to_authorize], ["#/solicitudes?tab=almacen", "Por preparar", d.warehouse.to_prepare],
      ["#/solicitudes?tab=almacen", "Listas para entregar", d.warehouse.to_deliver], ["#/almacen/pendientes", "Compras sin cargar al inventario", d.warehouse.pending_loads],
      ["#/almacen/devoluciones", "Devoluciones por recibir", d.warehouse.returns]);
  }
  if (d.expenses_pending !== undefined) tasks.push(["#/gastos?status=pendiente_autorizacion", "Gastos por autorizar", d.expenses_pending]);
  if (d.pending_locate !== undefined) tasks.push(["#/almacen/ubicaciones", "Materiales con existencia sin ubicar", d.pending_locate]);
  if (d.damaged_pending) tasks.push(["#/almacen/devoluciones", "Material dañado por resolver", d.damaged_pending]);
  if (d.purchases) tasks.push(["#/compras", "Órdenes abiertas", d.purchases.open], ["#/compras?status=pendientes", "Órdenes con fecha vencida", d.purchases.late], ["#/compras/reabasto", "Materiales por reabastecer", d.purchases.reorder]);
  const mine = d.my_requests || {};
  const active = ["pendiente_jefe", "pendiente_almacen", "autorizada", "en_preparacion"].reduce((a, s) => a + (mine[s] || 0), 0);
  tasks.push(["#/solicitudes", "Mis solicitudes en proceso", active], ["#/solicitudes", "Entregadas por confirmar", mine.entregada || 0]);
  h += `<div class="grid g2 mt"><div class="card"><h2>Pendientes</h2>${table([{ label: "Tarea", html: (t) => `<a href="${t[0]}">${esc(t[1])}</a>` }, { label: "Cantidad", num: true, html: (t) => `<b style="color:${t[2] ? "var(--vino)" : "inherit"}">${t[2]}</b>` }], tasks)}</div>`;
  if (d.value_by_category) h += `<div class="card"><h2>Valor por categoría</h2>${bars(d.value_by_category)}</div></div>`;
  else h += `<div class="card"><h2>Consulta rápida de existencias</h2><div id="quick"></div><div id="quickres" class="mt"></div></div></div>`;
  if (d.alerts?.length) h = h.replace(`<div class="grid g4 mt">`, `<div class="card mt"><h2>Alertas</h2><div class="alert-list">${d.alerts.map((a) => `<a class="alert ${a.kind}" href="${a.link}">${esc(a.text)}</a>`).join("")}</div></div><div class="grid g4 mt">`);
  const extra = [];
  if (d.tools) { const T = d.tools.status || {};
    extra.push(`<div class="card"><h2>Herramientas</h2><dl class="detail-list"><dt>Disponibles</dt><dd>${num(T.disponible || 0)}</dd><dt>Prestadas o en resguardo</dt><dd>${num((T.prestada || 0) + (T.bajo_resguardo || 0))}</dd>
      <dt>Préstamos vencidos</dt><dd><b style="color:${d.tools.overdue ? "var(--bad)" : "inherit"}">${num(d.tools.overdue)}</b></dd><dt>En mantenimiento / dañadas</dt><dd>${num((T.en_mantenimiento || 0) + (T.danada || 0))}</dd><dt>Extraviadas</dt><dd>${num(T.extraviada || 0)}</dd></dl>
      <a class="btn sm mt" href="#/herramientas">Ver herramientas</a></div>`); }
  if (d.budget_watch) extra.push(`<div class="card"><h2>Proyectos a vigilar</h2>${d.budget_watch.length ? table([{ label: "Proyecto", html: (x) => `<a href="#/presupuesto?project_id=${x.project_id}">${esc(x.code + " · " + x.name)}</a>` },
    { label: "% ejercido", num: true, get: (x) => pct(x.pct) }, { label: "", html: (x) => semBadge(x.over_lines && x.light !== "rojo" ? "rojo" : x.light) }], d.budget_watch) : emptyState("Ningún proyecto en naranja o rojo.")}</div>`);
  if (extra.length) h += `<div class="grid g2 mt">${extra.join("")}</div>`;
  if (d.recent_movements?.length) h += `<div class="card mt"><h2>Movimientos recientes</h2>${table([{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Tipo", html: (x) => movBadge(x.type) },
    { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` }, { label: "Empleado", key: "employee_name", cls: "hide-sm" }, { label: "Ubicación", key: "location_code", cls: "hide-sm" }], d.recent_movements)}
    ${canWh() ? `<a class="btn sm mt" href="#/almacen/movimientos">Ver todos</a>` : ""}</div>`;
  if (d.consumption_by_month) h += `<div class="card mt"><h2>Consumo mensual (salidas valorizadas, últimos 6 meses)</h2>${columns(d.consumption_by_month, { fmt: (v) => "$" + nf.format(Math.round((v || 0) / 1000)) + "k" })}</div>`;
  main.innerHTML = h;
  if ($("#quick")) materialPicker($("#quick"), { onPick: (m) => ($("#quickres").innerHTML = `<dl class="detail-list"><dt>Existencia</dt><dd><b>${num(m.stock)} ${esc(m.unit)}</b> ${stockBadge(m)}</dd><dt>Ubicación</dt><dd>${esc(m.location || "—")}</dd></dl><a class="btn sm mt" href="#/solicitudes/nueva?material=${m.id}">Solicitar</a>`) });
});

// ================================================================ CATÁLOGO
route(/^\/catalogo$/, async (main, _m, p) => {
  if (p.code) {
    try { const m = await api(`/api/materials/by-code/${encodeURIComponent(p.code)}`); location.hash = `#/catalogo/${m.id}`; return; }
    catch (e) { toast(e.message, "bad"); p.q = p.code; }
  }
  const C = S.meta.catalog || {}, locs = S.meta.locations || [];
  const uniq = (a) => [...new Set(a)];
  const sel = (id, label, list, val, blank = "Todos") => `<div class="field"><label for="${id}">${label}</label><select id="${id}"><option value="">${blank}</option>${list.map((o) => `<option value="${esc(o[0])}" ${String(o[0]) === String(val ?? "") ? "selected" : ""}>${esc(o[1])}</option>`).join("")}</select></div>`;
  const txt = (id, label, val, ph = "") => `<div class="field"><label for="${id}">${label}</label><input id="${id}" type="search" value="${esc(val || "")}" placeholder="${esc(ph)}"></div>`;
  const names = (k) => (C[k] || []).map((x) => [x.name, x.name]);
  const F = ["q", "code", "part_number", "description", "brand", "category", "unit", "product_type", "condition", "status", "inventoriable", "pending", "rack", "section", "box", "location"];
  main.innerHTML = head("Materiales", "Existencias, ubicación física y fotografía de cada material. Se actualiza cada 30 segundos.",
    `${"BarcodeDetector" in window ? `<button class="btn" id="scan">${icon("scan")}Escanear</button>` : ""}
     <button class="btn" id="lbl" disabled>${icon("print")}Etiquetas QR</button>
     <button class="btn" id="xls">${icon("xls")}Exportar Excel</button>${can.perm("admin_materiales") ? `<button class="btn primary" id="new">${icon("plus")}Nuevo material</button>` : ""}`) +
    `<form class="card" id="mfil" novalidate><div class="grid g4">
      ${txt("q", "Buscar en todo", p.q, "Código, descripción, marca, no. parte")}${txt("code", "Código interno", p.code)}${txt("part_number", "Número de parte", p.part_number)}${txt("description", "Descripción", p.description)}
      <div class="field"><label for="brand">Marca</label><input id="brand" list="brands" type="search" value="${esc(p.brand || "")}"><datalist id="brands">${(C.marcas || []).map((x) => `<option value="${esc(x.name)}">`).join("")}</datalist></div>
      ${sel("category", "Categoría", S.meta.categories.map((c) => [c.id, c.name]), p.category, "Todas")}${sel("unit", "Unidad de medida", names("unidades"), p.unit, "Todas")}${sel("product_type", "Tipo de producto", names("tipos_producto"), p.product_type)}
      ${sel("condition", "Estado físico", names("estados_fisicos"), p.condition)}${sel("status", "Estatus de disponibilidad", [...Object.entries(AV).map(([k, v]) => [k, v[0]]), ["minimo", "En mínimo o por debajo"], ["sin_ubicar", "Con existencia sin ubicar"]], p.status)}
      ${sel("inventoriable", "Control de existencias", [["1", "Inventariables"], ["0", "No inventariables"]], p.inventoriable)}
      ${sel("pending", "Datos provisionales", [["1", "Pendientes de validación"], ["existencia", "Existencia por validar"], ["costo", "Costo por validar"], ["ubicacion", "Ubicación por validar"], ["codigo", "Código CONTPAQi por validar"]], p.pending)}
      ${sel("rack", "Rack", uniq(locs.map((l) => l.rack)).map((v) => [v, "Rack " + v]), p.rack)}${sel("section", "Sección", uniq(locs.map((l) => l.section)).map((v) => [v, v]), p.section, "Todas")}
      ${sel("box", "Número de caja", uniq(locs.map((l) => l.box)).sort((a, b) => a - b).map((v) => [v, v]), p.box, "Todas")}${txt("location", "Código de ubicación", p.location, "R3-A2")}
      </div><div class="row mt"><a class="btn ghost" href="#/catalogo">Limpiar filtros</a><b id="cnt" aria-live="polite"></b></div></form><div id="tbl">${loading()}</div>`;
  const f = () => Object.fromEntries(F.map((k) => [k, ($("#" + k).value || "").trim()]));
  let data = [], picked = new Set();
  const load = async () => {
    const cur = f();
    history.replaceState(null, "", "#/catalogo" + qs(cur));
    data = await api("/api/materials" + qs(cur));
    const cols = [{ label: "", html: (m) => `<input type="checkbox" data-pick="${m.id}" ${picked.has(m.id) ? "checked" : ""} aria-label="Seleccionar ${esc(m.code)} para etiqueta">` },
      { label: "Foto", html: (m) => (m.main_photo ? `<img class="thumb" src="/fotos/${esc(m.main_photo)}" alt="" loading="lazy">` : `<span class="thumb none" title="Sin imagen">—</span>`), cls: "hide-sm" },
      { label: "Código", key: "code", cls: "nowrap" }, { label: "No. parte", get: (m) => m.part_number || "—", cls: "hide-sm" }, { label: "Marca", get: (m) => m.brand || "—", cls: "hide-sm" },
      { label: "Descripción", key: "description" }, { label: "Categoría", get: (m) => m.category || "—", cls: "hide-sm" }, { label: "Unidad", key: "unit", cls: "hide-sm" },
      { label: "Existencia", num: true, html: (m) => `<b>${num(m.stock)}</b>` }, { label: "Reservada", num: true, get: (m) => num(m.reserved), cls: "hide-sm" },
      { label: "Disponible", num: true, html: (m) => `<b>${num(m.available)}</b>` }, { label: "Mín.", num: true, get: (m) => num(m.min_stock), cls: "hide-sm" }, { label: "Máx.", num: true, get: (m) => num(m.max_stock), cls: "hide-sm" },
      { label: "Ubicación (rack-sección-caja)", html: (m) => `${m.locations_txt ? esc(m.locations_txt) : ""}${m.pending_location > 0 ? ` <span class="badge warn" title="Existencia sin rack asignado">Sin ubicar: ${num(m.pending_location)}</span>` : ""}${!m.locations_txt && !(m.pending_location > 0) ? "—" : ""}` },
      { label: "Estado", get: (m) => m.condition || "—", cls: "hide-sm" }, { label: "Estatus", html: (m) => avBadge(m) + pendBadge(m.pending) }];
    if (can.cost()) cols.push({ label: "Costo prom.", num: true, get: (m) => money(m.avg_cost), cls: "hide-sm" }, { label: "Valor", num: true, get: (m) => money(m.value), cls: "hide-sm" });
    $("#tbl").innerHTML = table(cols, data, { onRow: true, empty: "No hay materiales con esos filtros." });
    $("#cnt").textContent = `${num(data.length)} registro(s) encontrado(s)`;
    bindRows($("#tbl"), data, (m) => (location.hash = `#/catalogo/${m.id}`));
    $$("[data-pick]").forEach((c) => (c.onchange = () => { c.checked ? picked.add(+c.dataset.pick) : picked.delete(+c.dataset.pick); $("#lbl").disabled = !picked.size; $("#lbl").lastChild.textContent = picked.size ? `Etiquetas QR (${picked.size})` : "Etiquetas QR"; }));
  };
  let t;
  $("#mfil").addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 300); });
  $("#mfil").onsubmit = (e) => { e.preventDefault(); load(); };
  $("#xls").onclick = () => download("/api/export/existencias" + qs(f()));
  $("#lbl").onclick = () => window.open("/api/labels/materials?ids=" + [...picked].join(","), "_blank", "noopener");
  if ($("#new")) $("#new").onclick = () => materialForm();
  if ($("#scan")) $("#scan").onclick = scanCode;
  await load();
  S.timers.push(setInterval(() => { if (!document.hidden && !$(".overlay") && !$("#mfil").contains(document.activeElement)) load().catch(() => {}); }, 30000));
});

async function materialForm(m = {}) {
  const C = S.meta.catalog || {};
  const list = (k, cur) => { const n = (C[k] || []).map((x) => x.name); return cur && !n.includes(cur) ? [cur, ...n] : n; };
  const sel = (id, k, cur, blank) => `<select id="${id}">${blank ? `<option value="">${blank}</option>` : ""}${list(k, cur).map((v) => `<option ${v === cur ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
  const res = await modal({ title: m.id ? `Editar ${m.code}` : "Nuevo material", wide: true, body: `<form class="form-grid" id="mf" novalidate>
    <div class="field"><label for="m_code">Código interno *</label><input id="m_code" type="text" value="${esc(m.code || "")}" required></div>
    <div class="field"><label for="m_pn">Número de parte</label><input id="m_pn" type="text" value="${esc(m.part_number || "")}"></div>
    <div class="field full"><label for="m_desc">Nombre o descripción *</label><input id="m_desc" type="text" value="${esc(m.description || "")}" required></div>
    <div class="field"><label for="m_brand">Marca</label><input id="m_brand" list="m_brands" type="text" value="${esc(m.brand || "")}"><datalist id="m_brands">${list("marcas").map((v) => `<option value="${esc(v)}">`).join("")}</datalist></div>
    <div class="field"><label for="m_unit">Unidad de medida *</label>${sel("m_unit", "unidades", m.unit || "PZA")}</div>
    <div class="field"><label for="m_cat">Categoría</label><select id="m_cat">${opts(S.meta.categories, m.category_id, { blank: "Sin categoría" })}</select></div>
    <div class="field"><label for="m_type">Tipo de producto</label>${sel("m_type", "tipos_producto", m.product_type, "Sin tipo")}</div>
    <div class="field"><label for="m_cond">Estado físico</label>${sel("m_cond", "estados_fisicos", m.condition, "Sin especificar")}</div>
    <div class="field"><label for="m_min">Inventario mínimo</label><input id="m_min" type="number" min="0" step="any" value="${m.min_stock ?? 0}"></div>
    <div class="field"><label for="m_max">Inventario máximo</label><input id="m_max" type="number" min="0" step="any" value="${m.max_stock ?? 0}"></div>
    <div class="field full"><label for="m_specs">Especificaciones técnicas</label><textarea id="m_specs" rows="3">${esc(m.specs || "")}</textarea></div>
    <div class="field full"><label for="m_notes">Observaciones</label><textarea id="m_notes" rows="2">${esc(m.notes || "")}</textarea></div>
    <div class="field full"><label for="m_loc">Ubicación anterior (texto de referencia)</label><input id="m_loc" type="text" value="${esc(m.location || "")}"><span class="hint">Solo referencia. Las existencias por rack, sección y caja se asignan con «Ubicar / transferir».</span></div>
    <label class="check full"><input id="m_reu" type="checkbox" ${m.reusable ? "checked" : ""}> Es herramienta o material reutilizable (se devuelve al almacén)</label>
    <label class="check full"><input id="m_inv" type="checkbox" ${m.inventoriable === 0 ? "" : "checked"}> Inventariable (lleva existencias y ubicación en almacén). Desmárcalo para servicios o gastos.</label>
    <p class="muted small full">La existencia no se edita aquí: cambia solo con entradas, salidas, devoluciones y ajustes autorizados.</p></form>`,
    actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: async (ov) => {
      const v = (id) => $(id, ov).value;
      const b = { code: v("#m_code"), part_number: v("#m_pn"), description: v("#m_desc"), brand: v("#m_brand"), unit: v("#m_unit"), category_id: v("#m_cat") || null,
        product_type: v("#m_type"), condition: v("#m_cond"), min_stock: v("#m_min"), max_stock: v("#m_max"), specs: v("#m_specs"), notes: v("#m_notes"), location: v("#m_loc"), reusable: $("#m_reu", ov).checked, inventoriable: $("#m_inv", ov).checked };
      return m.id ? put(`/api/materials/${m.id}`, b) : post("/api/materials", b);
    } }] });
  if (res) { toast("Material guardado.", "ok"); location.hash = `#/catalogo/${res.id}`; router(); }
}

// Ubicar existencia pendiente o mover material entre ubicaciones (la existencia total no cambia)
async function transferModal(m) {
  const token = formToken();
  const from = [...(m.pending_location > 0 ? [{ id: "", code: "Pendiente de ubicar", qty: m.pending_location }] : []), ...m.stock_by_location.map((x) => ({ id: x.location_id, code: x.code, qty: x.qty }))];
  if (!from.length) { toast("Este material no tiene existencia para mover.", "bad"); return; }
  let dst, emp;
  const res = await modal({ title: `Ubicar / transferir · ${m.code}`, wide: true, body: `<p class="muted small">${esc(m.description)} · Existencia total ${num(m.stock)} ${esc(m.unit)}. La transferencia no cambia el total.</p>
    <div class="form-grid"><div class="field"><label for="t_from">Origen *</label><select id="t_from">${from.map((x) => `<option value="${x.id}">${esc(x.code)} · hay ${num(x.qty)} ${esc(m.unit)}</option>`).join("")}</select></div>
    <div class="field"><label for="t_qty">Cantidad *</label><input id="t_qty" type="number" min="0" step="any" value="${from[0].qty}"></div></div>
    <h3 class="mt">Destino *</h3><div id="t_dst"></div>
    <div class="form-grid mt"><div class="field"><label>Empleado responsable</label><div id="t_emp"></div></div><div class="field"><label for="t_notes">Observaciones</label><input id="t_notes" type="text"></div></div>
    <div class="alert info mt" id="t_prev" aria-live="polite"></div>`,
    onOpen: (ov) => {
      const prev = () => {
        const o = from.find((x) => String(x.id) === $("#t_from", ov).value), q = +$("#t_qty", ov).value || 0, d = dst.value;
        const dHas = d ? (m.stock_by_location.find((x) => x.location_id === d.id)?.qty || 0) : 0;
        $("#t_prev", ov).innerHTML = `<b>Vista previa:</b> ${esc(o.code)} ${num(o.qty)} → <b>${num(o.qty - q)}</b> · ${d ? `${esc(d.code)} ${num(dHas)} → <b>${num(dHas + q)}</b>` : "elige destino"} · Total ${num(m.stock)} (sin cambio)${q > o.qty ? ` <span class="badge bad">Excede lo que hay en el origen</span>` : ""}`;
      };
      dst = locationSelects($("#t_dst", ov), { onChange: prev });
      emp = employeePicker($("#t_emp", ov));
      $("#t_from", ov).onchange = () => { $("#t_qty", ov).value = from.find((x) => String(x.id) === $("#t_from", ov).value).qty; prev(); };
      $("#t_qty", ov).oninput = prev; prev();
    },
    actions: [{ label: "Cancelar" }, { label: "Confirmar transferencia", cls: "primary", run: (ov) => {
      if (!dst.value) { toast("Selecciona rack, sección y caja de destino.", "bad"); return false; }
      return post("/api/transfers", { token, material_id: m.id, qty: $("#t_qty", ov).value, from_location_id: $("#t_from", ov).value || null, to_location_id: dst.value.id, staff_id: emp.value, notes: $("#t_notes", ov).value });
    } }] });
  if (res) { toast(`Transferencia ${res.folio} registrada.`, "ok"); router(); }
}

route(/^\/catalogo\/(\d+)$/, async (main, [id], p) => {
  const m = await api(`/api/materials/${id}`);
  const users = S.meta.users || [];
  const main_ = m.photos.find((x) => x.kind === "principal"), others = m.photos.filter((x) => x !== main_);
  const canEdit = can.perm("admin_materiales"), canMove = can.perm("registrar_transferencias");
  const upl = (kind, label, multi) => `<label class="btn sm">${icon("plus")}${label}<input type="file" accept="image/*" ${multi ? "multiple" : ""} data-up="${kind}" class="sr-only"></label>`;
  const row = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
  main.innerHTML = head(`${m.code} · ${m.description}`, `${esc(m.category || "Sin categoría")} · ${esc(m.unit)} ${m.inventoriable === 0 ? '<span class="badge">No inventariable</span>' : avBadge(m)}`,
    `${can.perm("registrar_salidas") ? `<a class="btn primary" href="#/almacen/salida?material=${m.id}">${icon("box")}Registrar salida</a>` : `<a class="btn primary" href="#/solicitudes/nueva?material=${m.id}">${icon("req")}Solicitar</a>`}
     ${can.perm("registrar_entradas") ? `<a class="btn" href="#/almacen/entrada?material=${m.id}">${icon("plus")}Entrada</a>` : ""}${can.perm("registrar_devoluciones") ? `<button class="btn" id="ret">Devolución</button>` : ""}
     ${canMove ? `<button class="btn" id="trf">${icon("wh")}Ubicar / transferir</button>` : ""}${can.perm("registrar_salidas") ? `<a class="btn" href="#/solicitudes/nueva?material=${m.id}">Solicitar</a>` : ""}${canEdit ? `<button class="btn" id="edit">Editar</button>` : ""}`,
    `<a href="#/catalogo">Materiales</a> / ${esc(m.code)}`) +
    (m.pending.length ? `<div class="alert warn" id="pendbox"><b>Datos provisionales, pendientes de validación:</b> ${m.pending.map((k) => esc(PEND[k] || k)).join(", ")}.
      Se capturaron de forma temporal y se sustituyen con los datos reales: el costo con la primera factura, la existencia con el conteo físico y la ubicación al acomodarlo.
      ${canEdit ? `<div class="row mt">${m.pending.map((k) => `<button class="btn sm" data-val="${k}">Validar ${esc((PEND[k] || k).toLowerCase())}</button>`).join("")}</div>` : ""}</div>` : "") +
    `<div class="grid g3">
     <div class="card"><h2>Fotografías de identificación</h2>${main_ ? `<button class="photo-main" data-img="${esc(main_.file)}" aria-label="Ver fotografía principal en grande"><img src="/fotos/${esc(main_.file)}" alt="Fotografía principal de ${esc(m.description)}"></button>` : noPhoto()}
      ${others.length ? `<div class="thumbs">${others.map((x) => `<button class="thumb-btn" data-img="${esc(x.file)}" data-pid="${x.id}" title="${x.kind === "etiqueta" ? "Etiqueta de identificación" : "Fotografía adicional"}"><img src="/fotos/${esc(x.file)}" alt="${x.kind === "etiqueta" ? "Etiqueta de identificación" : "Fotografía adicional"}" loading="lazy">${x.kind === "etiqueta" ? '<span class="badge vino">Etiqueta</span>' : ""}</button>`).join("")}</div>` : ""}
      ${canEdit ? `<div class="row mt">${upl("principal", "Principal")}${upl("adicional", "Adicionales", true)}${upl("etiqueta", "Etiqueta")}</div>` : ""}</div>
     <div class="card"><h2>Datos del material</h2><dl class="detail-list">${row("Código interno", `<b>${esc(m.code)}</b>`)}${row("Número de parte", esc(m.part_number || "—"))}${row("Marca", esc(m.brand || "—"))}
      ${row("Nombre", esc(m.description))}${row("Categoría", esc(m.category || "—"))}${row("Tipo de producto", esc(m.product_type || "—"))}${row("Unidad", esc(m.unit))}${row("Estado físico", esc(m.condition || "—"))}
      ${row("Reutilizable", m.reusable ? "Sí, se devuelve" : "No")}${m.specs ? row("Especificaciones", `<span class="pre">${esc(m.specs)}</span>`) : ""}${m.notes ? row("Observaciones", `<span class="pre">${esc(m.notes)}</span>`) : ""}</dl></div>
     <div class="card"><h2>Existencias</h2><dl class="detail-list">${row("Existencia total", `<b style="font-size:20px">${num(m.stock)} ${esc(m.unit)}</b>`)}${row("Reservada", num(m.reserved))}${row("Disponible", `<b>${num(m.available)}</b>`)}
      ${row("Mínimo / máximo", `${num(m.min_stock)} / ${num(m.max_stock)}`)}${row("En tránsito (OC)", num(m.on_order))}
      ${can.cost() ? row("Costo promedio", money(m.avg_cost)) + row("Último costo", money(m.last_cost)) + row("Valor en almacén", `<b>${money(m.value)}</b>`) : ""}${row("Actualizado", dt(m.updated_at))}</dl></div></div>
    <div class="grid g2 mt"><div class="card"><h2>Ubicaciones físicas</h2>${table([{ label: "Código", html: (x) => `<b>${esc(x.code)}</b>` }, { label: "Rack", key: "rack" }, { label: "Sección", key: "section" }, { label: "Caja", key: "box" }, { label: "Cantidad", num: true, html: (x) => qty(x.qty, m.unit) },
      ...(can.perm("registrar_salidas") ? [{ label: "", html: (x) => `<a class="btn sm" href="#/almacen/salida?material=${m.id}&loc=${x.location_id}">Retirar de aquí</a>` }] : [])], m.stock_by_location, { empty: "Todavía no tiene existencias asignadas a un rack." })}
      ${m.pending_location > 0 ? `<div class="alert warn mt">Pendiente de ubicar: <b>${num(m.pending_location)} ${esc(m.unit)}</b>. ${canMove ? "Asígnalo con «Ubicar / transferir»." : ""}</div>` : ""}
      ${m.location ? `<p class="small muted mt">Ubicación anterior (texto): ${esc(m.location)}</p>` : ""}</div>
     <div class="card"><h2>Código QR</h2><div class="row" style="align-items:flex-start"><img class="qr" src="/api/materials/${m.id}/qr.svg" alt="Código QR de ${esc(m.code)}">
      <div><p class="small muted">Al escanearlo con la cámara del celular abre esta ficha. Apunta a <b>${esc(m.qr_url)}</b>, así que sigue sirviendo aunque el material cambie de rack.</p><button class="btn sm" id="print">${icon("print")}Imprimir etiqueta</button></div></div></div></div>
    ${can.cost() ? `<div class="grid g2 mt"><div class="card"><h2>Historial de precios de compra</h2><div id="ph_hist">${loading()}</div></div><div class="card"><h2>Cotizaciones</h2><div id="quotes">${loading()}</div></div></div>` : ""}
    <div class="card mt"><h2>Historial de movimientos</h2>
      ${S.me.role !== "colaborador" ? `<div class="filters"><div class="field"><label for="he">Usuario</label><select id="he">${opts(users, p.employee_id, { blank: "Todos" })}</select></div>
      <div class="field"><label for="hp">Proyecto</label><select id="hp">${opts(S.meta.projects, p.project_id, { blank: "Todos", label: (x) => `${x.code} · ${x.name}` })}</select></div>
      <div class="field"><label for="ht">Tipo</label><select id="ht"><option value="">Todos</option>${Object.entries(MOV_LABEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></div>
      <button class="btn" id="hx" style="margin-left:auto">${icon("xls")}Exportar</button></div>` : `<p class="muted small">Ves solo los movimientos ligados a tus solicitudes.</p>`}
      <div id="hist">${loading()}</div></div>`;
  const loadHist = async () => {
    const f = S.me.role === "colaborador" ? {} : { employee_id: $("#he").value, project_id: $("#hp").value, type: $("#ht").value };
    const data = await api(`/api/materials/${m.id}/movements` + qs(f));
    const cols = [{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Folio", key: "folio", cls: "nowrap" }, { label: "Tipo", html: (x) => movBadge(x.type) },
      { label: "Cantidad", num: true, get: (x) => num(x.qty) }, { label: "Ubicación", html: (x) => (x.location_code ? `${esc(x.location_code)} <span class="small muted">${num(x.loc_before)}→${num(x.loc_after)}</span>` : '<span class="muted">—</span>') },
      { label: "Existencia después", num: true, get: (x) => num(x.stock_after) }, { label: "Registró", key: "user_name" },
      { label: "Empleado", get: (x) => x.employee_name || "—" }, { label: "Proyecto", get: (x) => x.project_code || "—" },
      { label: "Referencia", html: (x) => x.request_id ? `<a href="#/solicitudes/${x.request_id}">${esc(x.request_folio)}</a>` : esc(x.group_folio || x.reference || x.notes || "") }];
    if (can.cost()) cols.splice(4, 0, { label: "Costo", num: true, get: (x) => money(x.total_cost) });
    $("#hist").innerHTML = table(cols, data, { empty: "Sin movimientos con esos filtros." });
  };
  if (S.me.role !== "colaborador") {
    ["he", "hp", "ht"].forEach((i) => ($("#" + i).onchange = loadHist));
    $("#hx").onclick = () => download("/api/export/movimientos" + qs({ material_id: m.id, employee_id: $("#he").value, project_id: $("#hp").value, type: $("#ht").value }));
  }
  if ($("#edit")) $("#edit").onclick = () => materialForm(m);
  if ($("#trf")) $("#trf").onclick = () => transferModal(m);
  if ($("#ret")) $("#ret").onclick = async () => { if (await returnModal()) router(); };
  $$("[data-img]").forEach((b) => (b.onclick = () => lightbox(`/fotos/${b.dataset.img}`, m.description)));
  $$("[data-up]").forEach((inp) => (inp.onchange = (e) => run(null, async () => {
    const files = [...e.target.files]; if (!files.length) return;
    const fd = new FormData(); fd.append("kind", inp.dataset.up);
    for (const f of files) fd.append("photos", await shrinkImage(f));
    await api(`/api/materials/${m.id}/photos`, { method: "POST", body: fd }); toast("Fotografía guardada.", "ok"); router();
  })));
  $("#print").onclick = () => window.open(`/api/labels/materials?ids=${m.id}`, "_blank", "noopener");
  $$("[data-val]").forEach((b) => (b.onclick = () => run(b, async () => {
    if (!(await confirmBox("Validar dato", `¿Confirmas que ${(PEND[b.dataset.val] || "").toLowerCase()} de ${m.code} ya es el dato real?`, "Validar"))) return;
    await post(`/api/materials/${m.id}/validate`, { fields: [b.dataset.val] }); toast("Dato validado.", "ok"); router();
  })));
  await loadHist();
  if (can.cost()) {
    const [ph, q] = await Promise.all([api(`/api/materials/${m.id}/price-history`), api(`/api/quotes?material_id=${m.id}`)]);
    $("#ph_hist").innerHTML = table([{ label: "Fecha", get: (x) => d10(x.created_at) }, { label: "OC", key: "folio" }, { label: "Proveedor", key: "supplier" }, { label: "Cantidad", num: true, get: (x) => num(x.qty) }, { label: "Precio", num: true, get: (x) => money(x.unit_price) }], ph, { empty: "Sin compras registradas." });
    $("#quotes").innerHTML = table([{ label: "Proveedor", key: "supplier" }, { label: "Precio", num: true, html: (x, i) => money(x.unit_price) }, { label: "Entrega", get: (x) => (x.delivery_days ? x.delivery_days + " días" : "—") }, { label: "Fecha", get: (x) => d10(x.quote_date) }], q, { empty: "Sin cotizaciones." });
  }
});

// ================================================================ SOLICITUDES
route(/^\/solicitudes$/, async (main, _m, p) => {
  const tabList = [["#/solicitudes", "Mis solicitudes"]];
  if (S.me.is_head || can.perm("autorizar_solicitudes")) tabList.push(["#/solicitudes?tab=jefe", "Por autorizar"]);
  if (can.stock()) tabList.push(["#/solicitudes?tab=almacen", "Bandeja de Almacén"]);
  if (can.allRequests()) tabList.push(["#/solicitudes?tab=all", "Todas"]);
  const tab = p.tab || "mine";
  const current = tab === "mine" ? "#/solicitudes" : `#/solicitudes?tab=${tab}`;
  main.innerHTML = head("Solicitudes de material", "Cada solicitud tiene folio único y su estatus se actualiza en cada paso.",
    `<button class="btn" id="xls">${icon("xls")}Exportar Excel</button><a class="btn primary" href="#/solicitudes/nueva">${icon("plus")}Nueva solicitud</a>`) + tabs(tabList, current) +
    `<div class="filters"><div class="field"><label for="sq">Buscar</label><input id="sq" type="search" placeholder="Folio, solicitante o motivo"></div>
     <div class="field"><label for="ss">Estatus</label><select id="ss"><option value="">Todos</option>${Object.entries(S.meta.status_labels).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></div></div><div id="tbl">${loading()}</div>`;
  const load = async () => {
    const data = await api("/api/requests" + qs({ scope: tab, q: $("#sq").value.trim(), status: $("#ss").value }));
    $("#tbl").innerHTML = table([{ label: "Folio", key: "folio", cls: "nowrap" }, { label: "Fecha", get: (r) => dt(r.created_at), cls: "nowrap" }, { label: "Solicitante", key: "requester" },
      { label: "Departamento", key: "department", cls: "hide-sm" }, { label: "Proyecto", key: "project_code" }, { label: "Partidas", num: true, key: "items", cls: "hide-sm" }, { label: "Estatus", html: reqBadge }],
      data, { onRow: true, empty: tab === "mine" ? "Aún no tienes solicitudes. Crea una con «Nueva solicitud»." : "No hay solicitudes en esta bandeja." });
    bindRows($("#tbl"), data, (r) => (location.hash = `#/solicitudes/${r.id}`));
  };
  let t;
  $("#sq").oninput = () => { clearTimeout(t); t = setTimeout(load, 250); };
  $("#ss").onchange = load;
  $("#xls").onclick = () => download("/api/export/solicitudes" + qs({ status: $("#ss").value }));
  await load();
  S.timers.push(setInterval(() => { if (!document.hidden) load().catch(() => {}); }, 30000));
});

route(/^\/solicitudes\/nueva$/, async (main, _m, p) => {
  const key = formToken();
  const canOnBehalf = can.stock() || can.admin() || S.me.is_head || S.me.role === "gerencia";
  let empSel = null;
  main.innerHTML = head("Nueva solicitud de material", "Completa los campos con * y agrega los materiales que necesitas.", "", `<a href="#/solicitudes">Solicitudes</a> / Nueva`) +
    `<form class="card" id="rf" novalidate><div class="form-grid">
      <div class="field"><label>Empleado solicitante *</label>${canOnBehalf ? `<div id="r_emp"></div>` : `<output>${esc(S.me.employee?.name || S.me.name)}</output>`}</div>
      <div class="field"><label>Departamento</label><output id="r_dept">${esc(S.me.employee?.department || S.me.department || "—")}</output></div>
      <div class="field"><label for="r_proj">Proyecto (opcional)</label><select id="r_proj">${opts(S.meta.projects, "", { blank: "Uso general (sin proyecto)", label: (x) => `${x.code} · ${x.name}` })}</select><span class="err" id="e_proj"></span></div>
      <div class="field"><label>Fecha y hora</label><output>${nowTxt()}</output></div>
      <div class="field full"><label for="r_reason">Motivo u observaciones *</label><textarea id="r_reason" required placeholder="Ej. Cambio de rodamientos en transportador de línea 2"></textarea><span class="err" id="e_reason"></span></div>
      <div class="field full"><label>Materiales *</label><div id="lines"></div><button type="button" class="btn sm" id="addl" style="align-self:flex-start">${icon("plus")}Agregar material</button><span class="err" id="e_lines"></span></div>
      <div class="field full"><label for="r_photo">Evidencia fotográfica (opcional)</label><input id="r_photo" type="file" accept="image/*" capture="environment"><span class="hint">Útil cuando el material no se identifica fácil por su descripción.</span></div>
    </div><div class="row mt"><button class="btn primary" type="submit">Enviar solicitud</button><a class="btn ghost" href="#/solicitudes">Cancelar</a>
      <span class="muted small">${S.me.is_head || can.perm("autorizar_solicitudes") ? "Como tienes permiso de autorizar, tu solicitud pasa directo a Almacén." : "Al enviarla, Gerencia (o el jefe del área) recibe el aviso para autorizarla; después la revisa Almacén."}</span></div></form>`;
  if (canOnBehalf) empSel = employeePicker($("#r_emp"), { selected: S.me.employee?.id, onPick: (e) => ($("#r_dept").textContent = e ? e.department || "—" : S.me.department || "—") });
  const lines = [];
  const addLine = (pre) => {
    const row = document.createElement("div");
    row.className = "line-row";
    const line = { material: pre || null };
    lines.push(line);
    row.innerHTML = `<div class="pk"></div><div><input type="number" min="0" step="any" placeholder="Cantidad" aria-label="Cantidad"><div class="small muted av"></div></div>
      <input class="notes" type="text" placeholder="Nota (opcional)" aria-label="Nota"><button type="button" class="icon-btn" aria-label="Quitar">${icon("x")}</button>`;
    $("#lines").appendChild(row);
    const showAv = async (m) => {
      const d = await api(`/api/materials/${m.id}`).catch(() => m);
      $(".av", row).innerHTML = `${d.main_photo ? `<img class="thumb" src="/fotos/${esc(d.main_photo)}" alt="" style="display:inline-block;vertical-align:middle;width:32px;height:32px;margin-right:6px">` : ""}<b>${esc(d.code)}</b> · ${esc(d.unit)} · Disponible: <b>${num(d.available ?? d.stock)}</b> ${avBadge(d)}${d.locations_txt ? ` · Ubicación: ${esc(d.locations_txt)}` : ""}`;
    };
    const inp = materialPicker($(".pk", row), { onPick: (m) => { line.material = m; showAv(m); } });
    if (pre) { inp.value = `${pre.code} · ${pre.description}`; showAv(pre); }
    line.qty = $('input[type="number"]', row);
    line.notes = $(".notes", row);
    $("button.icon-btn", row).onclick = () => { lines.splice(lines.indexOf(line), 1); row.remove(); };
  };
  if (p.material) addLine(await api(`/api/materials/${p.material}`)); else addLine();
  $("#addl").onclick = () => addLine();
  $("#rf").addEventListener("input", (e) => { e.target.classList.remove("invalid"); const er = e.target.closest(".field")?.querySelector(".err"); if (er) er.textContent = ""; });
  $("#rf").addEventListener("change", (e) => { e.target.classList.remove("invalid"); const er = e.target.closest(".field")?.querySelector(".err"); if (er) er.textContent = ""; });
  $("#rf").onsubmit = async (e) => {
    e.preventDefault();
    $$(".err", e.target).forEach((x) => (x.textContent = ""));
    $$(".invalid", e.target).forEach((x) => x.classList.remove("invalid"));
    let ok = true;
    if (!$("#r_reason").value.trim()) { $("#e_reason").textContent = "Escribe el motivo de uso."; $("#r_reason").classList.add("invalid"); ok = false; }
    const ls = lines.filter((l) => l.material);
    if (!ls.length) { $("#e_lines").textContent = "Agrega al menos un material."; ok = false; }
    ls.forEach((l) => { if (!(+l.qty.value > 0)) { l.qty.classList.add("invalid"); $("#e_lines").textContent = "Escribe una cantidad mayor que cero."; ok = false; } });
    if (!ok) { toast("Revisa los campos marcados.", "bad"); return; }
    const file = $("#r_photo").files[0];
    const photo = file ? await new Promise((r) => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(file); }) : null;
    await run($('button[type="submit"]', e.target), async () => {
      const r = await post("/api/requests", { project_id: $("#r_proj").value || null, staff_id: empSel?.value || null, reason: $("#r_reason").value.trim(), photo, client_key: key,
        lines: ls.map((l) => ({ material_id: l.material.id, qty: l.qty.value, notes: l.notes.value })) });
      toast(`Solicitud ${r.folio} enviada.`, "ok");
      location.hash = `#/solicitudes/${r.id}`;
    });
  };
});

function signaturePad(canvas) {
  const ctx = canvas.getContext("2d");
  const fit = () => { const r = canvas.getBoundingClientRect(); canvas.width = r.width; canvas.height = r.height; ctx.lineWidth = 2.2; ctx.lineCap = "round"; ctx.strokeStyle = "#111"; };
  fit();
  let drawing = false, used = false;
  const pos = (e) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.onpointerdown = (e) => { drawing = true; used = true; canvas.setPointerCapture(e.pointerId); ctx.beginPath(); ctx.moveTo(...pos(e)); };
  canvas.onpointermove = (e) => { if (drawing) { ctx.lineTo(...pos(e)); ctx.stroke(); } };
  canvas.onpointerup = () => (drawing = false);
  return { clear: () => { ctx.clearRect(0, 0, canvas.width, canvas.height); used = false; }, data: () => (used ? canvas.toDataURL("image/png") : null) };
}

route(/^\/solicitudes\/(\d+)$/, async (main, [id]) => {
  const r = await api(`/api/requests/${id}`);
  const isMine = r.requester_id === S.me.id;
  const isHead = (S.me.is_head && S.me.department_id === r.department_id) || can.perm("autorizar_solicitudes");
  const st = r.status;
  const order = ["pendiente_jefe", "pendiente_almacen", "autorizada", "en_preparacion", "entregada", "recibida"];
  const idx = order.indexOf(st === "entregada_parcial" ? "en_preparacion" : st);
  const step = (i, title, who, when) => {
    let cls = idx > i ? "done" : idx === i ? "current" : "";
    if (st === "rechazada" && ((i === 1 && !r.head_at) || (i === 2 && r.head_at && !r.auth_at))) cls = "rejected";
    if (st === "recibida") cls = "done";
    return `<div class="step ${cls}"><b>${title}</b><span>${who ? esc(who) + "<br>" : ""}${when ? dt(when) : ""}</span></div>`;
  };
  let actions = "";
  if (st === "pendiente_jefe" && isHead) actions += `<button class="btn danger" data-a="head-no">Rechazar</button><button class="btn primary" data-a="head-ok">Autorizar solicitud</button>`;
  if (st === "pendiente_almacen" && can.stock()) actions += `<button class="btn danger" data-a="wh-no">Rechazar</button><button class="btn primary" data-a="wh-ok">Autorizar salida</button>`;
  if (st === "autorizada" && can.stock()) actions += `<button class="btn primary" data-a="prep">Iniciar preparación</button>`;
  if (["en_preparacion", "entregada_parcial"].includes(st) && can.stock()) actions += `<button class="btn primary" data-a="deliver">${st === "entregada_parcial" ? "Entregar lo pendiente" : "Entregar y registrar salida"}</button>`;
  if (st === "entregada_parcial" && can.stock()) actions += `<button class="btn" data-a="close">Cerrar con lo entregado</button>`;
  if (["pendiente_jefe", "pendiente_almacen", "autorizada", "en_preparacion", "entregada_parcial"].includes(st) && (isMine || can.stock())) actions += `<button class="btn danger" data-a="cancel">Cancelar solicitud</button>`;
  if (st === "entregada" && isMine) actions += `<button class="btn primary" data-a="confirm">Confirmar que recibí el material</button>`;
  const returnable = r.lines.filter((l) => l.reusable && l.delivered_qty - l.returned_qty - l.return_pending > 0);
  if (["entregada_parcial", "entregada", "recibida"].includes(st) && returnable.length && (isMine || can.stock())) actions += `<button class="btn" data-a="return">Registrar devolución</button>`;
  main.innerHTML = head(`Solicitud ${r.folio}`, `${reqBadge(r)} · ${esc(r.requester)} · ${esc(r.department || "")}`, actions, `<a href="#/solicitudes">Solicitudes</a> / ${esc(r.folio)}`) +
    (st === "rechazada" ? `<div class="alert bad">Rechazada por ${esc(r.rejected_name)} (${dt(r.rejected_at)}): ${esc(r.reject_reason)}</div>` : "") +
    (st === "cancelada" ? `<div class="alert bad">Cancelada por ${esc(r.cancelled_name)} (${dt(r.cancelled_at)}): ${esc(r.cancel_reason)}</div>` : "") +
    (st === "entregada_parcial" ? `<div class="alert warn">Entrega parcial: lo pendiente sigue apartado para esta solicitud.</div>` : "") +
    (st === "entregada" && isMine ? `<div class="alert info">Almacén registró la entrega. Confirma que recibiste el material completo.</div>` : "") +
    `<div class="card"><div class="steps">${step(0, "Solicitada", r.requester, r.created_at)}${step(1, "Autorizó Gerencia o jefe", r.head_name, r.head_at)}${step(2, "Autorizó Almacén", r.auth_name, r.auth_at)}
      ${step(3, "Preparó", r.prepared_name, r.prepared_at)}${step(4, "Entregó", r.delivered_name, r.delivered_at)}${step(5, "Recibió", r.received_at ? r.requester : "", r.received_at)}</div></div>
    <div class="grid g3 mt"><div class="card" style="grid-column:span 2"><h2>Materiales</h2>${table([{ label: "", html: (l) => (l.main_photo ? `<button class="thumb-btn" data-zoom="${esc(l.main_photo)}"><img src="/fotos/${esc(l.main_photo)}" alt="" style="width:40px;height:40px"></button>` : "") },
      { label: "Código", key: "code" }, { label: "Descripción", key: "description" },
      { label: "Solicitado", num: true, get: (l) => `${num(l.qty)} ${l.unit}` }, { label: "Apartado", num: true, get: (l) => num(l.reserved_qty) },
      { label: "Existencia hoy", num: true, html: (l) => `<span style="color:${l.stock < l.qty - l.delivered_qty ? "var(--bad)" : "inherit"}">${num(l.stock)}</span>` },
      { label: "Entregado", num: true, get: (l) => num(l.delivered_qty) }, { label: "Devuelto", num: true, get: (l) => num(l.returned_qty) + (l.return_pending ? ` (+${num(l.return_pending)} pend.)` : "") },
      { label: "Ubicación", get: (l) => (l.stock_by_location?.length ? l.stock_by_location.map((x) => `${x.code}: ${num(x.qty)}`).join(" · ") : l.pending_location > 0 ? "Sin ubicar" : "—"), cls: "hide-sm" }, { label: "Nota", key: "notes", cls: "hide-sm" }], r.lines)}</div>
     <div class="card"><h2>Datos</h2><dl class="detail-list"><dt>Folio</dt><dd>${esc(r.folio)} · ${dt(r.created_at)}</dd><dt>Empleado</dt><dd>${esc(r.staff_name || r.requester)}</dd>
       <dt>Proyecto</dt><dd>${r.project_code ? `${esc(r.project_code)} · ${esc(r.project_name)}` : "Uso general"}</dd><dt>Departamento</dt><dd>${esc(r.department || "—")}</dd>
       <dt>Motivo</dt><dd>${esc(r.reason)}</dd></dl>
       ${r.photo ? `<h3 class="mt">Fotografía</h3><img class="photo" src="/fotos/${esc(r.photo)}" alt="Fotografía adjunta">` : ""}
       ${r.signature ? `<h3 class="mt">Firma de recibido</h3><img class="photo" src="${esc(r.signature)}" alt="Firma de recibido" style="background:#fff">` : ""}</div></div>`;
  const reload = () => router();
  bindZoom(main);
  const A = {
    "head-ok": async (b) => { await post(`/api/requests/${id}/head`, { approve: true }); toast("Solicitud autorizada.", "ok"); reload(); },
    "head-no": async () => { const reason = await askReason("Rechazar solicitud"); if (reason) { await post(`/api/requests/${id}/head`, { approve: false, reason }); toast("Solicitud rechazada."); reload(); } },
    "wh-ok": async () => { await post(`/api/requests/${id}/authorize`, { approve: true }); toast("Salida autorizada.", "ok"); reload(); },
    "wh-no": async () => { const reason = await askReason("Rechazar solicitud"); if (reason) { await post(`/api/requests/${id}/authorize`, { approve: false, reason }); toast("Solicitud rechazada."); reload(); } },
    prep: async () => { await post(`/api/requests/${id}/prepare`); toast("En preparación.", "ok"); reload(); },
    cancel: async () => { const reason = await modal({ title: "Cancelar solicitud", body: `<p class="small">Lo apartado se libera. Lo que ya se entregó no cambia.</p><div class="field"><label for="cz">Motivo *</label><textarea id="cz"></textarea></div>`, actions: [{ label: "Volver" }, { label: "Cancelar solicitud", cls: "danger", run: (ov) => $("#cz", ov).value.trim() || (toast("Escribe el motivo.", "bad"), false) }] });
      if (reason) { await post(`/api/requests/${id}/cancel`, { reason }); toast("Solicitud cancelada.", "ok"); reload(); } },
    close: async () => { if (await confirmBox("Cerrar con lo entregado", "Se libera lo que seguía apartado y la solicitud queda como Entregada.", "Cerrar")) { await post(`/api/requests/${id}/deliver`, { close: true, quantities: Object.fromEntries(r.lines.map((l) => [l.id, 0])) }); toast("Solicitud cerrada.", "ok"); reload(); } },
    confirm: async () => { if (await confirmBox("Confirmar recepción", "¿Recibiste el material completo y en buen estado?", "Sí, lo recibí")) { await post(`/api/requests/${id}/confirm`); toast("Recepción confirmada. Solicitud cerrada.", "ok"); reload(); } },
    deliver: async () => {
      let pad; const dtoken = formToken();
      const res = await modal({ title: `Entregar ${r.folio}`, wide: true, body: `<p class="muted small">Captura lo que entregas. La existencia baja en este momento.</p>
        ${table([{ label: "Material", get: (l) => `${l.code} · ${l.description}` }, { label: "Solicitado", num: true, get: (l) => num(l.qty) }, { label: "Existencia", num: true, get: (l) => num(l.stock) },
          { label: "Pendiente", num: true, get: (l) => num(l.qty - l.delivered_qty) },
          { label: "Entregar", html: (l) => `<input type="number" min="0" step="any" max="${l.qty - l.delivered_qty}" value="${Math.max(0, Math.min(l.qty - l.delivered_qty, l.stock))}" data-line="${l.id}" style="width:100px" aria-label="Cantidad a entregar de ${esc(l.code)}">` },
          { label: "Sale de", html: (l) => { const want = Math.min(l.qty, l.stock); const best = l.pending_location >= want ? "" : (l.stock_by_location.find((x) => x.qty >= want)?.location_id ?? l.stock_by_location[0]?.location_id ?? "");
            return `<select data-loc="${l.id}" aria-label="Ubicación de donde sale ${esc(l.code)}">${l.pending_location > 0 ? `<option value="">Sin ubicar · hay ${num(l.pending_location)}</option>` : ""}${l.stock_by_location.map((x) => `<option value="${x.location_id}" ${x.location_id === best ? "selected" : ""}>${esc(x.code)} · hay ${num(x.qty)}</option>`).join("")}</select>`; } }], r.lines)}
        <div class="field mt"><label>Firma de quien recibe (opcional)</label><canvas class="signature" id="sig"></canvas><button type="button" class="btn sm" id="clr" style="align-self:flex-start">Borrar firma</button></div>`,
        onOpen: (ov) => { pad = signaturePad($("#sig", ov)); $("#clr", ov).onclick = () => pad.clear(); },
        actions: [{ label: "Cancelar" }, { label: "Registrar salida", cls: "primary", run: async (ov) => {
          const quantities = {}, locations = {}; $$("[data-line]", ov).forEach((i) => (quantities[i.dataset.line] = i.value || 0));
          $$("[data-loc]", ov).forEach((i) => (locations[i.dataset.loc] = i.value || null));
          return post(`/api/requests/${id}/deliver`, { token: dtoken, quantities, locations, signature: pad.data() });
        } }] });
      if (res) { toast(res.status === "entregada_parcial" ? "Entrega parcial registrada. Lo pendiente sigue apartado." : "Salida registrada y existencia actualizada.", "ok"); reload(); }
    },
    return: async () => {
      const res = await modal({ title: "Registrar devolución", body: `${table([{ label: "Material", get: (l) => `${l.code} · ${l.description}` }, { label: "Por devolver", num: true, get: (l) => num(l.delivered_qty - l.returned_qty - l.return_pending) },
        { label: "Devolver", html: (l) => `<input type="number" min="0" step="any" value="${l.delivered_qty - l.returned_qty - l.return_pending}" data-line="${l.id}" style="width:90px" aria-label="Cantidad a devolver">` },
        { label: "Estado", html: (l) => `<select data-cond="${l.id}" aria-label="Estado"><option>Buen estado</option><option>Dañado</option><option>Incompleto</option></select>` }], returnable)}
        <p class="muted small mt">Almacén confirma la recepción y en ese momento regresa a la existencia.</p>`,
        actions: [{ label: "Cancelar" }, { label: "Enviar devolución", cls: "primary", run: (ov) => post(`/api/requests/${id}/returns`, { lines: $$("[data-line]", ov).map((i) => ({ line_id: +i.dataset.line, qty: i.value || 0, condition: $(`[data-cond="${i.dataset.line}"]`, ov).value })) }) }] });
      if (res) { toast("Devolución registrada. Almacén la recibirá.", "ok"); reload(); }
    },
  };
  $$("[data-a]").forEach((b) => (b.onclick = () => run(b, () => A[b.dataset.a](b))));
});

// ================================================================ ALMACÉN
const canWh = () => can.stock() || ["registrar_entradas", "registrar_salidas", "registrar_devoluciones", "registrar_transferencias", "cierres_diarios"].some(can.perm);
const whTabs = () => [["#/almacen/diario", "Control diario", "cierres_diarios|registrar_salidas|registrar_entradas"], ["#/almacen/entrada", "Registrar entrada", "registrar_entradas"],
  ["#/almacen/salida", "Registrar salida o retiro", "registrar_salidas"], ["#/almacen/pendientes", "Compras sin cargar", "registrar_entradas"], ["#/almacen/recepcion", "Órdenes por recibir", "registrar_entradas"],
  ["#/almacen/devoluciones", "Devoluciones", "registrar_devoluciones"], ["#/almacen/herramientas", "Herramientas fuera", ""], ["#/almacen/transferencias", "Transferencias internas", "registrar_transferencias"],
  ["#/almacen/movimientos", "Movimientos", ""], ["#/almacen/ubicaciones", "Ubicaciones físicas", ""], ["#/almacen/cierre", "Cierre diario", "cierres_diarios"]]
  .filter(([, , p]) => !p || p.split("|").some(can.perm) || can.stock()).map(([h, t]) => [h, t]);
route(/^\/almacen$/, async () => { location.hash = "#/almacen/diario"; });
const whHead = (tab, sub) => head("Almacén", sub) + tabs(whTabs(), `#/almacen/${tab}`);
const nowTxt = () => new Date().toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" });
const fileToData = (f) => new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(f); });
async function photoField(input) { const f = input?.files?.[0]; return f ? fileToData(await shrinkImage(f)) : null; }
const DECIMAL = () => new Set((S.meta.catalog?.unidades || []).filter((u) => u.extra === "decimal").map((u) => u.name));
const stepFor = (unit) => (DECIMAL().has(unit) ? "any" : "1");

// Tarjeta del material elegido: foto, código, número de parte, existencias
const matCard = (m) => `<div class="mat-card">${m.main_photo ? `<button type="button" class="thumb-btn" data-zoom="${esc(m.main_photo)}"><img src="/fotos/${esc(m.main_photo)}" alt="Fotografía de ${esc(m.description)}"></button>` : `<div class="thumb-btn">${noPhoto("Sin imagen")}</div>`}
  <div><b>${esc(m.code)}</b>${m.part_number ? ` · No. parte ${esc(m.part_number)}` : ""}<div>${esc(m.description)}</div>
  <div class="small muted">Existencia total ${num(m.stock)} ${esc(m.unit)} · Disponible <b>${num(m.available)}</b> ${avBadge(m)}</div></div></div>`;
function bindZoom(el) { $$("[data-zoom]", el).forEach((b) => (b.onclick = () => lightbox(`/fotos/${b.dataset.zoom}`))); }

// Origen de una salida: ubicaciones del material con existencia (y lo pendiente de ubicar)
const originOptions = (m, sel) => [...m.stock_by_location.map((x) => `<option value="${x.location_id}" ${String(x.location_id) === String(sel ?? "") ? "selected" : ""}>${esc(x.code)} · Rack ${x.rack}, sección ${esc(x.section)}, caja ${x.box} · hay ${num(x.qty)}</option>`),
  ...(m.pending_location > 0 ? [`<option value="" ${sel === "" ? "selected" : ""}>Sin ubicar · hay ${num(m.pending_location)}</option>`] : [])].join("");

// Foto de evidencia de una salida: comprobante del retiro, ligado al movimiento (no es la foto del catálogo)
function exitEvidence(r) {
  modal({ title: `Evidencia de la salida ${esc(r.folio)}`, body: `<p>Toma una foto del material que se está retirando. Queda ligada a esta salida como comprobante; no cambia la fotografía de identificación del producto.</p>
    <label class="btn primary">${icon("plus")}Tomar foto de evidencia<input id="ev_f" type="file" accept="image/*" capture="environment" class="sr-only"></label><div id="ev_prev" class="mt"></div>`,
    actions: [{ label: "Omitir" }, { label: "Guardar evidencia", cls: "primary", run: async (ov) => {
      const ph = await photoField($("#ev_f", ov));
      if (!ph) throw new Error("Toma la fotografía o elige «Omitir».");
      await post(`/api/movements/${r.id}/evidence`, { photo: ph }); toast(`Evidencia guardada en ${r.folio}.`, "ok");
    } }],
    onOpen: (ov) => { $("#ev_f", ov).onchange = (e) => { const f = e.target.files[0]; if (f) $("#ev_prev", ov).innerHTML = `<img src="${URL.createObjectURL(f)}" alt="Vista previa de la evidencia" style="max-width:100%;border-radius:8px">`; }; } });
}

// ---------------------------------------------------------------- salida o retiro
route(/^\/almacen\/salida$/, async (main, _m, p) => {
  if (!can.perm("registrar_salidas")) { main.innerHTML = `<div class="alert bad">Tu perfil no puede registrar salidas.</div>`; return; }
  let token = formToken(), m = null, emp;
  main.innerHTML = whHead("salida", "Registra quién retira material, cuánto y de qué ubicación. No requiere proyecto.") +
    `<form class="card" id="sf" novalidate><div class="grid g3">
      <div class="field"><label>Fecha y hora</label><output id="s_now">${nowTxt()}</output></div><div class="field"><label>Registra</label><output>${esc(S.me.name)}</output></div><div class="field"><label>Folio</label><output class="muted">Se asigna al guardar</output></div></div>
      <h2 class="mt">Empleado que retira *</h2><div class="grid g2"><div class="field"><label>Empleado</label><div id="s_emp"></div></div><div class="field"><label>Departamento</label><output id="s_dept">—</output></div></div>
      <h2 class="mt">Material *</h2><div class="row" style="align-items:flex-end"><div id="s_mat" style="flex:1"></div><button type="button" class="btn" id="s_scan">${icon("scan")}Escanear QR</button></div><p class="small muted">Escanea la etiqueta del material (o de la caja) y el sistema llena material, ubicación y existencias.</p><div id="s_card" class="mt"></div>
      <div class="grid g3 mt"><div class="field"><label for="s_loc">Ubicación de donde sale *</label><select id="s_loc" disabled><option>Elige primero el material</option></select></div>
        <div class="field"><label for="s_qty">Cantidad retirada *</label><div class="row"><input id="s_qty" type="number" min="0" step="1" disabled style="flex:1"><span id="s_unit" class="muted"></span></div></div>
        <div class="field"><label for="s_proj">Proyecto (opcional)</label><select id="s_proj">${opts(S.meta.projects, "", { blank: "Uso general", label: (x) => `${x.code} · ${x.name}` })}</select></div></div>
      <div class="field mt"><label for="s_notes">Observaciones</label><textarea id="s_notes" rows="2"></textarea><span class="hint">Al registrar la salida podrás tomar la foto de evidencia del material retirado.</span></div>
      <div class="alert info mt" id="s_prev" aria-live="polite">Elige empleado, material, ubicación y cantidad para ver la existencia antes y después.</div>
      <div class="row mt"><button class="btn primary" type="submit">Registrar salida</button><a class="btn ghost" href="#/almacen/salida">Limpiar</a></div></form>`;
  emp = employeePicker($("#s_emp"), { onPick: (e) => ($("#s_dept").textContent = e ? e.department || "—" : "—") });
  const prev = () => {
    if (!m) return;
    const q = +$("#s_qty").value || 0, lid = $("#s_loc").value;
    const at = lid ? m.stock_by_location.find((x) => String(x.location_id) === lid) : { code: "Sin ubicar", qty: m.pending_location };
    const bad = q > at.qty ? `<span class="badge bad">No alcanza: en ${esc(at.code)} hay ${num(at.qty)}</span>` : q > m.available ? `<span class="badge bad">Supera lo disponible (${num(m.available)})</span>` : "";
    $("#s_prev").innerHTML = `<b>Vista previa:</b> ${esc(at.code)} ${num(at.qty)} → <b>${num(at.qty - q)}</b> · Existencia total ${num(m.stock)} → <b>${num(m.stock - q)}</b> ${esc(m.unit)} ${bad}`;
  };
  const pick = async (id, loc) => {
    m = await api(`/api/materials/${id}`);
    $("#s_card").innerHTML = matCard(m); bindZoom($("#s_card"));
    const has = m.stock_by_location.length || m.pending_location > 0;
    $("#s_loc").innerHTML = has ? originOptions(m, loc) : `<option value="">Sin existencia</option>`; $("#s_loc").disabled = !has;
    $("#s_qty").disabled = !has; $("#s_qty").step = stepFor(m.unit); $("#s_unit").textContent = m.unit; prev();
  };
  const mi = materialPicker($("#s_mat"), { onPick: (x) => pick(x.id) });
  if (p.material) { await pick(p.material, p.loc); mi.value = `${m.code} · ${m.description}`; }
  $("#s_scan").onclick = async () => {
    const raw = await readQR(); if (!raw) return;
    const mm = raw.match(/\/m\/(\d+)\b/), ll = raw.match(/\/l\/(\d+)\b/);
    try {
      if (mm) { await pick(mm[1]); mi.value = `${m.code} · ${m.description}`; toast(`${m.code} identificado.`, "ok"); }
      else if (ll) {
        if (!m) throw new Error("Escanea primero la etiqueta del material y después la de la caja.");
        const opt = [...$("#s_loc").options].find((o) => o.value === ll[1]);
        if (!opt) throw new Error(`${m.code} no tiene existencia en esa caja.`);
        $("#s_loc").value = ll[1]; prev(); toast("Ubicación seleccionada.", "ok");
      } else {
        const r = await api(`/api/materials/by-code/${encodeURIComponent(raw.trim())}`); await pick(r.id); mi.value = `${m.code} · ${m.description}`;
      }
      $("#s_qty").focus();
    } catch (e) { toast(e.message || "No se reconoce el código.", "bad"); }
  };
  $("#s_loc").onchange = prev; $("#s_qty").oninput = prev;
  $("#sf").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => {
    if (!emp.value) throw new Error("Selecciona al empleado que retira.");
    if (!m) throw new Error("Selecciona el material.");
    const q = +$("#s_qty").value;
    if (!(q > 0)) throw new Error("La cantidad debe ser mayor que cero.");
    const lid = $("#s_loc").value;
    const at = lid ? m.stock_by_location.find((x) => String(x.location_id) === lid).code : "Sin ubicar";
    const e_ = S.meta.employees.find((x) => x.id === emp.value);
    if (!(await confirmBox("Confirmar salida", `${e_.name} (${e_.department || "sin departamento"}) retira ${q} ${m.unit} de ${m.code} desde ${at}.`, "Registrar salida"))) return;
    const r = await post("/api/warehouse/exits", { token, material_id: m.id, qty: q, location_id: lid || null, staff_id: emp.value, project_id: $("#s_proj").value || null, notes: $("#s_notes").value });
    toast(`Salida ${r.folio} registrada. ${r.location_code || "Sin ubicar"}: ${num(r.loc_after ?? 0)} · total ${num(r.stock_after)} ${m.unit}.`, "ok");
    token = formToken(); $("#s_qty").value = ""; $("#s_notes").value = ""; $("#s_now").textContent = nowTxt(); await pick(m.id, lid);
    if (r.id) exitEvidence(r);
  }); };
});

// ---------------------------------------------------------------- entrada
route(/^\/almacen\/entrada$/, async (main, _m, p) => {
  if (!can.perm("registrar_entradas")) { main.innerHTML = `<div class="alert bad">Tu perfil no puede registrar entradas.</div>`; return; }
  let token = formToken(), m = null, emp, dst;
  const types = (S.meta.catalog?.tipos_entrada || []).map((x) => x.name);
  const conds = S.meta.catalog?.estados_fisicos || [];
  main.innerHTML = whHead("entrada", "Entradas por devolución, inventario inicial o ajuste autorizado. Las compras se reciben desde su orden.") +
    `<form class="card" id="ef" novalidate><div class="grid g3">
      <div class="field"><label for="e_type">Tipo de entrada *</label><select id="e_type">${types.map((t) => `<option ${t === (p.type || "Entrada por devolución") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></div>
      <div class="field"><label>Fecha y hora</label><output id="e_now">${nowTxt()}</output></div><div class="field"><label>Registra</label><output>${esc(S.me.name)}</output></div></div>
      <div class="alert warn mt" id="e_po" hidden>Las compras se registran desde <a href="#/almacen/recepcion">Órdenes por recibir</a> para ligarlas a su orden y no subir la existencia dos veces.</div>
      <div id="e_body"><h2 class="mt">Empleado que recibe *</h2><div class="grid g2"><div class="field"><label>Empleado</label><div id="e_emp"></div></div><div class="field"><label>Departamento</label><output id="e_dept">—</output></div></div>
      <h2 class="mt">Material *</h2><div id="e_mat"></div><div id="e_card" class="mt"></div>
      <div class="grid g3 mt"><div class="field"><label for="e_qty">Cantidad recibida *</label><div class="row"><input id="e_qty" type="number" min="0" step="1" style="flex:1"><span id="e_unit" class="muted"></span></div></div>
        <div class="field"><label for="e_cond">Estado físico</label><select id="e_cond">${opts(conds, "Nuevo", { value: "name", blank: "Sin especificar" })}</select></div>
        <div class="field" id="e_costf" hidden><label for="e_cost">Costo unitario *</label><input id="e_cost" type="number" min="0" step="any"></div></div>
      <h2 class="mt">Ubicación de destino *</h2><div id="e_dst"></div>
      <div class="grid g3 mt"><div class="field"><label for="e_sup">Proveedor</label><select id="e_sup" data-sup>${opts(S.meta.suppliers || [], "", { blank: "No aplica" })}</select></div>
        <div class="field"><label for="e_ref">Documento de referencia</label><input id="e_ref" type="text" placeholder="Factura, remisión, oficio…"></div><div class="field"><label for="e_ph">Evidencia fotográfica (opcional)</label><input id="e_ph" type="file" accept="image/*"></div></div>
      <div class="field mt"><label for="e_notes">Observaciones</label><textarea id="e_notes" rows="2"></textarea></div>
      <div class="alert info mt" id="e_prev" aria-live="polite">Completa material, cantidad y destino para ver la existencia antes y después.</div>
      <div class="row mt"><button class="btn primary" type="submit">Registrar entrada</button><a class="btn ghost" href="#/almacen/entrada">Limpiar</a></div></div></form>`;
  emp = employeePicker($("#e_emp"), { onPick: (e) => ($("#e_dept").textContent = e ? e.department || "—" : "—") });
  const prev = () => {
    if (!m) return;
    const q = +$("#e_qty").value || 0, d = dst.value, has = d ? (m.stock_by_location.find((x) => x.location_id === d.id)?.qty || 0) : 0;
    $("#e_prev").innerHTML = `<b>Vista previa:</b> ${d ? `${esc(d.code)} ${num(has)} → <b>${num(has + q)}</b>` : "elige destino"} · Existencia total ${num(m.stock)} → <b>${num(m.stock + q)}</b> ${esc(m.unit)}`;
  };
  dst = locationSelects($("#e_dst"), { onChange: prev });
  const sync = () => { const t = $("#e_type").value; $("#e_po").hidden = t !== "Entrada por compra"; $("#e_body").hidden = t === "Entrada por compra"; $("#e_costf").hidden = !(t === "Entrada por inventario inicial" && can.cost()); };
  $("#e_type").onchange = sync; sync();
  const pick = async (id) => { m = await api(`/api/materials/${id}`); $("#e_card").innerHTML = matCard(m); bindZoom($("#e_card")); $("#e_qty").step = stepFor(m.unit); $("#e_unit").textContent = m.unit; prev(); };
  const mi = materialPicker($("#e_mat"), { onPick: (x) => pick(x.id) });
  if (p.material) { await pick(p.material); mi.value = `${m.code} · ${m.description}`; }
  $("#e_qty").oninput = prev;
  $("#ef").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => {
    if (!emp.value) throw new Error("Selecciona al empleado que recibe.");
    if (!m) throw new Error("Selecciona el material.");
    if (!dst.value) throw new Error("Selecciona rack, sección y caja de destino.");
    const q = +$("#e_qty").value;
    if (!(q > 0)) throw new Error("La cantidad debe ser mayor que cero.");
    if (!(await confirmBox("Confirmar entrada", `${$("#e_type").value}: ${q} ${m.unit} de ${m.code} a ${dst.value.code}.`, "Registrar entrada"))) return;
    const r = await post("/api/warehouse/entries", { token, entry_type: $("#e_type").value, material_id: m.id, qty: q, location_id: dst.value.id, staff_id: emp.value, condition: $("#e_cond").value,
      unit_cost: $("#e_cost").value, supplier_id: $("#e_sup").value || null, reference: $("#e_ref").value, notes: $("#e_notes").value, photo: await photoField($("#e_ph")) });
    toast(`Entrada ${r.folio} registrada. ${r.location_code}: ${num(r.loc_after)} · total ${num(r.stock_after)} ${m.unit}.`, "ok");
    token = formToken(); $("#e_qty").value = ""; $("#e_notes").value = ""; $("#e_ref").value = ""; $("#e_ph").value = ""; $("#e_now").textContent = nowTxt(); await pick(m.id);
  }); };
});

// ---------------------------------------------------------------- devolución directa
async function returnModal(pre = {}) {
  const token = formToken(), conds = S.meta.catalog?.estados_fisicos || [];
  const usable = ["Nuevo", "Buen estado", "Usado"];
  let m = null, emp, dst;
  const res = await modal({ title: "Registrar devolución de material", wide: true, body: `<div class="grid g2"><div class="field"><label>Empleado que devuelve *</label><div id="r_emp"></div></div><div class="field"><label>Departamento</label><output id="r_dept">—</output></div></div>
    <div class="field mt"><label>Material *</label><div id="r_mat"></div></div><div id="r_card" class="mt"></div>
    <div class="grid g3 mt"><div class="field"><label for="r_orig">Salida original</label><select id="r_orig"><option value="">No identificada</option></select><span class="hint">Si la eliges, no deja devolver más de lo retirado.</span></div>
      <div class="field"><label for="r_qty">Cantidad devuelta *</label><input id="r_qty" type="number" min="0" step="1"></div>
      <div class="field"><label for="r_cond">Estado físico *</label><select id="r_cond">${opts(conds, "Buen estado", { value: "name" })}</select></div></div>
    <div id="r_dstw" class="mt"><h3>Ubicación de destino *</h3><div id="r_dst"></div></div>
    <div class="alert warn mt" id="r_sep" hidden>Este estado no se reintegra a la existencia: el material queda separado como «material por revisar» hasta que se reintegre o se dé de baja.</div>
    <div class="grid g2 mt"><div class="field"><label for="r_notes">Observaciones</label><input id="r_notes" type="text"></div><div class="field"><label for="r_ph">Evidencia fotográfica</label><input id="r_ph" type="file" accept="image/*"></div></div>`,
    onOpen: (ov) => {
      emp = employeePicker($("#r_emp", ov), { onPick: (e) => ($("#r_dept", ov).textContent = e ? e.department || "—" : "—") });
      dst = locationSelects($("#r_dst", ov));
      const sync = () => { const u = usable.includes($("#r_cond", ov).value); $("#r_dstw", ov).hidden = !u; $("#r_sep", ov).hidden = u; };
      $("#r_cond", ov).onchange = sync; sync();
      materialPicker($("#r_mat", ov), { onPick: async (x) => {
        m = await api(`/api/materials/${x.id}`); $("#r_card", ov).innerHTML = matCard(m); bindZoom($("#r_card", ov)); $("#r_qty", ov).step = stepFor(m.unit);
        const ex = await api(`/api/materials/${m.id}/exits`).catch(() => []);
        $("#r_orig", ov).innerHTML = `<option value="">No identificada</option>` + ex.map((x) => `<option value="${x.id}">${esc(x.folio)} · ${dt(x.created_at)} · ${esc(x.who || "")} · faltan ${num(x.left)}</option>`).join("");
      } });
    },
    actions: [{ label: "Cancelar" }, { label: "Registrar devolución", cls: "primary", run: async (ov) => {
      if (!emp.value) { toast("Selecciona al empleado que devuelve.", "bad"); return false; }
      if (!m) { toast("Selecciona el material.", "bad"); return false; }
      const u = usable.includes($("#r_cond", ov).value);
      if (u && !dst.value) { toast("Selecciona rack, sección y caja de destino.", "bad"); return false; }
      return post("/api/warehouse/returns", { token, material_id: m.id, qty: $("#r_qty", ov).value, staff_id: emp.value, condition: $("#r_cond", ov).value,
        origin_movement_id: $("#r_orig", ov).value || null, location_id: u ? dst.value.id : null, notes: $("#r_notes", ov).value, photo: await photoField($("#r_ph", ov)) });
    } }] });
  if (res) toast(res.reintegrated ? `Devolución ${res.folio} registrada y reintegrada a existencia.` : `Material separado ${res.folio}: pendiente de revisión.`, "ok");
  return res;
}

async function receiveModal(po) {
  const token = formToken(), locs = S.meta.locations || [];
  const pend = po.lines.filter((l) => l.pending > 0);
  const locSel = (lid) => `<select data-rloc aria-label="Ubicación de destino"><option value="">Sin ubicar</option>${locs.map((l) => `<option value="${l.id}">${esc(l.code)}</option>`).join("")}</select>`;
  const rowHtml = (l, q) => `<tr data-row-line="${l.id}"><td>${esc(l.code)} · ${esc(l.description)}</td><td class="num">${num(l.pending)} ${esc(l.unit)}</td>
    <td><input type="number" min="0" step="any" value="${q}" data-line="${l.id}" style="width:90px" aria-label="Cantidad recibida de ${esc(l.code)}"></td><td>${locSel()}</td>
    <td><button type="button" class="btn sm ghost" data-split="${l.id}" title="Repartir en otra ubicación">+ ubicación</button></td></tr>`;
  let emp;
  const res = await modal({ title: `Registrar entrada · ${po.folio}`, wide: true, body: `<p class="muted small">Proveedor: ${esc(po.supplier)}. Captura lo que llegó y dónde se guarda. Una partida puede repartirse en varias ubicaciones con «+ ubicación».</p>
    <div class="grid g2"><div class="field"><label>Empleado que recibe</label><div id="rc_emp"></div></div><div class="field"><label for="rc_ref">Documento de referencia</label><input id="rc_ref" type="text" placeholder="Factura o remisión"></div></div>
    <div class="table-wrap mt"><table><thead><tr><th>Material</th><th class="num">Pendiente</th><th>Recibir</th><th>Ubicación</th><th></th></tr></thead><tbody id="rc_rows">${pend.map((l) => rowHtml(l, l.pending)).join("")}</tbody></table></div>`,
    onOpen: (ov) => {
      emp = employeePicker($("#rc_emp", ov));
      $("#rc_rows", ov).addEventListener("click", (e) => { const b = e.target.closest("[data-split]"); if (!b) return; const l = pend.find((x) => x.id === +b.dataset.split); b.closest("tr").insertAdjacentHTML("afterend", rowHtml(l, 0)); });
    },
    actions: [{ label: "Cancelar" }, { label: "Registrar entrada", cls: "primary", run: (ov) => post(`/api/purchase-orders/${po.id}/receive`, { token, staff_id: emp.value, reference: $("#rc_ref", ov).value,
      lines: $$("tr[data-row-line]", ov).map((tr) => ({ line_id: +tr.dataset.rowLine, qty: $("[data-line]", tr).value || 0, location_id: $("[data-rloc]", tr).value || null })) }) }] });
  if (res) toast(`Entrada registrada. ${res.status === "recibida" ? "Orden completa." : "Quedan partidas pendientes."}`, "ok");
  return res;
}

route(/^\/almacen\/(diario|cierre|pendientes|recepcion|devoluciones|herramientas|transferencias|movimientos|ubicaciones)$/, async (main, [tab], p) => {
  if (!canWh()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso a Almacén.</div>`; return; }
  const subs = { diario: "Todo lo que pasó en el almacén en el día seleccionado.", cierre: "Revisión y cierre de cada jornada. El cierre no impide seguir operando.",
    pendientes: "Compras que llegaron y aún no se cargan al inventario.", recepcion: "Órdenes de compra abiertas: registra lo que llega y dónde se guarda.",
    devoluciones: "Devoluciones de solicitudes, devoluciones directas y material separado por revisar.", herramientas: "Herramienta reutilizable entregada por solicitud y aún no devuelta.",
    transferencias: "Movimientos entre ubicaciones. La existencia total no cambia.", movimientos: "Historial completo. Los movimientos no se borran: se corrigen con una reversión autorizada.",
    ubicaciones: "Qué hay en cada rack, sección y caja." };
  main.innerHTML = whHead(tab, subs[tab]) + `<div id="c">${loading()}</div>`;
  const c = $("#c");
  if (tab === "diario") return dailyView(c, p);
  if (tab === "cierre") return closingView(c);
  if (tab === "pendientes") {
    const data = await api("/api/pending-loads");
    const hrs = 24;
    c.innerHTML = `<div class="alert info">Compras que llegaron y aún no se cargan completas al inventario. Mientras estén aquí, no existen en la existencia.</div>` +
      table([{ label: "OC", key: "folio" }, { label: "Ref. CONTPAQi", get: (x) => x.contpaqi_ref || "—" }, { label: "Proveedor", key: "supplier" }, { label: "Llegó", get: (x) => dt(x.arrived_at) },
        { label: "Horas esperando", num: true, html: (x) => `<b style="color:${x.hours_waiting > hrs ? "var(--bad)" : "inherit"}">${num(x.hours_waiting)}</b>` }, { label: "Pendiente", num: true, get: (x) => num(x.pending_qty) },
        { label: "Estatus", html: (x) => poBadge(x.status) }, { label: "", html: (x) => `<button class="btn sm primary" data-po="${x.id}">Registrar entrada</button>` }], data, { empty: "No hay compras pendientes de cargar." });
    $$("[data-po]", c).forEach((b) => (b.onclick = () => run(b, async () => { if (await receiveModal(await api(`/api/purchase-orders/${b.dataset.po}`))) router(); })));
  }
  if (tab === "recepcion") {
    const data = await api("/api/purchase-orders?status=abierta");
    c.innerHTML = table([{ label: "OC", key: "folio" }, { label: "Proveedor", key: "supplier" }, { label: "Proyecto", get: (x) => x.project_code || "—" }, { label: "Fecha estimada", html: (x) => `${d10(x.expected_date)} ${x.late ? '<span class="badge bad">Vencida</span>' : ""}` },
      { label: "Urgente", html: (x) => (x.urgent ? '<span class="badge bad">Urgente</span>' : "") }, { label: "Pendiente", num: true, get: (x) => num(x.pending_qty) },
      { label: "", html: (x) => `<button class="btn sm" data-arr="${x.id}">Marcar llegada</button> <button class="btn sm primary" data-po="${x.id}">Registrar entrada</button>` }], data, { empty: "No hay órdenes abiertas." });
    $$("[data-po]", c).forEach((b) => (b.onclick = () => run(b, async () => { if (await receiveModal(await api(`/api/purchase-orders/${b.dataset.po}`))) router(); })));
    $$("[data-arr]", c).forEach((b) => (b.onclick = () => run(b, async () => { await post(`/api/purchase-orders/${b.dataset.arr}/arrived`); toast("Marcada como llegada. Pasa a «Compras sin cargar».", "ok"); router(); })));
  }
  if (tab === "devoluciones") {
    const [data, dmg] = await Promise.all([api("/api/returns?status=pendiente"), can.perm("registrar_devoluciones") || can.perm("autorizar_ajustes") ? api("/api/warehouse/damaged") : []]);
    c.innerHTML = (can.perm("registrar_devoluciones") ? `<div class="row"><button class="btn primary" id="newret">${icon("plus")}Registrar devolución</button><span class="muted small">Para material retirado directamente del almacén.</span></div>` : "") +
      `<h2 class="mt">Devoluciones de solicitudes por recibir</h2>` + table([{ label: "Solicitud", html: (x) => `<a href="#/solicitudes/${x.request_id}">${esc(x.folio)}</a>` }, { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` },
      { label: "Estado", key: "condition" }, { label: "Devuelve", key: "requested_name" }, { label: "Fecha", get: (x) => dt(x.requested_at) }, { label: "", html: (x) => `<button class="btn sm primary" data-rt="${x.id}">Recibir</button>` }], data, { empty: "No hay devoluciones de solicitudes pendientes." }) +
      `<h2 class="mt">Material separado por revisar</h2><p class="muted small">Devuelto dañado, no reutilizable o pendiente de revisión. No cuenta como existencia utilizable.</p>` +
      table([{ label: "Folio", key: "folio" }, { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` }, { label: "Estado", html: (x) => `<span class="badge warn">${esc(x.condition)}</span>` },
        { label: "Devolvió", get: (x) => `${x.staff_name || "—"}${x.department ? " · " + x.department : ""}` }, { label: "Salida original", get: (x) => x.origin_folio || "—" }, { label: "Fecha", get: (x) => dt(x.created_at) },
        { label: "", html: (x) => `<button class="btn sm" data-ok="${x.id}">Reintegrar</button>${can.perm("autorizar_ajustes") ? ` <button class="btn sm danger" data-baja="${x.id}">Dar de baja</button>` : ""}` }], dmg, { empty: "No hay material separado." });
    if ($("#newret")) $("#newret").onclick = async () => { if (await returnModal()) router(); };
    $$("[data-rt]", c).forEach((b) => (b.onclick = () => run(b, async () => { await post(`/api/returns/${b.dataset.rt}/receive`); toast("Devolución recibida. Existencia actualizada.", "ok"); router(); })));
    $$("[data-ok]", c).forEach((b) => (b.onclick = async () => {
      const x = dmg.find((y) => y.id === +b.dataset.ok); let dst;
      const r = await modal({ title: `Reintegrar ${x.folio}`, body: `<p class="small">${esc(x.code)} · ${num(x.qty)} ${esc(x.unit)}. Regresa a la existencia disponible.</p><div id="rg_dst"></div><div class="field mt"><label for="rg_r">Resultado de la revisión *</label><input id="rg_r" type="text"></div>`,
        onOpen: (ov) => (dst = locationSelects($("#rg_dst", ov))),
        actions: [{ label: "Cancelar" }, { label: "Reintegrar", cls: "primary", run: (ov) => { if (!dst.value) { toast("Elige la ubicación.", "bad"); return false; } return post(`/api/warehouse/damaged/${x.id}/resolve`, { action: "reintegrar", location_id: dst.value.id, reason: $("#rg_r", ov).value }); } }] });
      if (r) { toast("Material reintegrado.", "ok"); router(); }
    }));
    $$("[data-baja]", c).forEach((b) => (b.onclick = async () => {
      const r = await modal({ title: "Dar de baja material separado", body: `<div class="field"><label for="bj_r">Motivo *</label><textarea id="bj_r"></textarea></div><p class="small muted">No cambia la existencia: este material nunca se sumó al inventario utilizable.</p>`,
        actions: [{ label: "Cancelar" }, { label: "Dar de baja", cls: "danger", run: (ov) => post(`/api/warehouse/damaged/${b.dataset.baja}/resolve`, { action: "baja", reason: $("#bj_r", ov).value }) }] });
      if (r) { toast("Baja registrada.", "ok"); router(); }
    }));
  }
  if (tab === "herramientas") {
    const data = await api("/api/tools-out");
    c.innerHTML = table([{ label: "Herramienta", get: (x) => `${x.code} · ${x.description}` }, { label: "La tiene", key: "holder" }, { label: "Cantidad", num: true, get: (x) => num(x.outstanding) },
      { label: "Entregada", get: (x) => dt(x.delivered_at) }, { label: "Solicitud", html: (x) => `<a href="#/solicitudes/${x.request_id}">${esc(x.folio)}</a>` }], data, { empty: "No hay herramientas fuera del almacén." });
  }
  if (tab === "transferencias") {
    const data = (await api("/api/movements" + qs({ type: "transferencia_ent", from: p.from, to: p.to }))).slice(0, 300);
    const outs = Object.fromEntries((await api("/api/movements" + qs({ type: "transferencia_sal", from: p.from, to: p.to }))).map((x) => [x.group_folio, x]));
    c.innerHTML = (can.perm("registrar_transferencias") ? `<div class="row"><div class="field" style="flex:1;max-width:520px"><label>Nueva transferencia: elige el material</label><div id="tr_mat"></div></div></div>` : "") +
      table([{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Folio", key: "group_folio" }, { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` },
        { label: "Origen", get: (x) => outs[x.group_folio]?.location_code || "Sin ubicar" }, { label: "Destino", get: (x) => x.location_code }, { label: "Responsable", get: (x) => x.employee_name || "—" }, { label: "Registró", key: "user_name" }, { label: "Observaciones", get: (x) => x.notes || "" }], data, { empty: "Aún no hay transferencias." });
    if ($("#tr_mat")) materialPicker($("#tr_mat"), { onPick: async (x) => transferModal(await api(`/api/materials/${x.id}`)) });
  }
  if (tab === "movimientos") movementsView(c, p);
  if (tab === "ubicaciones") {
    const all = await api("/api/locations?active=1");
    const uniq = (a) => [...new Set(a)];
    c.innerHTML = `<div class="filters"><div class="field"><label for="ur">Rack</label><select id="ur"><option value="">Todos</option>${uniq(all.map((l) => l.rack)).map((v) => `<option value="${v}">Rack ${v}</option>`).join("")}</select></div>
      <div class="field"><label for="us">Sección</label><select id="us"><option value="">Todas</option>${uniq(all.map((l) => l.section)).map((v) => `<option>${esc(v)}</option>`).join("")}</select></div>
      <div class="field"><label for="uo">Ocupación</label><select id="uo"><option value="">Todas</option><option value="1">Con material</option><option value="0">Vacías</option></select></div></div><div id="ut"></div>`;
    const draw = () => {
      const d = all.filter((l) => (!$("#ur").value || String(l.rack) === $("#ur").value) && (!$("#us").value || l.section === $("#us").value) && ($("#uo").value === "" || (l.materials > 0) === ($("#uo").value === "1")));
      $("#ut").innerHTML = table([{ label: "Código", html: (l) => `<b>${esc(l.code)}</b>` }, { label: "Rack", key: "rack" }, { label: "Sección", key: "section" }, { label: "Caja", key: "box" }, { label: "Materiales", num: true, key: "materials" }, { label: "Unidades", num: true, get: (l) => num(l.units) }], d, { onRow: true });
      bindRows($("#ut"), d, async (l) => {
        const [mats, movs] = await Promise.all([api("/api/materials" + qs({ location: l.code })), api("/api/movements" + qs({ location_id: l.id })).catch(() => [])]);
        modal({ title: `Ubicación ${l.code}`, wide: true, body: `<h3>Materiales guardados</h3>${table([{ label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "En esta ubicación", num: true, get: (m) => (m.locations_txt || "").split(" · ").find((t) => t.startsWith(l.code + ":"))?.split(": ")[1] || "0" }, { label: "Unidad", key: "unit" }], mats, { empty: "Vacía." })}
          <h3 class="mt">Últimos movimientos</h3>${table([{ label: "Fecha", get: (x) => dt(x.created_at) }, { label: "Folio", key: "folio" }, { label: "Tipo", html: (x) => movBadge(x.type) }, { label: "Material", key: "code" }, { label: "Cantidad", num: true, get: (x) => num(x.qty) }, { label: "Antes → después", get: (x) => `${num(x.loc_before)} → ${num(x.loc_after)}` }, { label: "Empleado", get: (x) => x.employee_name || "—" }], movs.slice(0, 50), { empty: "Sin movimientos." })}`, actions: [{ label: "Cerrar" }] });
      });
    };
    $$("select", c).forEach((x) => (x.onchange = draw)); draw();
  }
});

async function dailyView(c, p) {
  const day = p.date || today();
  const d = await api("/api/warehouse/daily" + qs({ date: day, staff_id: p.staff_id, department_id: p.department_id, location_id: p.location_id }));
  const k = d.counts;
  const kpi = (label, v, cls = "") => `<div class="card kpi"><span class="label">${label}</span><span class="value ${cls}">${num(v)}</span></div>`;
  const cl = d.closing;
  c.innerHTML = `<form class="card" id="df"><div class="grid g4"><div class="field"><label for="dd">Fecha</label><input id="dd" type="date" value="${day}" max="${today()}"></div>
      <div class="field"><label for="de">Empleado</label><select id="de">${opts(S.meta.employees || [], p.staff_id, { blank: "Todos" })}</select></div>
      <div class="field"><label for="dp">Departamento</label><select id="dp">${opts(S.meta.departments, p.department_id, { blank: "Todos" })}</select></div>
      <div class="field"><label for="dl">Ubicación</label><select id="dl">${opts(S.meta.locations || [], p.location_id, { blank: "Todas", label: "code" })}</select></div></div>
      <div class="row mt"><button class="btn" type="button" id="dx">${icon("xls")}Exportar reporte diario</button>${can.perm("cierres_diarios") ? `<a class="btn primary" href="#/almacen/cierre">Revisión y cierre del día</a>` : ""}
      ${cl ? `<span class="badge ${cl.status === "cerrado" ? "ok" : "warn"}">${cl.status === "cerrado" ? `Día cerrado por ${esc(cl.closed_name)} · ${dt(cl.closed_at)}` : `Reabierto: ${esc(cl.reopen_reason || "")}`}</span>` : `<span class="badge">Día sin cerrar</span>`}</div></form>
    <div class="grid g4 mt">${kpi("Entradas", k.entradas)}${kpi("Salidas", k.salidas)}${kpi("Devoluciones", k.devoluciones)}${kpi("Transferencias", k.transferencias)}
      ${kpi("Préstamos de herramienta", k.prestamos_herramienta)}${kpi("Devoluciones de herramienta", k.devoluciones_herramienta)}${kpi("Ajustes", k.ajustes)}${kpi("Pendientes", k.pendientes, k.pendientes ? "warn-txt" : "")}</div>
    <div class="card mt"><h2>Cantidades por material</h2><p class="muted small">Cada material en su propia unidad: no se suman piezas con metros o kilos.</p>${table([{ label: "Código", key: "code" }, { label: "Material", key: "description" }, { label: "Unidad", key: "unit" },
      { label: "Entradas", num: true, get: (x) => num(x.entradas) }, { label: "Salidas", num: true, get: (x) => num(x.salidas) }, { label: "Devoluciones", num: true, get: (x) => num(x.devoluciones) }, { label: "Ajustes", num: true, get: (x) => num(x.ajustes) }], d.per_material, { empty: "Sin movimientos en el día." })}</div>
    <div class="card mt"><h2>Movimientos del día</h2>${table([{ label: "Hora", get: (x) => x.created_at.slice(11, 16) }, { label: "Folio", key: "folio", cls: "nowrap" }, { label: "Tipo", html: (x) => movBadge(x.type) },
      { label: "Empleado", get: (x) => x.employee_name || "—" }, { label: "Departamento", get: (x) => x.department || "—" }, { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => num(x.qty) },
      { label: "Unidad", key: "unit" }, { label: "Ubicación", get: (x) => x.location_code || "Sin ubicar" }, { label: "Estatus", html: (x) => `<span class="badge ${x.status === "confirmado" ? "ok" : "warn"}">${esc(x.status)}</span>` }], d.movements, { empty: "Sin movimientos con esos filtros." })}</div>`;
  const go = () => (location.hash = "#/almacen/diario" + qs({ date: $("#dd").value, staff_id: $("#de").value, department_id: $("#dp").value, location_id: $("#dl").value }));
  $$("#df select, #df input").forEach((x) => (x.onchange = go));
  $("#dx").onclick = () => download("/api/export/diario" + qs({ date: day }));
}

async function closingView(c) {
  const [d, list] = await Promise.all([api("/api/warehouse/daily"), api("/api/warehouse/closings")]);
  const cl = d.closing, pend = d.pending;
  c.innerHTML = `<div class="grid g2"><form class="card" id="cf"><h2>Cierre de hoy · ${d10(d.day)}</h2>
      <dl class="detail-list"><dt>Entradas / salidas</dt><dd>${d.counts.entradas} / ${d.counts.salidas}</dd><dt>Devoluciones</dt><dd>${d.counts.devoluciones}</dd><dt>Transferencias</dt><dd>${d.counts.transferencias}</dd><dt>Ajustes</dt><dd>${d.counts.ajustes}</dd>
      <dt>Pendientes</dt><dd>${pend.compras_sin_cargar} compras sin cargar · ${pend.devoluciones_por_recibir} devoluciones por recibir · ${pend.material_separado} material separado · ${pend.solicitudes_por_entregar} solicitudes por entregar</dd></dl>
      ${cl && cl.status === "cerrado" ? `<div class="alert ok mt">Cerrado por ${esc(cl.closed_name)} el ${dt(cl.closed_at)}.</div>` : `<div class="field mt"><label for="ci">Incidencias</label><textarea id="ci" rows="2" placeholder="Faltantes, daños, diferencias…"></textarea></div>
      <div class="field mt"><label for="cn">Observaciones</label><textarea id="cn" rows="2"></textarea></div>${can.perm("cierres_diarios") ? `<button class="btn primary mt" type="submit">Registrar cierre del día</button>` : ""}`}</form>
    <div class="card"><h2>Cierres anteriores</h2>${table([{ label: "Día", get: (x) => d10(x.day) }, { label: "Cerró", key: "closed_name" }, { label: "Hora", get: (x) => dt(x.closed_at) }, { label: "Pendientes", num: true, key: "pending" },
      { label: "Incidencias", get: (x) => x.incidents || "—" }, { label: "Estatus", html: (x) => `<span class="badge ${x.status === "cerrado" ? "ok" : "warn"}">${esc(x.status)}</span>${x.reopen_reason ? ` <span class="small muted">${esc(x.reopen_reason)}</span>` : ""}` },
      { label: "", html: (x) => (x.status === "cerrado" && can.perm("autorizar_ajustes") ? `<button class="btn sm" data-reopen="${x.day}">Reabrir</button>` : "") }], list, { empty: "Aún no hay cierres." })}</div></div>`;
  if ($("#cf button")) $("#cf").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => {
    if (!(await confirmBox("Cerrar el día", "Se guarda el resumen del día. Podrás seguir registrando movimientos si hace falta.", "Cerrar día"))) return;
    await post("/api/warehouse/daily-closing", { incidents: $("#ci").value, notes: $("#cn").value }); toast("Cierre del día registrado.", "ok"); router();
  }); };
  $$("[data-reopen]", c).forEach((b) => (b.onclick = async () => {
    const reason = await modal({ title: "Reabrir día", body: `<div class="field"><label for="rz2">Motivo *</label><textarea id="rz2"></textarea></div>`, actions: [{ label: "Cancelar" }, { label: "Reabrir", cls: "primary", run: (ov) => $("#rz2", ov).value.trim() || false }] });
    if (reason) run(b, async () => { await post(`/api/warehouse/daily-closing/${b.dataset.reopen}/reopen`, { reason }); toast("Día reabierto.", "ok"); router(); });
  }));
}

async function movementsView(c, p) {
  const locs = S.meta.locations || [], uniq = (a) => [...new Set(a)];
  c.innerHTML = `<form class="card" id="mvf"><div class="grid g4"><div class="field"><label for="mq">Material o folio</label><input id="mq" type="search" value="${esc(p.q || "")}"></div>
    <div class="field"><label for="mt2">Tipo de movimiento</label><select id="mt2"><option value="">Todos</option>${Object.entries(MOV_LABEL).map(([k, v]) => `<option value="${k}" ${p.type === k ? "selected" : ""}>${v}</option>`).join("")}</select></div>
    <div class="field"><label for="me">Empleado</label><select id="me">${opts(S.meta.employees || [], p.staff_id, { blank: "Todos" })}</select></div>
    <div class="field"><label for="md">Departamento</label><select id="md">${opts(S.meta.departments, p.department_id, { blank: "Todos" })}</select></div>
    <div class="field"><label for="mf">Desde</label><input id="mf" type="date" value="${esc(p.from || "")}"></div><div class="field"><label for="mto">Hasta</label><input id="mto" type="date" value="${esc(p.to || "")}"></div>
    <div class="field"><label for="mr">Rack</label><select id="mr"><option value="">Todos</option>${uniq(locs.map((l) => l.rack)).map((v) => `<option value="${v}">Rack ${v}</option>`).join("")}</select></div>
    <div class="field"><label for="ms_">Sección</label><select id="ms_"><option value="">Todas</option>${uniq(locs.map((l) => l.section)).map((v) => `<option>${esc(v)}</option>`).join("")}</select></div>
    <div class="field"><label for="mb">Caja</label><select id="mb"><option value="">Todas</option>${uniq(locs.map((l) => l.box)).sort((a, b) => a - b).map((v) => `<option>${v}</option>`).join("")}</select></div>
    <div class="field"><label for="mp">Proyecto</label><select id="mp">${opts(S.meta.projects, p.project_id, { blank: "Todos", label: (x) => x.code })}</select></div></div>
    <div class="row mt"><button class="btn" type="button" id="mx">${icon("xls")}Exportar Excel</button><a class="btn ghost" href="#/almacen/movimientos">Limpiar filtros</a><b id="mcnt"></b></div></form><div id="mtbl">${loading()}</div>`;
  const f = () => ({ q: $("#mq").value.trim(), type: $("#mt2").value, staff_id: $("#me").value, department_id: $("#md").value, from: $("#mf").value, to: $("#mto").value, rack: $("#mr").value, section: $("#ms_").value, box: $("#mb").value, project_id: $("#mp").value });
  const load = async () => {
    const data = await api("/api/movements" + qs(f()));
    const cols = [{ label: "Fecha", get: (x) => d10(x.created_at), cls: "nowrap" }, { label: "Hora", get: (x) => x.created_at.slice(11, 16) }, { label: "Folio", key: "folio", cls: "nowrap" }, { label: "Tipo", html: (x) => movBadge(x.type) },
      { label: "Código", key: "code" }, { label: "No. parte", get: (x) => x.part_number || "—", cls: "hide-sm" }, { label: "Descripción", key: "description", cls: "hide-sm" }, { label: "Cantidad", num: true, get: (x) => num(x.qty) }, { label: "Unidad", key: "unit", cls: "hide-sm" },
      { label: "Ubicación", get: (x) => x.location_code || "—" }, { label: "Ubic. antes → después", get: (x) => (x.loc_before == null ? "—" : `${num(x.loc_before)} → ${num(x.loc_after)}`), cls: "hide-sm" },
      { label: "Total después", num: true, get: (x) => num(x.stock_after) }, { label: "Empleado", get: (x) => x.employee_name || "—" }, { label: "Departamento", get: (x) => x.department || "—", cls: "hide-sm" },
      { label: "Registró", key: "user_name", cls: "hide-sm" }, { label: "Referencia", get: (x) => x.request_folio || x.reference || x.group_folio || "—", cls: "hide-sm" }, { label: "Observaciones", get: (x) => x.notes || "", cls: "hide-sm" },
      { label: "Evidencia", html: (x) => (x.photo ? `<button class="btn sm ghost" data-zoom="${esc(x.photo)}" title="Foto de evidencia del movimiento">Ver foto</button>` : "") },
      { label: "Estatus", html: (x) => (x.status === "confirmado" ? "" : `<span class="badge warn">${esc(x.status)}</span>`) }];
    if (can.cost()) cols.push({ label: "Costo", num: true, get: (x) => money(x.total_cost) });
    if (can.perm("autorizar_ajustes")) cols.push({ label: "", html: (x) => (x.status === "confirmado" && ["entrada", "salida", "devolucion", "ajuste_pos", "ajuste_neg", "carga_inicial"].includes(x.type) && !x.request_id && !x.po_line_id && !x.count_id ? `<button class="btn sm ghost" data-rev="${x.id}">Revertir</button>` : "") });
    const shown = data.slice(0, 500);
    $("#mtbl").innerHTML = table(cols, shown, { empty: "Sin movimientos con esos filtros." }) + (data.length > 500 ? `<p class="muted small">Se muestran 500 de ${data.length}. Exporta a Excel para verlos todos.</p>` : "");
    $("#mcnt").textContent = `${num(data.length)} movimiento(s)`;
    bindZoom($("#mtbl"));
    $$("[data-rev]").forEach((b) => (b.onclick = async () => {
      const x = shown.find((y) => y.id === +b.dataset.rev);
      const r = await modal({ title: `Revertir ${x.folio}`, body: `<p class="small">Se registra un movimiento contrario de ${num(x.qty)} ${esc(x.unit)} en ${esc(x.location_code || "Sin ubicar")}. El original se conserva marcado como revertido.</p><div class="field"><label for="rv">Motivo *</label><textarea id="rv"></textarea></div>`,
        actions: [{ label: "Cancelar" }, { label: "Revertir", cls: "danger", run: (ov) => post(`/api/movements/${x.id}/reverse`, { reason: $("#rv", ov).value }) }] });
      if (r) { toast(`Reversión ${r.folio} registrada.`, "ok"); load(); }
    }));
  };
  let t;
  $("#mvf").addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 300); });
  $("#mx").onclick = () => download("/api/export/movimientos" + qs(f()));
  await load();
}

// ================================================================ HERRAMIENTAS
const TST = { disponible: ["Disponible", "ok"], prestada: ["Prestada", "info"], bajo_resguardo: ["Bajo resguardo", "info"], devolucion_vencida: ["Devolución vencida", "bad"],
  pendiente_revision: ["Pendiente de revisión", "warn"], en_mantenimiento: ["En mantenimiento", "warn"], danada: ["Dañada", "bad"], extraviada: ["Extraviada", "bad"], baja_autorizada: ["Baja autorizada", ""] };
const toolBadge = (t) => { const x = TST[t.status_view || t.status]; return `<span class="badge ${x[1]}">${x[0]}</span>`; };
const toolTabs = () => [["#/herramientas", "Catálogo"], ["#/herramientas/disponibles", "Disponibles"], ...(can.perm("registrar_prestamos") ? [["#/herramientas/prestamo", "Registrar préstamo"]] : []),
  ["#/herramientas/campo", "Prestadas en campo"], ["#/herramientas/resguardos", "Resguardos por empleado"], ...(can.perm("registrar_prestamos") ? [["#/herramientas/devolucion", "Registrar devolución"]] : []),
  ["#/herramientas/mantenimiento", "En mantenimiento"], ["#/herramientas/danadas", "Dañadas"], ["#/herramientas/extraviadas", "Extraviadas"], ["#/herramientas/historial", "Historial"]];
const toolThumb = (t) => (t.photo ? `<button class="thumb-btn" data-zoom="${esc(t.photo)}"><img src="/fotos/${esc(t.photo)}" alt="" style="width:40px;height:40px"></button>` : `<span class="thumb none">—</span>`);

async function toolForm(t = {}) {
  const C = S.meta.catalog || {}; let loc; const token = formToken();
  const r = await modal({ title: t.id ? `Editar ${t.code}` : "Nueva herramienta", wide: true, body: `<div class="form-grid">
    ${t.id ? "" : `<div class="field"><label for="h_code">Código de activo</label><input id="h_code" type="text" placeholder="Se asigna solo si lo dejas vacío"></div>
    <div class="field"><label for="h_qty">Cantidad de piezas iguales</label><input id="h_qty" type="number" min="1" max="100" value="1"><span class="hint">Cada pieza recibe su propio código (TAL-01-01, TAL-01-02…).</span></div>`}
    <div class="field full"><label for="h_name">Nombre *</label><input id="h_name" type="text" value="${esc(t.name || "")}"></div>
    <div class="field"><label for="h_brand">Marca</label><input id="h_brand" list="h_brands" value="${esc(t.brand || "")}"><datalist id="h_brands">${(C.marcas || []).map((x) => `<option value="${esc(x.name)}">`).join("")}</datalist></div>
    <div class="field"><label for="h_model">Modelo</label><input id="h_model" value="${esc(t.model || "")}"></div>
    <div class="field"><label for="h_serial">Número de serie</label><input id="h_serial" value="${esc(t.serial || "")}"></div>
    <div class="field"><label for="h_cond">Estado físico</label><select id="h_cond">${opts(C.estados_fisicos || [], t.condition || "Buen estado", { value: "name", blank: "—" })}</select></div>
    <div class="field full"><label for="h_desc">Descripción</label><input id="h_desc" value="${esc(t.description || "")}"></div>
    <div class="field full"><label for="h_specs">Especificaciones</label><textarea id="h_specs" rows="2">${esc(t.specs || "")}</textarea></div>
    <div class="field full"><label for="h_acc">Accesorios</label><input id="h_acc" value="${esc(t.accessories || "")}" placeholder="Baterías, cargador, estuche…"></div>
    <div class="field full"><label>Ubicación (rack, sección y caja)</label><div id="h_loc"></div></div>
    <div class="field full"><label for="h_notes">Observaciones</label><textarea id="h_notes" rows="2">${esc(t.notes || "")}</textarea></div></div>`,
    onOpen: (ov) => (loc = locationSelects($("#h_loc", ov), { selected: t.location_code || "" })),
    actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
      const v = (id) => $(id, ov)?.value;
      const b = { name: v("#h_name"), brand: v("#h_brand"), model: v("#h_model"), serial: v("#h_serial"), condition: v("#h_cond"), description: v("#h_desc"), specs: v("#h_specs"),
        accessories: v("#h_acc"), notes: v("#h_notes"), location_id: loc.value?.id || null };
      return t.id ? put(`/api/tools/${t.id}`, b) : post("/api/tools", { ...b, token, code: v("#h_code"), quantity: v("#h_qty") });
    } }] });
  if (r) { toast("Herramienta guardada.", "ok"); location.hash = t.id ? `#/herramientas/${t.id}` : (r.ids.length > 1 ? "#/herramientas" : `#/herramientas/${r.ids[0]}`); router(); }
}

async function loanModal(pre = {}) {
  const token = formToken(), C = S.meta.catalog || {};
  const avail = await api("/api/tools?status=disponible");
  if (!avail.length) { toast("No hay herramientas disponibles.", "bad"); return; }
  let emp;
  const due = new Date(Date.now() + 3 * 864e5 - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  const res = await modal({ title: "Registrar préstamo de herramienta", wide: true, body: `<div class="grid g2"><div class="field"><label>Fecha y hora de salida</label><output>${nowTxt()}</output></div><div class="field"><label>Registra</label><output>${esc(S.me.name)}</output></div></div>
    <div class="grid g2 mt"><div class="field"><label>Empleado responsable *</label><div id="l_emp"></div></div><div class="field"><label>Departamento</label><output id="l_dept">—</output></div></div>
    <div class="field mt"><label for="l_tool">Herramienta *</label><select id="l_tool">${avail.map((t) => `<option value="${t.id}" ${t.id === pre.tool_id ? "selected" : ""}>${esc(t.code)} · ${esc(t.name)}${t.serial ? " · Serie " + esc(t.serial) : ""}${t.location_code ? " · " + esc(t.location_code) : ""}</option>`).join("")}</select></div>
    <div id="l_card" class="mt"></div>
    <div class="grid g3 mt"><div class="field"><label for="l_type">Tipo</label><select id="l_type"><option value="prestamo">Préstamo en campo</option><option value="resguardo">Bajo resguardo</option></select></div>
      <div class="field"><label for="l_due">Fecha prevista de devolución</label><input id="l_due" type="date" value="${due}" min="${today()}"></div>
      <div class="field"><label for="l_cond">Estado al entregar</label><select id="l_cond">${opts(C.estados_fisicos || [], "Buen estado", { value: "name" })}</select></div></div>
    <div class="grid g2 mt"><div class="field"><label for="l_acc">Accesorios entregados</label><input id="l_acc" type="text"></div><div class="field"><label for="l_ph">Evidencia fotográfica (opcional)</label><input id="l_ph" type="file" accept="image/*"></div></div>
    <div class="field mt"><label for="l_notes">Observaciones</label><input id="l_notes" type="text"></div>`,
    onOpen: (ov) => {
      emp = employeePicker($("#l_emp", ov), { onPick: (e) => ($("#l_dept", ov).textContent = e ? e.department || "—" : "—") });
      const show = () => { const t = avail.find((x) => String(x.id) === $("#l_tool", ov).value); $("#l_acc", ov).value = t.accessories || "";
        $("#l_card", ov).innerHTML = `<div class="mat-card">${t.photo ? `<img src="/fotos/${esc(t.photo)}" alt="" style="width:72px;height:72px;object-fit:cover;border-radius:6px">` : `<div class="thumb-btn">${noPhoto("Sin imagen")}</div>`}<div><b>${esc(t.code)}</b> · ${esc(t.name)}<div class="small muted">${esc([t.brand, t.model, t.serial ? "Serie " + t.serial : ""].filter(Boolean).join(" · "))} · Origen: ${esc(t.location_code || "Sin ubicación")}</div></div></div>`; };
      $("#l_tool", ov).onchange = show; show();
      $("#l_type", ov).onchange = () => ($("#l_due", ov).required = $("#l_type", ov).value === "prestamo");
    },
    actions: [{ label: "Cancelar" }, { label: "Registrar préstamo", cls: "primary", run: async (ov) => {
      if (!emp.value) { toast("Selecciona al empleado responsable.", "bad"); return false; }
      return post("/api/tool-loans", { token, tool_id: +$("#l_tool", ov).value, staff_id: emp.value, loan_type: $("#l_type", ov).value, due_date: $("#l_due", ov).value,
        condition: $("#l_cond", ov).value, accessories: $("#l_acc", ov).value, notes: $("#l_notes", ov).value, photo: await photoField($("#l_ph", ov)) });
    } }] });
  if (res) { toast(`Préstamo ${res.folio} registrado.`, "ok"); router(); }
}

async function toolReturnModal(loan) {
  const token = formToken(), C = S.meta.catalog || {}; let loc, emp;
  const res = await modal({ title: `Devolución · ${loan.code}`, wide: true, body: `<p class="small">${esc(loan.name)} · Préstamo ${esc(loan.folio)} a <b>${esc(loan.staff_name)}</b> desde ${dt(loan.loaned_at)}${loan.overdue ? ' <span class="badge bad">Vencida</span>' : ""}</p>
    <div class="grid g2"><div class="field"><label>Empleado que devuelve</label><div id="d_emp"></div><span class="hint">Si lo devuelve otra persona.</span></div><div class="field"><label for="d_cond">Estado físico *</label><select id="d_cond">${opts(C.estados_fisicos || [], "Buen estado", { value: "name" })}</select></div></div>
    <div class="grid g2 mt"><div class="field"><label for="d_acc">Accesorios devueltos</label><input id="d_acc" value="${esc(loan.accessories_out || "")}"></div><div class="field"><label for="d_ph">Evidencia fotográfica</label><input id="d_ph" type="file" accept="image/*"></div></div>
    <h3 class="mt">Ubicación de destino</h3><div id="d_loc"></div>
    <label class="check mt"><input id="d_mnt" type="checkbox"> Enviar a mantenimiento</label>
    <div class="field mt"><label for="d_notes">Observaciones</label><input id="d_notes"></div>
    <p class="small muted">En buen estado regresa a Disponible. Dañada queda como Dañada; «Pendiente de revisión» queda separada.</p>`,
    onOpen: (ov) => { loc = locationSelects($("#d_loc", ov), { selected: loan.location_code || "" }); emp = employeePicker($("#d_emp", ov), { selected: loan.staff_id }); },
    actions: [{ label: "Cancelar" }, { label: "Registrar devolución", cls: "primary", run: async (ov) => post(`/api/tool-loans/${loan.id}/return`, { token, staff_id: emp.value, condition: $("#d_cond", ov).value,
      accessories: $("#d_acc", ov).value, location_id: loc.value?.id || null, to_maintenance: $("#d_mnt", ov).checked, notes: $("#d_notes", ov).value, photo: await photoField($("#d_ph", ov)) }) }] });
  if (res) { toast("Devolución registrada.", "ok"); router(); }
}

route(/^\/herramientas(?:\/(disponibles|prestamo|campo|resguardos|devolucion|mantenimiento|danadas|extraviadas|historial))?$/, async (main, [tab], p) => {
  tab = tab || "catalogo";
  const cur = tab === "catalogo" ? "#/herramientas" : `#/herramientas/${tab}`;
  const subs = { catalogo: "Cada herramienta con su código de activo, foto, estatus y ubicación.", disponibles: "Listas para prestar.", prestamo: "Entrega una herramienta a un empleado.",
    campo: "Herramientas fuera del almacén. En rojo las de devolución vencida.", resguardos: "Qué tiene asignado cada empleado.", devolucion: "Recibe una herramienta prestada.",
    mantenimiento: "En reparación o mantenimiento.", danadas: "Dañadas o pendientes de revisión.", extraviadas: "Reportadas como extraviadas.", historial: "Todos los préstamos y devoluciones." };
  main.innerHTML = head("Herramientas", subs[tab], can.perm("admin_herramientas") && tab === "catalogo" ? `<button class="btn" id="tlbl" disabled>${icon("print")}Etiquetas QR</button><button class="btn primary" id="tnew">${icon("plus")}Nueva herramienta</button>` : "") + tabs(toolTabs(), cur) + `<div id="c">${loading()}</div>`;
  const c = $("#c");
  const cols = (extra = []) => [{ label: "", html: toolThumb }, { label: "Código", key: "code", cls: "nowrap" }, { label: "Herramienta", get: (t) => [t.name, t.brand, t.model].filter(Boolean).join(" · ") },
    { label: "Serie", get: (t) => t.serial || "—", cls: "hide-sm" }, { label: "Ubicación", html: (t) => esc(t.location_code || "—") + pendBadge(t.pending) }, { label: "Estatus", html: toolBadge }, ...extra];
  const list = async (status, extra = [], emptyTxt) => {
    const data = await api("/api/tools" + qs({ status, q: p.q }));
    c.innerHTML = `<div class="row"><input id="tq" type="search" placeholder="Buscar por código, nombre, serie o marca" value="${esc(p.q || "")}" style="max-width:420px"><b class="muted small">${num(data.length)} herramienta(s)</b></div><div class="mt">${table(cols(extra), data, { onRow: true, empty: emptyTxt || "No hay herramientas." })}</div>`;
    bindRows(c, data, (t) => (location.hash = `#/herramientas/${t.id}`)); bindZoom(c);
    let tm; $("#tq").oninput = () => { clearTimeout(tm); tm = setTimeout(() => { history.replaceState(null, "", cur + qs({ q: $("#tq").value })); p.q = $("#tq").value; list(status, extra, emptyTxt); }, 300); };
    return data;
  };
  if (tab === "catalogo") {
    const data = await list("", [{ label: "Responsable", get: (t) => t.holder || "—" }, { label: "", html: (t) => `<input type="checkbox" data-tp="${t.id}" aria-label="Etiqueta de ${esc(t.code)}">` }], "Aún no hay herramientas. Agrégalas con «Nueva herramienta».");
    const picked = new Set();
    $$("[data-tp]").forEach((x) => (x.onchange = () => { x.checked ? picked.add(x.dataset.tp) : picked.delete(x.dataset.tp); if ($("#tlbl")) $("#tlbl").disabled = !picked.size; }));
    if ($("#tnew")) $("#tnew").onclick = () => toolForm();
    if ($("#tlbl")) $("#tlbl").onclick = () => window.open("/api/labels/tools?ids=" + [...picked].join(","), "_blank", "noopener");
  }
  if (tab === "disponibles") await list("disponible", can.perm("registrar_prestamos") ? [{ label: "", html: (t) => `<button class="btn sm primary" data-loan="${t.id}">Prestar</button>` }] : []);
  if (tab === "mantenimiento") await list("en_mantenimiento");
  if (tab === "extraviadas") await list("extraviada");
  if (tab === "danadas") { const a = await api("/api/tools?status=danada"), b = await api("/api/tools?status=pendiente_revision"); const d = [...a, ...b];
    c.innerHTML = table(cols(), d, { onRow: true, empty: "No hay herramientas dañadas ni pendientes de revisión." }); bindRows(c, d, (t) => (location.hash = `#/herramientas/${t.id}`)); bindZoom(c); }
  if (tab === "prestamo") { c.innerHTML = `<div class="card"><p>Registra la salida de una herramienta a un empleado. Solo aparecen las disponibles.</p><button class="btn primary" id="newloan">${icon("plus")}Registrar préstamo</button></div>`; $("#newloan").onclick = () => loanModal(); if (p.tool) loanModal({ tool_id: +p.tool }); }
  if (["campo", "devolucion", "historial"].includes(tab)) {
    const data = await api("/api/tool-loans" + qs({ open: tab === "historial" ? "" : "1" }));
    const lcols = [{ label: "", html: (l) => (l.tool_photo ? `<button class="thumb-btn" data-zoom="${esc(l.tool_photo)}"><img src="/fotos/${esc(l.tool_photo)}" alt="" style="width:40px;height:40px"></button>` : "") },
      { label: "Código", key: "code" }, { label: "Herramienta", key: "name" }, { label: "Responsable", key: "staff_name" }, { label: "Departamento", get: (l) => l.department || "—" },
      { label: "Salida", get: (l) => dt(l.loaned_at), cls: "nowrap" }, { label: "Devolución prevista", html: (l) => `${l.due_date ? d10(l.due_date) : "—"} ${l.overdue ? '<span class="badge bad">Vencida</span>' : ""}` },
      ...(tab === "historial" ? [{ label: "Devuelta", get: (l) => (l.returned_at ? dt(l.returned_at) : "—") }, { label: "Estatus", html: (l) => `<span class="badge ${l.status === "abierto" ? "info" : l.status === "devuelto" ? "ok" : "bad"}">${esc(l.status)}</span>` }]
        : [{ label: "Días", num: true, html: (l) => `<b style="color:${l.overdue ? "var(--bad)" : "inherit"}">${num(l.days_out)}</b>` }, { label: "Origen", get: (l) => l.location_code || "—" }]),
      { label: "Tipo", get: (l) => (l.loan_type === "resguardo" ? "Resguardo" : "Préstamo") },
      ...(tab !== "historial" && can.perm("registrar_prestamos") ? [{ label: "", html: (l) => `<button class="btn sm primary" data-ret="${l.id}">Recibir</button>` }] : [])];
    c.innerHTML = (tab === "campo" && data.some((l) => l.overdue) ? `<div class="alert bad">${data.filter((l) => l.overdue).length} herramienta(s) con devolución vencida.</div>` : "") + table(lcols, data, { empty: tab === "historial" ? "Sin préstamos registrados." : "No hay herramientas fuera." });
    bindZoom(c); $$("[data-ret]", c).forEach((b) => (b.onclick = () => toolReturnModal(data.find((l) => l.id === +b.dataset.ret))));
  }
  if (tab === "resguardos") {
    const data = await api("/api/tool-loans?open=1");
    const by = {}; data.forEach((l) => (by[l.staff_name] ||= []).push(l));
    c.innerHTML = Object.keys(by).length ? Object.entries(by).sort().map(([n, ls]) => `<div class="card mt"><h2>${esc(n)} <span class="muted small">· ${esc(ls[0].department || "")} · ${ls.length} herramienta(s)</span></h2>${table([{ label: "Código", key: "code" }, { label: "Herramienta", key: "name" },
      { label: "Desde", get: (l) => dt(l.loaned_at) }, { label: "Tipo", get: (l) => (l.loan_type === "resguardo" ? "Resguardo" : "Préstamo") }, { label: "Devolución", html: (l) => `${l.due_date ? d10(l.due_date) : "—"} ${l.overdue ? '<span class="badge bad">Vencida</span>' : ""}` }], ls)}</div>`).join("") : emptyState("Nadie tiene herramientas bajo resguardo.");
  }
  $$("[data-loan]", c).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); loanModal({ tool_id: +b.dataset.loan }); }));
});

route(/^\/herramientas\/(\d+)$/, async (main, [id]) => {
  const t = await api(`/api/tools/${id}`);
  const row = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
  const canAdm = can.perm("admin_herramientas"), canLoan = can.perm("registrar_prestamos");
  const open = t.loans.find((l) => l.status === "abierto");
  main.innerHTML = head(`${t.code} · ${t.name}`, `${toolBadge(t)}${pendBadge(t.pending)}${t.holder ? ` · ${esc(t.holder)} (${esc(t.holder_department || "")})` : ""}`,
    `${t.status === "disponible" && canLoan ? `<a class="btn primary" href="#/herramientas/prestamo?tool=${t.id}">Prestar</a>` : ""}${open && canLoan ? `<button class="btn primary" id="ret">Registrar devolución</button>` : ""}
     ${canAdm && t.status !== "baja_autorizada" ? `<button class="btn" id="st">Cambiar estatus</button><button class="btn" id="ed">Editar</button>` : ""}`, `<a href="#/herramientas">Herramientas</a> / ${esc(t.code)}`) +
    (t.pending.length ? `<div class="alert warn"><b>Ubicación provisional, pendiente de validar.</b> Se asignó de forma temporal; al cambiarla en «Editar» se toma como la real.${canAdm ? ` <button class="btn sm" id="tval">Validar ubicación</button>` : ""}</div>` : "") +
    `<div class="grid g3"><div class="card"><h2>Fotografía</h2>${t.photo ? `<button class="photo-main" data-zoom="${esc(t.photo)}"><img src="/fotos/${esc(t.photo)}" alt="Fotografía de ${esc(t.name)}"></button>` : noPhoto()}
      ${canAdm ? `<label class="btn sm mt">${icon("plus")}Subir fotografía<input type="file" accept="image/*" id="tph" class="sr-only"></label>` : ""}</div>
     <div class="card"><h2>Datos</h2><dl class="detail-list">${row("Código", `<b>${esc(t.code)}</b>`)}${row("Marca / modelo", esc([t.brand, t.model].filter(Boolean).join(" · ") || "—"))}${row("Número de serie", esc(t.serial || "—"))}
      ${row("Descripción", esc(t.description || "—"))}${row("Especificaciones", `<span class="pre">${esc(t.specs || "—")}</span>`)}${row("Accesorios", esc(t.accessories || "—"))}${row("Estado físico", esc(t.condition || "—"))}
      ${row("Ubicación", esc(t.location_code ? `${t.location_code} · Rack ${t.rack}, sección ${t.section}, caja ${t.box}` : "—"))}${row("Observaciones", esc(t.notes || "—"))}</dl></div>
     <div class="card"><h2>Código QR</h2><img class="qr" src="/api/tools/${t.id}/qr.svg" alt="QR de ${esc(t.code)}"><p class="small muted">Abre esta ficha al escanearlo.</p><button class="btn sm" id="tlb">${icon("print")}Imprimir etiqueta</button></div></div>
    <div class="card mt"><h2>Préstamos</h2>${table([{ label: "Folio", key: "folio" }, { label: "Responsable", key: "staff_name" }, { label: "Departamento", get: (l) => l.department || "—" }, { label: "Salida", get: (l) => dt(l.loaned_at) },
      { label: "Prevista", get: (l) => (l.due_date ? d10(l.due_date) : "—") }, { label: "Devuelta", get: (l) => (l.returned_at ? dt(l.returned_at) : "—") }, { label: "Estado al salir / regresar", get: (l) => `${l.condition_out || "—"} / ${l.condition_in || "—"}` },
      { label: "Estatus", key: "status" }], t.loans, { empty: "Sin préstamos." })}</div>
    <div class="card mt"><h2>Historial</h2>${table([{ label: "Fecha", get: (e) => dt(e.created_at) }, { label: "Evento", key: "kind" }, { label: "Detalle", key: "detail" }, { label: "Empleado", get: (e) => e.staff_name || "—" }, { label: "Registró", key: "user_name" }], t.events)}</div>`;
  bindZoom(main);
  $("#tlb").onclick = () => window.open(`/api/labels/tools?ids=${t.id}`, "_blank", "noopener");
  if ($("#tval")) $("#tval").onclick = () => run($("#tval"), async () => { await post(`/api/tools/${t.id}/validate`, { fields: ["ubicacion"] }); toast("Ubicación validada.", "ok"); router(); });
  if ($("#ed")) $("#ed").onclick = () => toolForm(t);
  if ($("#ret")) $("#ret").onclick = () => toolReturnModal({ ...open, code: t.code, name: t.name, location_code: t.location_code, overdue: t.overdue });
  if ($("#tph")) $("#tph").onchange = (e) => run(null, async () => { const fd = new FormData(); fd.append("photo", await shrinkImage(e.target.files[0])); await api(`/api/tools/${t.id}/photo`, { method: "POST", body: fd }); toast("Fotografía guardada.", "ok"); router(); });
  if ($("#st")) $("#st").onclick = async () => {
    const r = await modal({ title: `Cambiar estatus · ${t.code}`, body: `<div class="field"><label for="ns">Nuevo estatus</label><select id="ns">${["disponible", "en_mantenimiento", "pendiente_revision", "danada", "extraviada", "baja_autorizada"].map((k) => `<option value="${k}">${TST[k][0]}</option>`).join("")}</select></div>
      <div class="field mt"><label for="nr">Motivo *</label><textarea id="nr"></textarea></div><p class="small muted">La baja requiere autorización. Si está prestada, solo se puede marcar como extraviada.</p>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => post(`/api/tools/${t.id}/status`, { status: $("#ns", ov).value, notes: $("#nr", ov).value }) }] });
    if (r) { toast("Estatus actualizado.", "ok"); router(); }
  };
});

// ================================================================ COMPRAS
const buyTabs = () => [["#/compras", "Órdenes de compra"], ["#/compras/reabasto", "Reabasto (mínimos)"], ["#/compras/proveedores", "Proveedores"], ...(can.cost() ? [["#/compras/cotizaciones", "Cotizaciones"]] : [])];
route(/^\/compras$/, async (main, _m, p) => {
  main.innerHTML = head("Compras", "Órdenes de compra, seguimiento de entregas y fechas de recepción.",
    `<button class="btn" id="xls">${icon("xls")}Exportar Excel</button>${can.buy() ? `<a class="btn primary" href="#/compras/nueva">${icon("plus")}Nueva orden</a>` : ""}`) + tabs(buyTabs(), "#/compras") +
    `<div class="filters"><div class="field"><label for="ps">Estatus</label><select id="ps"><option value="">Todas</option><option value="pendientes" ${p.status === "pendientes" ? "selected" : ""}>Con pendientes</option>
      ${Object.entries(PO_LABEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></div>
      <div class="field"><label for="pp">Proyecto</label><select id="pp">${opts(S.meta.projects, "", { blank: "Todos", label: (x) => x.code })}</select></div></div><div id="tbl">${loading()}</div>`;
  const load = async () => {
    const data = await api("/api/purchase-orders" + qs({ status: $("#ps").value, project_id: $("#pp").value }));
    const cols = [{ label: "OC", key: "folio", cls: "nowrap" }, { label: "Fecha", get: (x) => d10(x.created_at) }, { label: "Proveedor", key: "supplier" }, { label: "Proyecto", get: (x) => x.project_code || "—" },
      { label: "Urgente", html: (x) => (x.urgent ? '<span class="badge bad">Urgente</span>' : "") }, { label: "Estimada", html: (x) => `${d10(x.expected_date)}${x.late ? ' <span class="badge bad">Vencida</span>' : ""}` },
      { label: "Recepción real", get: (x) => d10(x.received_at) }, { label: "Pendiente", num: true, get: (x) => num(x.pending_qty) }, { label: "Estatus", html: (x) => poBadge(x.status) }];
    if (can.cost()) cols.push({ label: "Total", num: true, get: (x) => money(x.total) });
    $("#tbl").innerHTML = table(cols, data, { onRow: true, empty: "No hay órdenes con esos filtros." });
    bindRows($("#tbl"), data, (x) => (location.hash = `#/compras/${x.id}`));
  };
  $("#ps").onchange = load; $("#pp").onchange = load;
  $("#xls").onclick = () => download("/api/export/compras" + qs({ status: $("#ps").value === "pendientes" ? "pendientes" : "" }));
  await load();
});

route(/^\/compras\/nueva$/, async (main, _m, p) => {
  if (!can.buy()) { main.innerHTML = `<div class="alert bad">Tu perfil no puede crear órdenes de compra.</div>`; return; }
  main.innerHTML = head("Nueva orden de compra", "", `<button class="btn" id="readq">${icon("scan")}Cargar desde cotización (PDF o foto)</button>`, `<a href="#/compras">Compras</a> / Nueva`) + `<form class="card" id="pf" novalidate><div class="form-grid">
    <div class="field"><label for="p_sup">Proveedor *</label><select id="p_sup" data-sup>${opts(S.meta.suppliers || [], p.supplier, { blank: "Selecciona…" })}</select></div>
    <div class="field"><label for="p_proj">Proyecto o centro de costos</label><select id="p_proj">${opts(S.meta.projects, "", { blank: "Sin proyecto", label: (x) => `${x.code} · ${x.name}` })}</select></div>
    <div class="field"><label for="p_date">Fecha estimada de entrega</label><input id="p_date" type="date"></div>
    <div class="field"><label for="p_ref">Referencia CONTPAQi</label><input id="p_ref" type="text" placeholder="Folio de la compra en CONTPAQi"></div>
    <div class="field"><label for="p_exp">Gasto autorizado relacionado</label><select id="p_exp"><option value="">Sin gasto relacionado</option></select><span class="hint">Al crear la orden, el gasto pasa a «En proceso de compra»; al recibirla completa, a «Compra realizada».</span></div>
    <label class="check"><input id="p_urg" type="checkbox"> Compra urgente</label>
    <div class="field full"><label>Partidas *</label><div id="lines"></div><button type="button" class="btn sm" id="addl" style="align-self:flex-start">${icon("plus")}Agregar material</button></div>
    <div class="field full"><label for="p_notes">Notas</label><textarea id="p_notes"></textarea></div></div>
    <div class="row mt"><button class="btn primary" type="submit">Crear orden</button><a class="btn ghost" href="#/compras">Cancelar</a><b id="tot" style="margin-left:auto"></b></div></form>`;
  if (["registrar_gastos", "autorizar_gastos", "admin_presupuestos"].some(can.perm)) {
    const ex = await api("/api/expenses?status=autorizado,en_proceso_compra").catch(() => []);
    $("#p_exp").innerHTML += ex.map((x) => `<option value="${x.id}" ${String(x.id) === String(p.expense || "") ? "selected" : ""} data-p="${x.project_id || ""}" data-s="${x.supplier_id || ""}">${esc(x.folio)} · ${esc(x.description.slice(0, 60))} · ${money(x.amount_mxn)}</option>`).join("");
    const sync = () => { const o = $("#p_exp").selectedOptions[0]; if (o?.dataset.p) $("#p_proj").value = o.dataset.p; if (o?.dataset.s && !$("#p_sup").value) { $("#p_sup").value = o.dataset.s; $("#p_sup").dispatchEvent(new Event("change")); } };
    $("#p_exp").onchange = sync; sync();
  } else $("#p_exp").closest(".field").remove();
  const lines = [];
  const total = () => ($("#tot").textContent = "Total: " + money(lines.reduce((a, l) => a + (+l.qty.value || 0) * (+l.price.value || 0), 0)));
  const addLine = (pre, q) => {
    const row = document.createElement("div");
    row.className = "line-row";
    const line = { material: pre || null };
    lines.push(line);
    row.innerHTML = `<div class="pk"></div><input type="number" min="0" step="any" placeholder="Cantidad" aria-label="Cantidad"><input type="number" min="0" step="any" placeholder="Precio unitario" aria-label="Precio unitario" class="notes"><button type="button" class="icon-btn" aria-label="Quitar">${icon("x")}</button>`;
    $("#lines").appendChild(row);
    const [qty, price] = $$('input[type="number"]', row);
    line.qty = qty; line.price = price;
    const inp = materialPicker($(".pk", row), { onPick: (m) => { line.material = m; if (!price.value) price.value = m.last_cost ?? ""; total(); } });
    if (pre) { inp.value = `${pre.code} · ${pre.description}`; qty.value = q || ""; price.value = pre.last_cost ?? ""; }
    [qty, price].forEach((i) => (i.oninput = total));
    $("button.icon-btn", row).onclick = () => { lines.splice(lines.indexOf(line), 1); row.remove(); total(); };
  };
  if (p.items) {
    for (const it of p.items.split(",")) { const [mid, q] = it.split(":"); addLine(await api(`/api/materials/${mid}`), q); }
  } else addLine();
  total();
  $("#addl").onclick = () => addLine();
  $("#readq").onclick = async () => { const r = await quoteReader({ supplier: $("#p_sup").value }); if (r?.po) location.hash = `#/compras/${r.po}`; };
  $("#pf").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => {
    const ls = lines.filter((l) => l.material);
    if (!$("#p_sup").value) throw new Error("Selecciona el proveedor.");
    if (!ls.length) throw new Error("Agrega al menos un material.");
    const po = await post("/api/purchase-orders", { supplier_id: $("#p_sup").value, project_id: $("#p_proj").value, expense_id: $("#p_exp")?.value || null, expected_date: $("#p_date").value, urgent: $("#p_urg").checked,
      contpaqi_ref: $("#p_ref").value, notes: $("#p_notes").value, lines: ls.map((l) => ({ material_id: l.material.id, qty: l.qty.value, unit_price: l.price.value })) });
    toast(`Orden ${po.folio} creada.`, "ok"); location.hash = `#/compras/${po.id}`;
  }); };
});

route(/^\/compras\/(\d+)$/, async (main, [id]) => {
  const po = await api(`/api/purchase-orders/${id}`);
  let actions = "";
  if (po.status === "abierta" && (can.buy() || can.stock())) actions += `<button class="btn" data-a="arr">Marcar llegada</button>`;
  if (["abierta", "llegada", "parcial"].includes(po.status) && can.stock()) actions += `<button class="btn primary" data-a="rcv">Registrar entrada</button>`;
  if (["abierta", "llegada"].includes(po.status) && can.buy()) actions += `<button class="btn danger" data-a="cancel">Cancelar orden</button>`;
  const cols = [{ label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "Pedido", num: true, get: (l) => `${num(l.qty)} ${l.unit}` }, { label: "Recibido", num: true, get: (l) => num(l.qty_received) },
    { label: "Pendiente", num: true, html: (l) => `<b style="color:${l.pending > 0 ? "var(--warn)" : "var(--ok)"}">${num(l.pending)}</b>` }];
  if (can.cost()) cols.push({ label: "Precio", num: true, get: (l) => money(l.unit_price) }, { label: "Importe", num: true, get: (l) => money(l.qty * l.unit_price) });
  main.innerHTML = head(`Orden ${po.folio}`, `${poBadge(po.status)} ${po.urgent ? '<span class="badge bad">Urgente</span>' : ""} · ${esc(po.supplier)}`, actions, `<a href="#/compras">Compras</a> / ${esc(po.folio)}`) +
    `<div class="grid g3"><div class="card" style="grid-column:span 2"><h2>Partidas</h2>${table(cols, po.lines, { foot: can.cost() ? `<tfoot><tr class="total"><td colspan="6">Total</td><td class="num">${money(po.total)}</td></tr></tfoot>` : "" })}</div>
    <div class="card"><h2>Seguimiento</h2><dl class="detail-list"><dt>Creada</dt><dd>${dt(po.created_at)} · ${esc(po.created_name || "")}</dd><dt>Proyecto</dt><dd>${esc(po.project_code ? po.project_code + " · " + po.project_name : "—")}</dd>
      <dt>Fecha estimada</dt><dd>${d10(po.expected_date)} ${po.late ? '<span class="badge bad">Vencida</span>' : ""}</dd><dt>Llegada</dt><dd>${dt(po.arrived_at)}</dd><dt>Recepción completa</dt><dd>${dt(po.received_at)}</dd>
      <dt>Gasto relacionado</dt><dd>${po.expense_id ? `<a href="#/gastos/${po.expense_id}">${esc(po.expense_folio)}</a>` : "—"}</dd><dt>Ref. CONTPAQi</dt><dd>${esc(po.contpaqi_ref || "—")}</dd><dt>Notas</dt><dd>${esc(po.notes || "—")}</dd></dl></div></div>`;
  const A = {
    arr: async () => { await post(`/api/purchase-orders/${id}/arrived`); toast("Marcada como llegada.", "ok"); router(); },
    rcv: async () => { if (await receiveModal(po)) router(); },
    cancel: async () => { if (await confirmBox("Cancelar orden", `¿Cancelar ${po.folio}? No se puede deshacer.`, "Cancelar orden", "danger")) { await post(`/api/purchase-orders/${id}/cancel`); toast("Orden cancelada."); router(); } },
  };
  $$("[data-a]").forEach((b) => (b.onclick = () => run(b, A[b.dataset.a])));
});

route(/^\/compras\/reabasto$/, async (main) => {
  const data = await api("/api/reorder");
  main.innerHTML = head("Compras", "Materiales en o bajo el mínimo. La cantidad sugerida lleva la existencia al máximo descontando lo que ya está en tránsito.",
    can.buy() ? `<button class="btn primary" id="mk" disabled>Crear orden con seleccionados</button>` : "") + tabs(buyTabs(), "#/compras/reabasto") +
    table([{ label: "", html: (x) => (can.buy() && x.suggested > 0 ? `<input type="checkbox" data-m="${x.id}" data-q="${x.suggested}" aria-label="Seleccionar ${esc(x.code)}">` : "") },
      { label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "Existencia", num: true, html: (x) => `<b>${num(x.stock)}</b>` }, { label: "Mínimo", num: true, get: (x) => num(x.min_stock) },
      { label: "Máximo", num: true, get: (x) => num(x.max_stock) }, { label: "En tránsito", num: true, get: (x) => num(x.on_order) }, { label: "Sugerido", num: true, html: (x) => `<b style="color:var(--vino)">${num(x.suggested)} ${esc(x.unit)}</b>` },
      { label: "Estatus", html: stockBadge }, ...(can.cost() ? [{ label: "Mejor cotización", get: (x) => (x.best_quote ? `${money(x.best_quote.unit_price)} · ${x.best_quote.name}` : "—") }] : [])],
    data, { empty: "Ningún material está en mínimo. Todo en orden." });
  if ($("#mk")) {
    const upd = () => ($("#mk").disabled = !$$("[data-m]:checked").length);
    $$("[data-m]").forEach((c) => (c.onchange = upd));
    $("#mk").onclick = () => (location.hash = `#/compras/nueva?items=${$$("[data-m]:checked").map((c) => `${c.dataset.m}:${c.dataset.q}`).join(",")}`);
  }
});

const SUP_FIELDS = [["code", "Clave CONTPAQi"], ["name", "Nombre comercial *"], ["legal_name", "Razón social"], ["rfc", "RFC"], ["contact", "Contacto"], ["phone", "Teléfono"], ["email", "Correo"],
  ["terms", "Condiciones comerciales"], ["lead_time_days", "Tiempo de entrega (días)"], ["address", "Dirección"], ["notes", "Observaciones"]];
async function supplierForm(s = {}) {
  const r = await modal({ title: s.id ? "Editar proveedor" : "Nuevo proveedor", wide: true, body: `<div class="form-grid">${SUP_FIELDS
    .map(([k, l]) => `<div class="field ${["address", "notes"].includes(k) ? "full" : ""}"><label for="s_${k}">${l}</label>${k === "notes" ? `<textarea id="s_${k}">${esc(s[k] || "")}</textarea>` : `<input id="s_${k}" type="${k === "lead_time_days" ? "number" : k === "email" ? "email" : "text"}" ${k === "lead_time_days" ? 'min="0" step="1"' : ""} value="${esc(s[k] ?? "")}">`}</div>`).join("")}
    <label class="check"><input id="s_act" type="checkbox" ${s.active === 0 ? "" : "checked"}> Activo</label></div><p class="small muted">No se permiten proveedores repetidos por clave, RFC o nombre.</p>`,
    actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
      const b = Object.fromEntries(SUP_FIELDS.map(([k]) => [k, $("#s_" + k, ov).value])); b.active = $("#s_act", ov).checked;
      return s.id ? put(`/api/suppliers/${s.id}`, b) : post("/api/suppliers", b);
    } }] });
  if (r) { toast("Proveedor guardado.", "ok"); S.meta = await api("/api/meta"); router(); }
}
route(/^\/compras\/proveedores$/, async (main, _m, p) => {
  const all = await api("/api/suppliers");
  const q = (p.q || "").trim(), base = all.filter((x) => !p.st || String(x.active) === p.st);
  const data = q ? [...supFilter(base, q), ...base.filter((x) => supRank(x, q) < 0 && normTxt(x.contact).includes(normTxt(q)))] : base;
  main.innerHTML = head("Proveedores", `${num(all.length)} proveedores registrados. Toca uno para ver su ficha e historial de compras.`, can.buy() ? `<button class="btn primary" id="new">${icon("plus")}Nuevo proveedor</button>` : "") + tabs(buyTabs(), "#/compras/proveedores") +
    `<form class="filters card" id="ff"><div class="field"><label for="f_q">Buscar</label><input id="f_q" type="search" value="${esc(p.q || "")}" placeholder="Nombre o razón social (también clave, RFC o contacto)"></div>
      <div class="field"><label for="f_st">Estatus</label><select id="f_st"><option value="">Todos</option><option value="1" ${p.st === "1" ? "selected" : ""}>Activos</option><option value="0" ${p.st === "0" ? "selected" : ""}>Inactivos</option></select></div><button class="btn" type="submit">Filtrar</button></form>` +
    table([{ label: "Clave", key: "code" }, { label: "Nombre", key: "name" }, { label: "RFC", key: "rfc", cls: "hide-sm" }, { label: "Contacto", key: "contact", cls: "hide-sm" }, { label: "Teléfono", key: "phone", cls: "hide-sm" },
      { label: "Entrega", cls: "hide-sm", get: (x) => (x.lead_time_days != null ? `${x.lead_time_days} días` : "—") }, { label: "Órdenes", num: true, key: "orders" }, { label: "Estatus", html: (s) => (s.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>') }],
      data, { onRow: true, empty: "Sin proveedores." });
  $("#ff").onsubmit = (e) => { e.preventDefault(); location.hash = "#/compras/proveedores?" + new URLSearchParams({ q: $("#f_q").value, st: $("#f_st").value }); };
  if ($("#new")) $("#new").onclick = () => supplierForm();
  bindRows(main, data, (x) => (location.hash = `#/compras/proveedores/${x.id}`));
});
route(/^\/compras\/proveedores\/(\d+)$/, async (main, [id]) => {
  const s_ = await api(`/api/suppliers/${id}`);
  const dl = SUP_FIELDS.map(([k, l]) => `<dt>${esc(l.replace(" *", ""))}</dt><dd>${esc(k === "lead_time_days" && s_[k] != null ? s_[k] + " días" : s_[k] || "—")}</dd>`).join("");
  main.innerHTML = head(s_.name, s_.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>', can.buy() ? `<button class="btn" id="ed">Editar</button>` : "", `<a href="#/compras/proveedores">Proveedores</a> / ${esc(s_.code || s_.name)}`) +
    `<div class="grid g2"><div class="card"><h2>Datos</h2><dl class="detail-list">${dl}</dl></div>
    <div class="card"><h2>Historial de compras</h2>${table([{ label: "Orden", html: (x) => `<a href="#/compras/${x.id}">${esc(x.folio)}</a>` }, { label: "Fecha", get: (x) => d10(x.created_at) }, { label: "Proyecto", key: "project_code" },
      { label: "Estatus", html: (x) => poBadge(x.status) }, ...(can.cost() ? [{ label: "Total", num: true, get: (x) => money(x.total) }] : [])], s_.purchase_orders, { empty: "Sin órdenes de compra." })}</div></div>` +
    (s_.expenses.length ? `<div class="card mt"><h2>Gastos registrados con este proveedor</h2>${expTable(s_.expenses)}</div>` : "");
  if ($("#ed")) $("#ed").onclick = () => supplierForm(s_);
});

// Leer una cotización en PDF o foto: propone proveedor, materiales, cantidades y precios para revisarlos antes de guardar.
async function quoteReader({ supplier } = {}) {
  let res = null;
  const METHOD = { pdf: "PDF con texto", ocr: "Foto o escaneo (lectura de imagen)" };
  const rowHTML = (l, i) => `<tr data-r="${i}">
      <td class="small muted" style="max-width:190px;word-break:break-word">${esc(l.text || "")}</td>
      <td style="min-width:260px"><div class="qr-mat"></div>${(l.candidates || []).filter((c) => c.id !== l.material_id && c.score >= 0.45).length ? `<div class="small muted mt">Parecidos en el catálogo: ${l.candidates.map((c, k) => (c.id === l.material_id || c.score < 0.45 ? "" : `<a href="#" data-c="${k}">${esc(c.label)}</a>`)).filter(Boolean).join(" · ")}</div>` : ""}
        <div class="small mt"><a href="#" class="qr-new">+ No está en el catálogo: dar de alta</a></div></td>
      <td><input class="qr-q" type="number" min="0" step="any" value="${l.qty ?? ""}" style="width:90px" aria-label="Cantidad"></td>
      <td class="small">${esc(l.unit || "")}</td>
      <td><input class="qr-p" type="number" min="0" step="any" value="${l.unit_price ?? ""}" style="width:110px" aria-label="Precio unitario"></td>
      <td class="num qr-a"></td>
      <td><span class="badge ${l.check === "ok" ? "ok" : "warn"} qr-s">${l.check === "ok" ? "Correcto" : "Revisar"}</span></td>
      <td><button type="button" class="icon-btn qr-x" aria-label="Quitar partida">${icon("x")}</button></td></tr>`;
  const r = await modal({
    title: "Leer cotización", wide: true,
    body: `<div id="qr1"><p class="muted">Sube la cotización del proveedor en PDF o tómale una foto. El sistema propone el proveedor, los materiales, las cantidades y los precios; tú los revisas y corriges antes de guardar.</p>
      <div class="row mt"><input id="qr_f" type="file" accept=".pdf,image/*" capture="environment"><button type="button" class="btn primary" id="qr_go">${icon("search")}Leer archivo</button></div>
      <p class="small muted mt">Para fotos: de frente, con buena luz y sin sombras. Nada se guarda hasta que confirmes.</p></div><div id="qr2" hidden></div>`,
    actions: [{ label: "Cancelar" },
      { label: "Guardar cotización", cls: "", run: (ov) => save(ov, false) },
      { label: "Guardar y crear orden de compra", cls: "primary", run: (ov) => save(ov, true) }],
    onOpen: (ov) => {
      $(".modal", ov).style.width = "min(1240px, 100%)";
      api("/api/quotes/reader-status").then((st) => {
        const miss = [!st.pdf && "PDF", !st.foto && "fotos", st.pdf && st.foto && !st.escaneo && "PDF escaneados"].filter(Boolean);
        if (miss.length) $("#qr1", ov).insertAdjacentHTML("afterbegin", `<div class="alert warn">Falta instalar el lector de ${esc(miss.join(" y "))} en la computadora donde corre la aplicación. Cierra la ventana negra de la aplicación y vuelve a abrir <b>iniciar.bat</b> con internet; tarda unos minutos la primera vez.</div>`);
      }).catch(() => {});
      $$("footer .btn", ov).slice(1).forEach((b) => (b.hidden = true));
      $("#qr_go", ov).onclick = () => run($("#qr_go", ov), async () => {
        const f = $("#qr_f", ov).files[0]; if (!f) throw new Error("Elige el archivo de la cotización.");
        $("#qr_go", ov).textContent = "Leyendo…";
        const fd = new FormData(); fd.append("file", f);
        try { res = await api("/api/quotes/read", { method: "POST", body: fd }); } finally { $("#qr_go", ov).innerHTML = `${icon("search")}Leer archivo`; }
        draw(ov);
      });
    },
  });
  function draw(ov) {
    const sup = res.supplier?.id || supplier || "";
    $("#qr1", ov).hidden = true; const box = $("#qr2", ov); box.hidden = false;
    const nRev = res.lines.filter((l) => l.check !== "ok" || !l.material_id).length;
    box.innerHTML = `<div class="alert ${nRev ? "warn" : "ok"}">${res.lines.length ? `Se leyeron <b>${res.lines.length}</b> partidas (${esc(METHOD[res.method] || res.method)}). ${nRev ? `<b>${nRev}</b> necesitan revisión: confirma el material, la cantidad y el precio.` : "Revisa que todo coincida con el documento."}` : "No se reconocieron partidas. Puedes intentarlo con otra foto o registrarla a mano."}
        <a href="/api/quotes/file/${encodeURIComponent(res.file)}" target="_blank" rel="noopener">Ver archivo</a></div>
      <div class="form-grid mt"><div class="field"><label for="qr_s">Proveedor *</label><select id="qr_s" data-sup>${opts(S.meta.suppliers || [], sup, { blank: "Selecciona…" })}</select>${res.supplier ? "" : `<span class="hint">No se reconoció el proveedor: elígelo.</span>`}</div>
        <div class="field"><label for="qr_ref">Folio de la cotización</label><input id="qr_ref" type="text" value="${esc(res.folio || "")}"></div>
        <div class="field"><label for="qr_d">Días de entrega</label><input id="qr_d" type="number" min="0"></div>
        <div class="field"><label for="qr_fe">Fecha</label><input id="qr_fe" type="date" value="${today()}"></div></div>
      <div class="table-wrap mt"><table><thead><tr><th>Texto leído</th><th>Material del catálogo *</th><th>Cantidad</th><th>Unidad</th><th>Precio unitario</th><th class="num">Importe</th><th>Estado</th><th></th></tr></thead>
        <tbody>${res.lines.map(rowHTML).join("")}</tbody></table></div>
      <p class="mt"><b>Suma de partidas: <span id="qr_sum"></span></b>${res.total ? ` · <span class="muted">Total del documento: ${money(res.total)} (puede incluir IVA)</span>` : ""}</p>`;
    $$("footer .btn", ov).forEach((b) => (b.hidden = false));
    $$("tbody tr", box).forEach((tr) => {
      const l = res.lines[+tr.dataset.r];
      const inp = materialPicker($(".qr-mat", tr), { onPick: (m) => { l.material_id = m.id; l.unit = l.unit || m.unit; mark(tr, l); } });
      if (l.material_label) inp.value = l.material_label;
      $$("[data-c]", tr).forEach((a) => (a.onclick = (e) => { e.preventDefault(); const c = l.candidates[+a.dataset.c]; l.material_id = c.id; inp.value = c.label; l.touched = true; mark(tr, l); }));
      $(".qr-new", tr).onclick = async (e) => {
        e.preventDefault();
        const m = await modal({
          title: "Dar de alta material nuevo",
          body: `<p class="muted">El material se crea con los datos de la cotización y queda marcado como <b>Código CONTPAQi pendiente de validación</b>, para que después le pongas el código real.</p>
            <div class="form-grid mt"><div class="field full"><label for="nm_d">Descripción *</label><input id="nm_d" type="text" value="${esc(l.description || "")}"></div>
            <div class="field"><label for="nm_u">Unidad *</label><input id="nm_u" type="text" value="${esc(l.unit || "PZA")}"></div>
            <div class="field"><label for="nm_p">Modelo o número de parte</label><input id="nm_p" type="text" value="${esc(l.model || "")}"></div>
            <div class="field"><label for="nm_c">Código</label><input id="nm_c" type="text" placeholder="Vacío: se asigna COT-0001, COT-0002…"><span class="hint">Si ya lo diste de alta en CONTPAQi, escribe ese código.</span></div>
            <div class="field"><label for="nm_cat">Categoría</label><select id="nm_cat">${opts(S.meta.categories || [], "", { blank: "Sin categoría" })}</select></div></div>`,
          actions: [{ label: "Cancelar" }, { label: "Dar de alta", cls: "primary", run: (ov2) => post("/api/quotes/new-material", {
            description: $("#nm_d", ov2).value, unit: $("#nm_u", ov2).value, part_number: $("#nm_p", ov2).value,
            code: $("#nm_c", ov2).value, category_id: $("#nm_cat", ov2).value || null }) }],
        });
        if (!m || m === true) return;
        l.material_id = m.id; l.unit = m.unit; inp.value = m.label; l.touched = true;
        $("td:nth-child(4)", tr).textContent = m.unit;
        toast(`Material ${m.code} dado de alta.`, "ok");
        mark(tr, l);
      };
      inp.addEventListener("input", () => { l.material_id = null; mark(tr, l); });
      $(".qr-q", tr).oninput = $(".qr-p", tr).oninput = () => { l.touched = true; mark(tr, l); };
      $(".qr-x", tr).onclick = () => { l.removed = true; tr.remove(); total(); };
      mark(tr, l);
    });
  }
  function mark(tr, l) {
    const q = +$(".qr-q", tr).value, p = +$(".qr-p", tr).value;
    $(".qr-a", tr).textContent = q && p ? money(q * p) : "—";
    const ok = l.material_id && q > 0 && p >= 0 && $(".qr-p", tr).value !== "" && (l.check === "ok" || l.touched);
    const b = $(".qr-s", tr); b.className = `badge ${ok ? "ok" : "warn"} qr-s`; b.textContent = ok ? "Correcto" : l.material_id ? "Revisar" : "Elige material";
    total();
  }
  function total() { const t = $("#qr_sum"); if (t) t.textContent = money($$("#qr2 tbody tr").reduce((a, tr) => a + (+$(".qr-q", tr).value || 0) * (+$(".qr-p", tr).value || 0), 0)); }
  async function save(ov, po) {
    if (!res) throw new Error("Primero lee el archivo.");
    const sup = $("#qr_s", ov).value; if (!sup) throw new Error("Selecciona el proveedor.");
    const lines = [];
    $$("#qr2 tbody tr", ov).forEach((tr, i) => {
      const l = res.lines[+tr.dataset.r], q = +$(".qr-q", tr).value, p = $(".qr-p", tr).value;
      if (!l.material_id) throw new Error(`Partida ${i + 1}: elige el material del catálogo o quítala.`);
      if (p === "" || +p < 0) throw new Error(`Partida ${i + 1}: escribe el precio unitario.`);
      if (po && !(q > 0)) throw new Error(`Partida ${i + 1}: escribe la cantidad.`);
      lines.push({ material_id: l.material_id, qty: q, unit_price: +p, text: l.text });
    });
    if (!lines.length) throw new Error("No hay partidas para guardar.");
    const ref = $("#qr_ref", ov).value.trim();
    if (po && !(await confirmBox("Crear orden de compra", `Se guardará la cotización y se creará una orden de compra con ${lines.length} partida(s) por ${money(lines.reduce((a, l) => a + l.qty * l.unit_price, 0))} antes de impuestos.`, "Crear orden"))) return false;
    await post("/api/quotes/batch", { supplier_id: sup, ref, file: res.file, delivery_days: $("#qr_d", ov).value || null, quote_date: $("#qr_fe", ov).value, lines });
    if (!po) { toast(`Cotización guardada: ${lines.length} partida(s).`, "ok"); return { saved: true }; }
    const o = await post("/api/purchase-orders", { supplier_id: sup, notes: `Creada desde la cotización ${ref || res.filename}.`, lines: lines.map(({ material_id, qty, unit_price }) => ({ material_id, qty, unit_price })) });
    toast(`Orden ${o.folio} creada desde la cotización.`, "ok");
    return { po: o.id };
  }
  return r;
}

route(/^\/compras\/cotizaciones$/, async (main) => {
  const data = await api("/api/quotes");
  const groups = {};
  data.forEach((q) => (groups[q.code] ||= { code: q.code, description: q.description, unit: q.unit, material_id: q.material_id, items: [] }).items.push(q));
  main.innerHTML = head("Compras", "Comparativo de cotizaciones por material. El precio más bajo aparece primero.", can.buy() ? `<button class="btn" id="readq">${icon("scan")}Leer cotización (PDF o foto)</button><button class="btn primary" id="new">${icon("plus")}Registrar cotización</button>` : "") +
    tabs(buyTabs(), "#/compras/cotizaciones") +
    (Object.values(groups).length ? `<div class="grid g2">${Object.values(groups).map((g) => {
      const best = g.items[0].unit_price;
      return `<div class="card"><h3><a href="#/catalogo/${g.material_id}">${esc(g.code)}</a> · ${esc(g.description)}</h3>${table([{ label: "Proveedor", key: "supplier" },
        { label: "Precio", num: true, html: (x) => `${money(x.unit_price)} ${x.unit_price === best ? '<span class="badge ok">Mejor</span>' : `<span class="small muted">+${nf.format(((x.unit_price - best) / best) * 100)}%</span>`}` },
        { label: "Entrega", get: (x) => (x.delivery_days ? x.delivery_days + " días" : "—") }, { label: "Fecha", get: (x) => d10(x.quote_date) },
        { label: "Documento", html: (x) => (x.file ? `<a href="/api/quotes/file/${encodeURIComponent(x.file)}" target="_blank" rel="noopener">${esc(x.ref || "Ver archivo")}</a>` : esc(x.ref || "—")) }], g.items)}</div>`;
    }).join("")}</div>` : emptyState("Sin cotizaciones registradas."));
  if ($("#readq")) $("#readq").onclick = async () => { const r = await quoteReader(); if (r?.po) location.hash = `#/compras/${r.po}`; else if (r) router(); };
  if ($("#new")) $("#new").onclick = async () => {
    let mat = null;
    const r = await modal({ title: "Registrar cotización", body: `<div class="form-grid"><div class="field full"><label>Material *</label><div id="qm"></div></div>
      <div class="field"><label for="q_s">Proveedor *</label><select id="q_s" data-sup>${opts(S.meta.suppliers || [], "", { blank: "Selecciona…" })}</select></div>
      <div class="field"><label for="q_p">Precio unitario *</label><input id="q_p" type="number" min="0" step="any"></div>
      <div class="field"><label for="q_d">Días de entrega</label><input id="q_d" type="number" min="0"></div><div class="field"><label for="q_f">Fecha</label><input id="q_f" type="date" value="${today()}"></div></div>`,
      onOpen: (ov) => materialPicker($("#qm", ov), { onPick: (m) => (mat = m) }),
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => { if (!mat) throw new Error("Selecciona un material."); return post("/api/quotes", { material_id: mat.id, supplier_id: $("#q_s", ov).value, unit_price: $("#q_p", ov).value, delivery_days: $("#q_d", ov).value, quote_date: $("#q_f", ov).value }); } }] });
    if (r) { toast("Cotización registrada.", "ok"); router(); }
  };
});

// ================================================================ INVENTARIO FÍSICO
route(/^\/conteos$/, async (main) => {
  const data = await api("/api/counts");
  main.innerHTML = head("Inventario físico", "Conteos completos o por categoría. Las diferencias se ajustan solo con autorización de Administración o Gerencia.",
    can.stock() ? `<button class="btn primary" id="new">${icon("plus")}Nuevo conteo</button>` : "") +
    table([{ label: "Folio", key: "folio" }, { label: "Fecha", get: (x) => dt(x.created_at) }, { label: "Alcance", get: (x) => x.scope || x.category || "Todo el almacén" }, { label: "Materiales", num: true, key: "items" },
      { label: "Responsable", key: "created_name" }, { label: "Diferencia", num: true, get: (x) => (x.diff_pct != null ? nf.format(x.diff_pct) + "%" : "—") }, { label: "Estatus", html: (x) => `<span class="badge ${STATUS_CLS[x.status]}">${esc(x.status)}</span>` }],
      data, { onRow: true, empty: "Aún no hay conteos." });
  bindRows(main, data, (x) => (location.hash = `#/conteos/${x.id}`));
  if ($("#new")) $("#new").onclick = async () => {
    const locs = S.meta.locations || [], uniq = (a) => [...new Set(a)];
    let emp, mat = null;
    const r = await modal({ title: "Nuevo conteo físico", wide: true, body: `<p class="muted small">Elige el alcance. Puedes combinar rack, sección y caja; sin ellos se cuenta todo el almacén, incluida la existencia sin ubicar.</p>
      <div class="grid g3"><div class="field"><label for="c_r">Rack</label><select id="c_r"><option value="">Todos</option>${uniq(locs.map((l) => l.rack)).map((v) => `<option value="${v}">Rack ${v}</option>`).join("")}</select></div>
      <div class="field"><label for="c_s">Sección</label><select id="c_s"><option value="">Todas</option>${uniq(locs.map((l) => l.section)).map((v) => `<option>${esc(v)}</option>`).join("")}</select></div>
      <div class="field"><label for="c_b">Caja</label><select id="c_b"><option value="">Todas</option>${uniq(locs.map((l) => l.box)).sort((a, b) => a - b).map((v) => `<option>${v}</option>`).join("")}</select></div>
      <div class="field"><label for="c_cat">Categoría</label><select id="c_cat">${opts(S.meta.categories, "", { blank: "Todas" })}</select></div>
      <div class="field"><label>Material (opcional)</label><div id="c_mat"></div></div><div class="field"><label>Responsable</label><div id="c_emp"></div></div></div>
      <div class="field mt"><label for="c_n">Notas</label><input id="c_n" type="text"></div><p class="muted small">Se toma la existencia del sistema en este momento como referencia. Capturar el conteo no cambia existencias: el ajuste se aplica solo con autorización.</p>`,
      onOpen: (ov) => { emp = employeePicker($("#c_emp", ov)); materialPicker($("#c_mat", ov), { onPick: (x) => (mat = x) }); },
      actions: [{ label: "Cancelar" }, { label: "Abrir conteo", cls: "primary", run: (ov) => post("/api/counts", { rack: $("#c_r", ov).value, section: $("#c_s", ov).value, box: $("#c_b", ov).value, category_id: $("#c_cat", ov).value, material_id: mat?.id, responsible_id: emp.value, notes: $("#c_n", ov).value }) }] });
    if (r) location.hash = `#/conteos/${r.id}`;
  };
});

route(/^\/conteos\/(\d+)$/, async (main, [id]) => {
  const ct = await api(`/api/counts/${id}`);
  const editable = ct.status === "abierto" && can.stock();
  let actions = `<button class="btn" id="xls">${icon("xls")}Exportar</button>`;
  if (editable) actions += `<button class="btn" id="save">Guardar avance</button><button class="btn primary" id="submit">Enviar a autorización</button>`;
  if (ct.status === "capturado" && can.approveCount()) actions += `<button class="btn primary" id="apply">Autorizar y aplicar ajuste</button>`;
  if (["abierto", "capturado"].includes(ct.status) && (can.stock() || can.approveCount())) actions += `<button class="btn danger" id="cancel">Cancelar</button>`;
  const conds = S.meta.catalog?.estados_fisicos || [];
  const cols = [{ label: "Ubicación", get: (l) => l.location_code || (l.location ? `Sin ubicar (antes: ${l.location})` : "Sin ubicar") }, { label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "Sistema", num: true, get: (l) => `${num(l.system_qty)} ${l.unit}` },
    { label: "Contado", num: true, html: (l) => (editable ? `<input type="number" min="0" step="any" value="${l.counted_qty ?? ""}" data-cl="${l.id}" style="width:100px" aria-label="Contado de ${esc(l.code)}">` : num(l.counted_qty)) },
    { label: "Diferencia", num: true, html: (l) => (l.diff == null ? "—" : `<b style="color:${l.diff < 0 ? "var(--bad)" : l.diff > 0 ? "var(--info)" : "inherit"}">${l.diff > 0 ? "+" : ""}${num(l.diff)}</b>`) },
    { label: "Estado", html: (l) => (editable ? `<select data-cc="${l.id}" aria-label="Estado de ${esc(l.code)}">${opts(conds, l.condition, { value: "name", blank: "—" })}</select>` : esc(l.condition || "—")) },
    { label: "Observaciones", html: (l) => (editable ? `<input type="text" data-cn="${l.id}" value="${esc(l.notes || "")}" style="width:140px" aria-label="Observaciones de ${esc(l.code)}">` : esc(l.notes || "")) },
    { label: "Foto", html: (l) => (l.photo ? `<button class="btn sm ghost" data-zoom="${esc(l.photo)}">Ver</button>` : "") + (editable ? `<input type="file" accept="image/*" data-cp="${l.id}" aria-label="Evidencia de ${esc(l.code)}" style="width:110px">` : "") }];
  if (can.cost()) cols.push({ label: "Valor dif.", num: true, get: (l) => (l.diff_value != null ? money(l.diff_value) : "—") });
  main.innerHTML = head(`Conteo ${ct.folio}`, `<span class="badge ${STATUS_CLS[ct.status]}">${esc(ct.status)}</span> · ${esc(ct.scope || ct.category || "Todo el almacén")} · ${ct.captured} de ${ct.lines.length} contados · ${ct.with_diff} con diferencia · Diferencia en valor: <b>${nf.format(ct.calc_diff_pct)}%</b>`,
    actions, `<a href="#/conteos">Inventario físico</a> / ${esc(ct.folio)}`) +
    (ct.status === "capturado" ? `<div class="alert warn">Conteo enviado. Falta que Administración o Gerencia autorice el ajuste.</div>` : "") +
    (ct.status === "aplicado" ? `<div class="alert ok">Ajuste aplicado por ${esc(ct.approved_name)} el ${dt(ct.applied_at)}</div>` : "") + `<div id="tbl">${table(cols, ct.lines)}</div>`;
  bindZoom(main);
  const values = async () => Promise.all($$("[data-cl]").map(async (i) => ({ id: +i.dataset.cl, counted_qty: i.value, condition: $(`[data-cc="${i.dataset.cl}"]`)?.value, notes: $(`[data-cn="${i.dataset.cl}"]`)?.value, photo: await photoField($(`[data-cp="${i.dataset.cl}"]`)) })));
  $("#xls").onclick = () => download(`/api/export/conteo-${id}`);
  if ($("#save")) $("#save").onclick = (e) => run(e.target, async () => { await put(`/api/counts/${id}/lines`, { lines: await values() }); toast("Avance guardado.", "ok"); router(); });
  if ($("#submit")) $("#submit").onclick = (e) => run(e.target, async () => { await put(`/api/counts/${id}/lines`, { lines: await values() }); await post(`/api/counts/${id}/submit`); toast("Enviado a autorización.", "ok"); router(); });
  if ($("#apply")) $("#apply").onclick = (e) => run(e.target, async () => { if (await confirmBox("Autorizar ajuste", `Se ajustarán ${ct.with_diff} materiales para igualar el sistema al conteo físico.`, "Autorizar")) { await post(`/api/counts/${id}/apply`); toast("Ajuste aplicado.", "ok"); router(); } });
  if ($("#cancel")) $("#cancel").onclick = (e) => run(e.target, async () => { if (await confirmBox("Cancelar conteo", "El conteo se cancela sin ajustar existencias.", "Cancelar conteo", "danger")) { await post(`/api/counts/${id}/cancel`); router(); } });
});

// ================================================================ CONTABILIDAD
route(/^\/contabilidad$/, async (main, _m, p) => {
  if (!can.cost()) { main.innerHTML = `<div class="alert bad">Tu perfil no puede ver costos.</div>`; return; }
  const now = new Date();
  const prev = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const prevP = `${prev.getFullYear()}-${String(prev.getMonth() + 1).padStart(2, "0")}`;
  const period = p.period || prevP;
  const [val, rep, closings, pc] = await Promise.all([api("/api/valuation" + qs({ category: p.category })), api(`/api/valuation/period?period=${period}`), api("/api/closings"), api("/api/project-costs" + qs({ from: p.from, to: p.to }))]);
  const closed = closings.some((c) => c.period === period);
  main.innerHTML = head("Costos y valorización", "Costo promedio ponderado. Las pólizas y la contabilidad siguen en CONTPAQi.") + tabs(COST_TABS, "#/contabilidad") +
    `<div class="grid g3"><div class="card kpi"><span class="label">Valor total del inventario${p.category ? " (filtrado)" : ""}</span><span class="value">${money(val.total)}</span><span class="sub">Suma de existencia × costo promedio de ${val.items.length} materiales</span></div>
     <div class="card kpi"><span class="label">Entradas de ${period}</span><span class="value">${money(rep.in_value)}</span></div><div class="card kpi"><span class="label">Salidas de ${period}</span><span class="value">${money(rep.out_value)}</span></div></div>
    <div class="grid g2 mt"><div class="card"><h2>Valor por categoría</h2><div class="filters"><div class="field"><label for="vc">Categoría</label><select id="vc">${opts(S.meta.categories, p.category, { blank: "Todas" })}</select></div></div>${bars(val.by_category, { labelKey: "category" })}</div>
     <div class="card"><h2>Cierres mensuales</h2>${table([{ label: "Periodo", key: "period" }, { label: "Valor final", num: true, get: (c) => money(c.total_value) }, { label: "Cerró", key: "closed_name" }, { label: "Fecha", get: (c) => dt(c.closed_at) }, { label: "Días", num: true, key: "days_to_close" }], closings, { empty: "Sin cierres." })}
       ${can.close() && !closings.some((c) => c.period === prevP) ? `<button class="btn primary mt" id="close">Cerrar inventario de ${prevP}</button>` : ""}</div></div>
    <div class="card mt"><div class="row" style="margin-bottom:10px"><h2 style="margin:0">Inventario valorizado del periodo</h2>
      <div class="field" style="margin-left:auto"><label for="vp" class="sr-only">Periodo</label><input id="vp" type="month" value="${period}"></div>${closed ? '<span class="badge ok">Cerrado</span>' : '<span class="badge">Abierto</span>'}
      <button class="btn" id="vx">${icon("xls")}Exportar Excel</button></div>
      ${table([{ label: "Código", key: "code" }, { label: "Descripción", key: "description", cls: "hide-sm" }, { label: "Saldo inicial", num: true, get: (i) => num(i.initial_qty) }, { label: "Entradas", num: true, get: (i) => num(i.in_qty) },
        { label: "Salidas", num: true, get: (i) => num(i.out_qty) }, { label: "Ajustes", num: true, get: (i) => num(i.adj_qty) }, { label: "Saldo final", num: true, get: (i) => num(i.final_qty) }, { label: "Costo prom.", num: true, get: (i) => money(i.unit_cost) },
        { label: "Valor final", num: true, get: (i) => money(i.final_value) }], rep.items, { foot: `<tfoot><tr class="total"><td colspan="8">Total</td><td class="num">${money(rep.total)}</td></tr></tfoot>` })}</div>
    <div class="card mt"><div class="row" style="margin-bottom:10px"><h2 style="margin:0">Costo de materiales por proyecto</h2><div class="field" style="margin-left:auto"><label for="pf">Desde</label><input id="pf" type="date" value="${p.from || ""}"></div><div class="field"><label for="pt">Hasta</label><input id="pt" type="date" value="${p.to || ""}"></div></div>
      ${table([{ label: "Proyecto", key: "label" }, { label: "Movimientos", num: true, key: "movements" }, { label: "Costo", num: true, get: (x) => money(x.value) }], pc, { empty: "Sin consumos en el periodo." })}</div>`;
  const go = (o) => (location.hash = "#/contabilidad" + qs({ period: $("#vp").value, category: $("#vc").value, from: $("#pf").value, to: $("#pt").value, ...o }));
  $("#vc").onchange = () => go(); $("#vp").onchange = () => go(); $("#pf").onchange = () => go(); $("#pt").onchange = () => go();
  $("#vx").onclick = () => download(`/api/export/valorizado?period=${$("#vp").value}`);
  if ($("#close")) $("#close").onclick = (e) => run(e.target, async () => { if (await confirmBox("Cerrar inventario", `Se guarda el inventario valorizado de ${prevP} y ya no se podrá volver a cerrar.`, "Cerrar mes")) { const r = await post("/api/closings", { period: prevP }); toast(`Mes cerrado. Valor ${money(r.total)}.`, "ok"); router(); } });
});

const COST_TABS = [["#/contabilidad", "Resumen y cierres"], ["#/contabilidad/ubicaciones", "Valor por ubicación"], ["#/contabilidad/historial", "Historial de costos"], ["#/contabilidad/sincosto", "Materiales sin costo"]];
route(/^\/contabilidad\/ubicaciones$/, async (main, _m, p) => {
  if (!can.cost()) { main.innerHTML = `<div class="alert bad">Tu perfil no puede ver costos.</div>`; return; }
  const d = await api("/api/costs/by-location" + qs({ rack: p.rack }));
  const racks = [...new Set((S.meta.locations || []).map((l) => l.rack))];
  main.innerHTML = head("Costos y valorización", "Valor del inventario según dónde está guardado (existencia por ubicación × costo promedio).") + tabs(COST_TABS, "#/contabilidad/ubicaciones") +
    `<div class="grid g3"><div class="card kpi"><span class="label">Valor total</span><span class="value">${money(d.total)}</span></div><div class="card kpi"><span class="label">Sin ubicar</span><span class="value" style="color:${d.unlocated.value ? "var(--warn)" : "inherit"}">${money(d.unlocated.value)}</span><span class="sub">${num(d.unlocated.materials)} material(es) con existencia sin rack asignado</span></div>
      <div class="card"><h2>Por rack</h2>${bars(d.by_rack)}</div></div>
    <div class="card mt"><div class="row" style="margin-bottom:10px"><h2 style="margin:0">Por caja</h2><div class="field" style="margin-left:auto"><label for="cr">Rack</label><select id="cr">${opts(racks.map((r) => ({ id: r, name: "Rack " + r })), p.rack, { blank: "Todos" })}</select></div></div>
      ${table([{ label: "Ubicación", html: (l) => `<a href="#/ubicacion/${l.id}">${esc(l.code)}</a>` }, { label: "Materiales", num: true, key: "materials" }, { label: "Valor", num: true, get: (l) => money(l.value) }], d.locations.filter((l) => l.materials))}</div>`;
  $("#cr").onchange = () => (location.hash = "#/contabilidad/ubicaciones" + qs({ rack: $("#cr").value }));
});
route(/^\/contabilidad\/historial$/, async (main, _m, p) => {
  if (!can.cost()) { main.innerHTML = `<div class="alert bad">Tu perfil no puede ver costos.</div>`; return; }
  main.innerHTML = head("Costos y valorización", "Costo de cada entrada y cómo quedó el costo promedio después.") + tabs(COST_TABS, "#/contabilidad/historial") +
    `<div class="card"><div class="field"><label>Material</label><div id="hp"></div></div><div id="hr" class="mt"></div></div>`;
  const show = async (id) => {
    const d = await api(`/api/costs/history?material_id=${id}`), m = d.material;
    $("#hr").innerHTML = `<dl class="detail-list"><dt>Material</dt><dd><a href="#/catalogo/${m.id}">${esc(m.code + " · " + m.description)}</a></dd><dt>Costo promedio actual</dt><dd><b>${money(m.avg_cost)}</b></dd><dt>Último costo</dt><dd>${money(m.last_cost)}</dd><dt>Existencia</dt><dd>${num(m.stock)} ${esc(m.unit)}</dd></dl>` +
      table([{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Folio", key: "folio" }, { label: "Tipo", html: (x) => movBadge(x.type) }, { label: "Cantidad", num: true, get: (x) => num(x.qty) },
        { label: "Costo unitario", num: true, get: (x) => money(x.unit_cost) }, { label: "Importe", num: true, get: (x) => money(x.total_cost) }, { label: "Promedio después", num: true, get: (x) => money(x.avg_after) },
        { label: "Proveedor", key: "supplier", cls: "hide-sm" }, { label: "Registró", key: "user_name", cls: "hide-sm" }], d.history, { empty: "Sin entradas con costo registradas." });
  };
  materialPicker($("#hp"), { onPick: (m) => { history.replaceState(null, "", `#/contabilidad/historial?material=${m.id}`); show(m.id); } });
  if (p.material) show(p.material);
});
route(/^\/contabilidad\/sincosto$/, async (main, _m, p) => {
  if (!can.cost()) { main.innerHTML = `<div class="alert bad">Tu perfil no puede ver costos.</div>`; return; }
  const data = await api("/api/costs/no-cost" + qs({ all: p.all }));
  main.innerHTML = head("Costos y valorización", "Materiales con costo promedio en cero: su valor no se refleja en el inventario hasta que tengan costo (entrada con costo o importación de CONTPAQi).") + tabs(COST_TABS, "#/contabilidad/sincosto") +
    `<label class="check"><input id="na" type="checkbox" ${p.all === "1" ? "checked" : ""}> Incluir los que no tienen existencia</label>` +
    table([{ label: "Código", html: (m) => `<a href="#/catalogo/${m.id}">${esc(m.code)}</a>` }, { label: "Descripción", key: "description" }, { label: "Categoría", key: "category", cls: "hide-sm" },
      { label: "Existencia", num: true, get: (m) => `${num(m.stock)} ${m.unit}` }, { label: "Último costo", num: true, get: (m) => money(m.last_cost) }], data, { empty: "Todos los materiales con existencia tienen costo." });
  $("#na").onchange = (e) => (location.hash = "#/contabilidad/sincosto" + qs({ all: e.target.checked ? "1" : "" }));
});

// ---------------------------------------------------------------- ubicación escaneada (QR de caja)
route(/^\/ubicacion\/(\d+)$/, async (main, [id]) => {
  const d = await api(`/api/locations/${id}/contents`), l = d.location;
  main.innerHTML = head(`Ubicación ${l.code}`, `Rack ${esc(l.rack)} · Sección ${esc(l.section)} · Caja ${esc(l.box)}${l.active ? "" : " · deshabilitada"}`,
    `<a class="btn" href="#/catalogo?location=${encodeURIComponent(l.code)}">Ver en Materiales</a>${canWh() ? `<a class="btn primary" href="#/almacen/salida">Registrar salida</a>` : ""}`) +
    `<div class="card"><h2>Materiales en esta caja</h2>${table([{ label: "Código", html: (m) => `<a href="#/catalogo/${m.id}">${esc(m.code)}</a>` }, { label: "Descripción", key: "description" },
      { label: "Cantidad", num: true, get: (m) => `${num(m.qty)} ${m.unit}` }, ...(can.cost() ? [{ label: "Valor", num: true, get: (m) => money(m.value) }] : [])], d.items, { empty: "La caja está vacía." })}</div>
    ${d.tools.length ? `<div class="card mt"><h2>Herramientas guardadas aquí</h2>${table([{ label: "Código", html: (t) => `<a href="#/herramientas/${t.id}">${esc(t.code)}</a>` }, { label: "Nombre", key: "name" }, { label: "Estatus", get: (t) => S.meta.tool_status[t.status] || t.status }], d.tools)}</div>` : ""}`;
});

// ---------------------------------------------------------------- historial por empleado
route(/^\/empleados\/(\d+)\/historial$/, async (main, [id], p) => {
  const f = Object.fromEntries(Object.entries({ from: p.from, to: p.to, type: p.type }).filter(([, v]) => v));
  const d = await api(`/api/employees/${id}/history?` + new URLSearchParams(f)), e = d.employee;
  const K = { movimiento: ["info", "Almacén"], solicitud: ["warn", "Solicitud"], herramienta: ["vino", "Herramienta"], gasto: ["ok", "Gasto"] };
  const TY = [["", "Todo"], ["movimientos", "Movimientos de almacén"], ["solicitudes", "Solicitudes"], ["herramientas", "Herramientas"], ...(canExp() ? [["gastos", "Gastos"]] : [])];
  main.innerHTML = head(`Historial de ${e.name}`, `${esc(e.code)} · ${esc(e.department || "Sin departamento")}${e.position ? " · " + esc(e.position) : ""}${e.active ? "" : " · inactivo"}`, `<button class="btn" id="x">${icon("xls")}Exportar</button>`,
    can.perm("admin_empleados") ? `<a href="#/admin/empleados">Empleados</a> / Historial` : "") +
    `<form class="filters card" id="hf"><div class="field"><label for="h_from">Desde</label><input id="h_from" type="date" value="${esc(p.from || "")}"></div><div class="field"><label for="h_to">Hasta</label><input id="h_to" type="date" value="${esc(p.to || "")}"></div>
      <div class="field"><label for="h_t">Tipo</label><select id="h_t">${TY.map(([k, l]) => `<option value="${k}" ${(p.type || "") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div><button class="btn" type="submit">Filtrar</button></form>` +
    (d.open_tools.length ? `<div class="alert warn mt">Tiene ${d.open_tools.length} herramienta(s) sin devolver: ${d.open_tools.map((t) => `<a href="#/herramientas/${t.tool_id}">${esc(t.code)}</a>${t.due_date ? " (compromiso " + d10(t.due_date) + ")" : ""}`).join(", ")}</div>` : "") +
    `<div class="mt">${table([{ label: "Fecha", get: (x) => dt(x.date), cls: "nowrap" }, { label: "Registro", html: (x) => `<span class="badge ${K[x.kind][0]}">${K[x.kind][1]}</span>` },
      { label: "Tipo o estatus", html: (x) => (x.kind === "movimiento" ? movBadge(x.type) : esc(x.type)) }, { label: "Folio", html: (x) => (x.link ? `<a href="${x.link}">${esc(x.folio)}</a>` : esc(x.folio)) }, { label: "Detalle", key: "detail" },
      { label: "Cantidad", num: true, get: (x) => (x.qty != null ? `${num(x.qty)} ${x.unit}` : "") }, { label: "Proyecto", key: "project", cls: "hide-sm" }, { label: "Ubicación o situación", get: (x) => x.location || x.status || "", cls: "hide-sm" }], d.items, { empty: "Sin registros en el periodo." })}</div>`;
  $("#hf").onsubmit = (ev) => { ev.preventDefault(); location.hash = `#/empleados/${id}/historial?` + new URLSearchParams(Object.fromEntries(Object.entries({ from: $("#h_from").value, to: $("#h_to").value, type: $("#h_t").value }).filter(([, v]) => v))); };
  $("#x").onclick = () => download(`/api/employees/${id}/history.xlsx?` + new URLSearchParams(f));
});

// ================================================================ REPORTES
route(/^\/reportes$/, async (main, _m, p) => {
  if (!can.reports()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso a reportes.</div>`; return; }
  const d = await api("/api/reports/indicators" + qs({ from: p.from, to: p.to }));
  const c = can.cost();
  const fmtV = c ? money : num;
  const vk = c ? "value" : "qty";
  main.innerHTML = tabs(repTabs(), "#/reportes") + head("Indicadores y reportes", `Periodo del ${d10(d.from)} al ${d10(d.to)}`,
    `<div class="field"><label for="rf" class="sr-only">Desde</label><input id="rf" type="date" value="${d.from}"></div><div class="field"><label for="rt" class="sr-only">Hasta</label><input id="rt" type="date" value="${d.to}"></div>
     <button class="btn" id="x1">${icon("xls")}Indicadores</button><button class="btn" id="x2">${icon("xls")}Consumos</button>`) +
    `<div class="grid g3">${d.metrics.map(metricCard).join("")}</div>
    <div class="grid g4 mt">${c ? `<div class="card kpi"><span class="label">Valor total del inventario</span><span class="value">${money(d.inventory_value)}</span></div>
      <div class="card kpi"><span class="label">Rotación (12 meses)</span><span class="value">${d.rotation ?? "—"}</span><span class="sub">Salidas valorizadas ÷ valor actual</span></div>` : ""}
      <div class="card kpi"><span class="label">Materiales disponibles</span><span class="value">${num(d.summary.available)}</span><span class="sub">de ${num(d.summary.materials)}</span></div>
      <div class="card kpi"><span class="label">Agotados / en mínimo</span><span class="value">${num(d.summary.out_of_stock)} / ${num(d.summary.at_min)}</span></div></div>
    <div class="grid g2 mt"><div class="card"><h2>Materiales de mayor consumo</h2>${bars(d.top_consumed.map((x) => ({ ...x, label: x.code + " · " + x.description })), { valueKey: vk, fmt: fmtV })}</div>
      <div class="card"><h2>Consumo por departamento</h2>${bars(d.by_department, { valueKey: vk, fmt: fmtV })}</div>
      <div class="card"><h2>Consumo por proyecto</h2>${bars(d.by_project, { valueKey: vk, fmt: fmtV })}</div>
      <div class="card"><h2>Compras por mes</h2>${c ? columns(d.purchases, { fmt: (v) => "$" + nf.format(Math.round((v || 0) / 1000)) + "k" }) : columns(d.purchases, { valueKey: "orders", fmt: num })}</div>
      <div class="card"><h2>Diferencias en conteos físicos</h2>${table([{ label: "Conteo", key: "folio" }, { label: "Fecha", get: (x) => d10(x.applied_at) }, { label: "Diferencia", num: true, get: (x) => nf.format(x.diff_pct) + "%" }], d.count_diffs, { empty: "Sin conteos aplicados." })}</div>
      <div class="card"><h2>Materiales agotados</h2>${table([{ label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "Mínimo", num: true, get: (x) => num(x.min_stock) }], d.out_of_stock, { empty: "Ningún material agotado." })}</div></div>
    <div class="card mt"><h2>Materiales sin movimiento (sin salidas en ${d.idle_days} días)</h2>${table([{ label: "Código", key: "code" }, { label: "Descripción", key: "description" }, { label: "Existencia", num: true, get: (x) => `${num(x.stock)} ${x.unit}` },
      ...(c ? [{ label: "Valor detenido", num: true, get: (x) => money(x.value) }] : []), { label: "Último movimiento", get: (x) => dt(x.last_move) }], d.idle, { empty: "Todos los materiales tienen movimiento." })}</div>`;
  const go = () => (location.hash = "#/reportes" + qs({ from: $("#rf").value, to: $("#rt").value }));
  $("#rf").onchange = go; $("#rt").onchange = go;
  $("#x1").onclick = () => download("/api/export/indicadores");
  $("#x2").onclick = () => download("/api/export/consumo" + qs({ from: d.from, to: d.to }));
});

const repTabs = () => [["#/reportes", "Inventario"], ["#/reportes/almacen", "Almacén"], ["#/reportes/herramientas", "Herramientas"],
  ...(canExp() || canPrj() || canBudget() ? [["#/reportes/administrativos", "Administrativos"]] : [])];
const repLink = (label, path, desc) => `<div class="card"><h2>${esc(label)}</h2><p class="muted small">${desc}</p><button class="btn sm" data-dl="${esc(path)}">${icon("xls")}Descargar Excel</button></div>`;
const bindDl = (root, extra = () => "") => $$("[data-dl]", root).forEach((b) => (b.onclick = () => download(b.dataset.dl + extra(b.dataset.dl))));
route(/^\/reportes\/almacen$/, async (main) => {
  if (!can.reports()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso a reportes.</div>`; return; }
  main.innerHTML = tabs(repTabs(), "#/reportes/almacen") + head("Reportes de almacén", "Elige el periodo y descarga. Los costos solo aparecen si tu perfil los puede ver.") +
    `<form class="filters card"><div class="field"><label for="ra">Desde</label><input id="ra" type="date" value="${today().slice(0, 8)}01"></div><div class="field"><label for="rb">Hasta</label><input id="rb" type="date" value="${today()}"></div></form>
    <div class="grid g3 mt">${repLink("Existencias actuales", "/api/export/existencias", "Existencia, apartado, disponible, sin ubicar y ubicaciones de cada material.")}
      ${repLink("Movimientos", "/api/export/movimientos", "Entradas, salidas, devoluciones, ajustes y transferencias del periodo.")}
      ${repLink("Control diario", "/api/export/diario", "Movimientos por día con responsable y ubicación.")}
      ${repLink("Solicitudes", "/api/export/solicitudes", "Solicitudes con su estatus, solicitante y proyecto.")}
      ${repLink("Consumo por departamento y proyecto", "/api/export/consumo", "Salidas del periodo agrupadas.")}
      ${repLink("Compras", "/api/export/compras", "Órdenes de compra y su recepción.")}</div>`;
  bindDl(main, (path) => (path.includes("existencias") ? "" : qs({ from: $("#ra").value, to: $("#rb").value, date: $("#rb").value })));
});
route(/^\/reportes\/herramientas$/, async (main) => {
  const d = await api("/api/reports/tools");
  main.innerHTML = tabs(repTabs(), "#/reportes/herramientas") + head("Reportes de herramientas", "", `<button class="btn" data-dl="/api/export/herramientas">${icon("xls")}Catálogo</button><button class="btn" data-dl="/api/export/prestamos">${icon("xls")}Préstamos</button>`) +
    `<div class="grid g2"><div class="card"><h2>Por estatus</h2>${bars(d.by_status, { fmt: num })}</div><div class="card"><h2>Empleados con más préstamos</h2>${bars(d.by_employee, { fmt: num })}</div></div>
    <div class="card mt"><h2>Herramientas fuera del almacén</h2>${table([{ label: "Folio", key: "folio" }, { label: "Herramienta", html: (x) => `<a href="#/herramientas/${x.tool_id}">${esc(x.code + " · " + x.name)}</a>` },
      { label: "Empleado", key: "employee" }, { label: "Departamento", key: "department", cls: "hide-sm" }, { label: "Desde", get: (x) => d10(x.loaned_at) }, { label: "Compromiso", html: (x) => `${d10(x.due_date)} ${x.overdue ? '<span class="badge bad">Vencido</span>' : ""}` }], d.open, { empty: "Todas las herramientas están en el almacén." })}</div>`;
  bindDl(main);
});
route(/^\/reportes\/administrativos$/, async (main) => {
  main.innerHTML = tabs(repTabs(), "#/reportes/administrativos") + head("Reportes administrativos", "Gastos, proyectos y control presupuestal. Cada reporte respeta los permisos de tu perfil.") +
    `<div class="grid g3">${canExp() ? repLink("Gastos", "/api/expenses/export", "Todos los gastos con su estatus, proyecto, proveedor y monto.") : ""}
      ${canPrj() ? repLink("Proyectos", "/api/projects/export", "Datos generales y presupuesto por categoría.") : ""}
      ${canBudget() ? repLink("Control presupuestal", "/api/budget/export", "Asignado, autorizado, comprometido, ejercido, pagado, disponible y semáforo por categoría.") : ""}</div>
    <div class="row mt">${canExp() ? `<a class="btn" href="#/gastos?view=resumen">Ver resumen de gastos</a>` : ""}${canBudget() ? `<a class="btn" href="#/presupuesto">Ver control presupuestal</a>` : ""}</div>`;
  bindDl(main);
});

// ================================================================ CONTPAQi
route(/^\/contpaqi$/, async (main) => {
  if (!can.sync()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso a la integración.</div>`; return; }
  const [pend, log] = await Promise.all([api("/api/contpaqi/pending"), api("/api/contpaqi/log")]);
  const card = (k, t, txt) => `<div class="card"><h2>${t}</h2><p class="muted small">${txt}</p><div class="row"><button class="btn sm" data-tpl="${k}">${icon("xls")}Descargar plantilla</button>
    <label class="btn sm primary" for="f_${k}">Importar archivo</label><input id="f_${k}" type="file" accept=".xlsx,.csv" class="sr-only" data-imp="${k}"></div><div class="small mt" id="r_${k}"></div></div>`;
  main.innerHTML = head("Integración con CONTPAQi Comercial", "Intercambio por archivos Excel. CONTPAQi manda en catálogo, proveedores y costos de compra; la app manda en existencias, solicitudes y salidas.") +
    `<div class="alert info">Orden recomendado: 1) proveedores, 2) productos, 3) compras. Las compras importadas quedan en «Compras sin cargar» hasta que Almacén registre la entrada. Una compra ya importada no se duplica.</div>
    <div class="grid g3">${card("proveedores", "1. Proveedores", "Alta o actualización por clave de proveedor.")}${card("productos", "2. Productos (catálogo)", "Alta o actualización por código. No cambia existencias.")}${card("compras", "3. Compras", "Cada folio de CONTPAQi se vuelve una orden pendiente de cargar.")}</div>
    ${can.perm("importar") ? `<div class="card mt"><h2>4. Importar Inventario Actual Global</h2><p class="muted small">Sube el Excel del reporte <b>Inventario Actual Global</b> de CONTPAQi Comercial Premium. Primero verás la conciliación producto por producto; nada cambia hasta que se autorice. Las diferencias se registran como ajuste de conciliación (no como compra), lo que entra queda «sin ubicar» y estos ajustes no regresan a CONTPAQi.</p>
      <div class="row"><label class="btn primary" for="f_inv">${icon("sync")}Subir reporte y ver conciliación</label><input id="f_inv" type="file" accept=".xlsx" class="sr-only"></div><div id="r_inv" class="mt"></div>
      <h3 class="mt">Historial de importaciones de existencias</h3><div id="inv_hist">${loading()}</div></div>` : ""}
    <div class="card mt"><h2>Enviar movimientos a CONTPAQi</h2><p>Movimientos pendientes de enviar: <b style="font-size:20px">${pend.pending}</b></p>
      <p class="muted small">Genera un Excel con entradas, salidas, devoluciones y ajustes en el formato de la plantilla, para importarlo en CONTPAQi Comercial. Al marcar como enviados ya no vuelven a salir en el siguiente archivo.</p>
      <div class="row"><button class="btn" id="dl">Solo descargar</button><button class="btn primary" id="dlm" ${pend.pending ? "" : "disabled"}>Descargar y marcar como enviados</button></div></div>
    <div class="card mt"><h2>Bitácora de sincronización</h2>${table([{ label: "Fecha", get: (x) => dt(x.created_at) }, { label: "Dirección", get: (x) => (x.direction === "entrada" ? "CONTPAQi → App" : "App → CONTPAQi") }, { label: "Tipo", key: "kind" },
      { label: "Resultado", html: (x) => `<span class="badge ${x.status === "ok" ? "ok" : x.status === "parcial" ? "warn" : "bad"}">${esc(x.status)}</span>` }, { label: "Registros", num: true, key: "records" }, { label: "Detalle", key: "detail" }, { label: "Usuario", key: "user_name" }], log, { empty: "Sin sincronizaciones." })}</div>`;
  $$("[data-tpl]").forEach((b) => (b.onclick = () => download(`/api/contpaqi/template/${b.dataset.tpl}`)));
  $$("[data-imp]").forEach((i) => (i.onchange = () => run(null, async () => {
    const k = i.dataset.imp, fd = new FormData(); fd.append("file", i.files[0]);
    const r = await api(`/api/contpaqi/import/${k}`, { method: "POST", body: fd });
    $("#r_" + k).innerHTML = `<div class="alert ${r.errors.length ? "warn" : "ok"}">Nuevos: ${r.created} · Actualizados: ${r.updated} · Omitidos: ${r.skipped}${r.errors.length ? "<br>" + r.errors.slice(0, 8).map(esc).join("<br>") : ""}</div>`;
    toast("Importación terminada.", "ok"); i.value = "";
  })));
  if ($("#f_inv")) {
    const IST = { vista_previa: ["Vista previa", "warn"], aplicada: ["Aplicada", "ok"], cancelada: ["Cancelada", ""] };
    const hist = await api("/api/contpaqi/inventory");
    $("#inv_hist").innerHTML = table([{ label: "Folio", key: "folio" }, { label: "Fecha", get: (x) => dt(x.created_at) }, { label: "Usuario", key: "user_name" }, { label: "Archivo", key: "file_name" },
      { label: "Fecha de corte", get: (x) => d10(x.cutoff_date) }, { label: "Procesados", num: true, key: "processed" }, { label: "Actualizados", num: true, key: "updated" }, { label: "Sin cambios", num: true, key: "unchanged" },
      { label: "Con error", num: true, key: "errors" }, { label: "Diferencias", num: true, key: "differences" }, { label: "Por revisar", num: true, key: "review" },
      { label: "Estatus", html: (x) => `<span class="badge ${IST[x.status][1]}">${IST[x.status][0]}</span>` }], hist, { onRow: true, empty: "Aún no se ha importado el inventario." });
    bindRows($("#inv_hist"), hist, (x) => (location.hash = `#/contpaqi/inventario/${x.id}`));
    const send = async (file, mapping) => {
      const fd = new FormData(); fd.append("file", file); if (mapping) fd.append("mapping", JSON.stringify(mapping));
      const r = await api("/api/contpaqi/inventory/preview", { method: "POST", body: fd });
      if (!r.needs_mapping) { location.hash = `#/contpaqi/inventario/${r.id}`; return; }
      const sel = (k) => `<select data-map="${k}"><option value="">No viene en el archivo</option>${r.headers.map((h, i) => `<option value="${i}">${esc(h || `(columna ${i + 1} sin título)`)}</option>`).join("")}</select>`;
      const ok = await modal({ title: "Relacionar columnas del archivo", wide: true, body: `<p class="small muted">No reconocí el formato automáticamente. Indica qué columna corresponde a cada dato. Código y existencia son obligatorios.</p>
        <div class="form-grid">${Object.entries(r.fields).map(([k, l]) => `<div class="field"><label>${esc(l)}</label>${sel(k)}</div>`).join("")}</div>
        <h3 class="mt">Primeros renglones</h3><div class="table-wrap"><table><thead><tr>${r.headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${r.sample.map((row) => `<tr>${row.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`,
        actions: [{ label: "Cancelar" }, { label: "Continuar", cls: "primary", run: (ov) => Object.fromEntries($$("[data-map]", ov).map((x) => [x.dataset.map, x.value])) }] });
      if (ok) await send(file, ok);
    };
    $("#f_inv").onchange = (e) => run(null, async () => { const f = e.target.files[0]; e.target.value = ""; if (f) { $("#r_inv").innerHTML = loading(); try { await send(f); } finally { $("#r_inv").innerHTML = ""; } } });
  }
  $("#dl").onclick = () => download("/api/contpaqi/export-movements");
  $("#dlm").onclick = async () => { if (await confirmBox("Marcar como enviados", "Confirma que vas a importar este archivo en CONTPAQi. Los movimientos quedarán marcados como enviados.", "Descargar y marcar")) { download("/api/contpaqi/export-movements?mark=1"); setTimeout(router, 1500); } };
});

// ---------------------------------------------------------------- conciliación del Inventario Actual Global
const IMP_ST = { sin_diferencia: ["Sin diferencias", "ok"], diferencia_positiva: ["Diferencia positiva", "info"], diferencia_negativa: ["Diferencia negativa", "vino"],
  no_encontrado: ["Producto no encontrado", "warn"], duplicado: ["Producto duplicado", "bad"], invalido: ["Registro inválido", "bad"], pendiente_revision: ["Pendiente de revisión", "warn"], no_inventariable: ["No inventariable", ""], negativo_a_cero: ["Negativo: en 0 hasta conteo", "warn"] };
route(/^\/contpaqi\/inventario\/(\d+)$/, async (main, [id], p) => {
  const d = await api(`/api/contpaqi/inventory/${id}` + qs({ status: p.st }));
  const all = p.st ? await api(`/api/contpaqi/inventory/${id}`) : d;
  const sm = all.summary, preview = d.status === "vista_previa", canApply = preview && can.perm("autorizar_ajustes");
  const chip = (k, label, n) => `<a class="chip ${p.st === k || (!p.st && !k) ? "on" : ""}" href="#/contpaqi/inventario/${id}${k ? "?st=" + k : ""}">${esc(label)} <b>${num(n || 0)}</b></a>`;
  const decide = all.lines.filter((l) => l.needs_decision);
  const pos = all.lines.filter((l) => l.status === "diferencia_positiva"), neg = all.lines.filter((l) => l.status === "diferencia_negativa"), zero = all.lines.filter((l) => l.status === "negativo_a_cero");
  main.innerHTML = head(`Conciliación ${d.folio}`, `${esc(d.file_name)} · Fecha de corte <b>${d10(d.cutoff_date)}</b>${d.period_text ? ` · ${esc(d.period_text)}` : ""} · <span class="badge ${d.status === "aplicada" ? "ok" : d.status === "cancelada" ? "" : "warn"}">${d.status === "vista_previa" ? "Vista previa: aún no se aplica" : d.status === "aplicada" ? `Aplicada por ${esc(d.applied_name)} · ${dt(d.applied_at)}` : "Cancelada"}</span>`,
    `<button class="btn" id="xls">${icon("xls")}Exportar</button>${preview && can.perm("importar") ? `<button class="btn danger" id="cancel">Cancelar vista previa</button>` : ""}${canApply ? `<button class="btn primary" id="apply">Autorizar y aplicar</button>` : ""}`,
    `<a href="#/contpaqi">CONTPAQi</a> / ${esc(d.folio)}`) +
    (preview ? `<div class="alert info">Al aplicar: ${num(pos.length)} productos suben (quedan <b>sin ubicar</b> hasta que Almacén los acomode) y ${num(neg.length)} bajan. ${zero.length ? `${num(zero.length)} vienen negativos en CONTPAQi: quedan en 0 hasta que se haga el conteo físico. ` : ""}Los marcados «Pendiente de revisión», no encontrados, duplicados e inválidos no se tocan. Fotos, datos y ubicaciones de la app se conservan.${canApply ? "" : " Para aplicar se necesita el permiso «Autorizar ajustes»."}</div>` : "") +
    `<div class="chips">${chip("", "Todos", d.processed)}${Object.entries(IMP_ST).map(([k, [l]]) => chip(k, l, sm[k])).join("")}${chip("decidir", "Unidad (N): por decidir", all.decisions)}</div>` +
    (preview && decide.length && !p.st ? `<div class="card mt"><h2>Productos con unidad «(N)»</h2><p class="muted small">Ya vienen marcados como <b>no inventariables</b>: siguen en el catálogo pero sin existencias ni ubicación. Desmarca los que sí se guardan en almacén; esos se concilian como material normal. Después se puede cambiar en la ficha de cada material.</p>
      <div class="row"><button class="btn sm" id="selall">Marcar todos</button><button class="btn sm ghost" id="selnone">Desmarcar todos</button><b id="selcnt"></b></div>
      <div class="table-wrap mt" style="max-height:360px;overflow:auto"><table><thead><tr><th>No inventariable</th><th>Código</th><th>Nombre</th><th class="num">Existencia CONTPAQi</th></tr></thead><tbody>
      ${decide.map((l) => `<tr><td><input type="checkbox" data-ni="${l.id}" checked aria-label="${esc(l.code)} no inventariable"></td><td>${esc(l.code)}</td><td>${esc(l.description)}</td><td class="num">${num(l.qty_contpaqi)}</td></tr>`).join("")}</tbody></table></div></div>` : "") +
    `<div class="mt">${table([{ label: "Código", key: "code", cls: "nowrap" }, { label: "Descripción", key: "description" }, { label: "Unidad", key: "unit" },
      { label: "Existencia app", num: true, get: (l) => num(l.qty_app) }, { label: "Existencia CONTPAQi", num: true, get: (l) => num(l.qty_contpaqi) },
      { label: "Diferencia", num: true, html: (l) => (l.diff == null ? "—" : `<b style="color:${l.diff < 0 ? "var(--bad)" : l.diff > 0 ? "var(--info)" : "inherit"}">${l.diff > 0 ? "+" : ""}${num(l.diff)}</b>`) },
      { label: "Estatus", html: (l) => `<span class="badge ${IMP_ST[l.status]?.[1] || ""}">${IMP_ST[l.status]?.[0] || esc(l.status)}</span>${l.applied ? ' <span class="badge ok">Aplicado</span>' : ""}` },
      { label: "Acción propuesta", get: (l) => l.action || "" }, { label: "Motivo", get: (l) => [l.reason, l.contpaqi_error ? `Error CONTPAQi ${l.contpaqi_error}` : ""].filter(Boolean).join(" · ") }],
      d.lines.slice(0, 1500), { empty: "Sin registros con ese estatus." })}</div>`;
  $("#xls").onclick = () => download(`/api/contpaqi/inventory/${id}/export`);
  const cnt = () => $("#selcnt") && ($("#selcnt").textContent = `${$$("[data-ni]:checked").length} marcados`);
  $$("[data-ni]").forEach((c) => (c.onchange = cnt)); cnt();
  if ($("#selall")) { $("#selall").onclick = () => { $$("[data-ni]").forEach((c) => (c.checked = true)); cnt(); }; $("#selnone").onclick = () => { $$("[data-ni]").forEach((c) => (c.checked = false)); cnt(); }; }
  if ($("#cancel")) $("#cancel").onclick = (e) => run(e.target, async () => { if (await confirmBox("Cancelar vista previa", "No se aplicará ningún cambio.", "Cancelar vista previa", "danger")) { await post(`/api/contpaqi/inventory/${id}/cancel`); location.hash = "#/contpaqi"; } });
  if ($("#apply")) $("#apply").onclick = (e) => run(e.target, async () => {
    const ni = $$("[data-ni]:checked").map((c) => +c.dataset.ni);
    if (!(await confirmBox("Autorizar conciliación", `Se registrarán ajustes de conciliación para ${pos.length + neg.length} productos y ${ni.length} se marcarán como no inventariables. Esta acción queda registrada a tu nombre.`, "Autorizar y aplicar"))) return;
    const r = await post(`/api/contpaqi/inventory/${id}/apply`, { non_inventoriable: ni });
    toast(`Conciliación aplicada: ${r.updated} productos actualizados.`, "ok"); location.hash = `#/contpaqi/inventario/${id}`; router();
  });
});

// ================================================================ ADMINISTRACIÓN
const admTabs = () => (can.admin()
  ? [["#/admin", "Usuarios"], ["#/admin/empleados", "Empleados"], ["#/admin/ubicaciones", "Ubicaciones"], ["#/admin/catalogos", "Catálogos"], ["#/admin/permisos", "Permisos"], ["#/admin/config", "Metas y parámetros"], ["#/admin/actividad", "Registro de actividad"]]
  : [...(can.perm("admin_empleados") ? [["#/admin/empleados", "Empleados"]] : []), ["#/admin/config", "Metas y parámetros"], ["#/admin/actividad", "Registro de actividad"]]);
route(/^\/admin$/, async (main) => {
  if (!can.admin()) { location.hash = "#/admin/actividad"; return; }
  const data = await api("/api/users");
  const roleL = Object.fromEntries(S.meta.roles.map((r) => [r.id, r.label]));
  main.innerHTML = head("Administración", "Usuarios, perfiles y permiso de jefe de área.", `<button class="btn primary" id="new">${icon("plus")}Nuevo usuario</button>`) + tabs(admTabs(), "#/admin") +
    table([{ label: "Usuario", key: "username" }, { label: "Nombre", key: "name" }, { label: "Perfil", get: (u) => roleL[u.role] }, { label: "Departamento", key: "department" },
      { label: "Jefe de área", html: (u) => (u.is_head ? '<span class="badge vino">Sí</span>' : "") }, { label: "Estatus", html: (u) => (u.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>') },
      { label: "Contraseña", html: (u) => (u.must_change ? '<span class="badge warn">Por cambiar</span>' : "") },
      { label: "", html: (u) => (u.role === "admin" ? '<span class="small muted">Acceso total</span>' : `<button class="btn sm" data-acc="${u.id}">Accesos</button>`) }], data, { onRow: true });
  $$("[data-acc]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); accessModal(+b.dataset.acc); }));
  const form = async (u = {}) => {
    const r = await modal({ title: u.id ? `Editar ${u.username}` : "Nuevo usuario", body: `<div class="form-grid">
      <div class="field"><label for="u_user">Usuario *</label><input id="u_user" type="text" value="${esc(u.username || "")}"></div><div class="field"><label for="u_name">Nombre *</label><input id="u_name" type="text" value="${esc(u.name || "")}"></div>
      <div class="field"><label for="u_mail">Correo</label><input id="u_mail" type="email" value="${esc(u.email || "")}"></div><div class="field"><label for="u_role">Perfil *</label><select id="u_role">${opts(S.meta.roles, u.role, { label: "label" })}</select></div>
      <div class="field"><label for="u_dept">Departamento</label><select id="u_dept">${opts(S.meta.departments, u.department_id, { blank: "—" })}</select></div>
      <div class="field"><label for="u_pw">${u.id ? "Nueva contraseña (opcional)" : "Contraseña inicial *"}</label><input id="u_pw" type="password" autocomplete="new-password"><span class="hint">Mínimo 8 caracteres. Se pide cambiarla al ingresar.</span></div>
      <label class="check"><input id="u_head" type="checkbox" ${u.is_head ? "checked" : ""}> Jefe de área (autoriza solicitudes de su departamento)</label>
      <label class="check"><input id="u_act" type="checkbox" ${u.active === 0 ? "" : "checked"}> Activo</label></div>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
        const b = { username: $("#u_user", ov).value, name: $("#u_name", ov).value, email: $("#u_mail", ov).value, role: $("#u_role", ov).value, department_id: $("#u_dept", ov).value, is_head: $("#u_head", ov).checked, active: $("#u_act", ov).checked };
        if ($("#u_pw", ov).value) b.password = $("#u_pw", ov).value;
        return u.id ? put(`/api/users/${u.id}`, b) : post("/api/users", b);
      } }] });
    if (r) { toast("Usuario guardado.", "ok"); S.meta = await api("/api/meta"); router(); }
  };
  $("#new").onclick = () => form();
  bindRows(main, data, form);
});

// Accesos de un usuario: módulos que ve y funciones que puede hacer, encima de lo que da su perfil.
const MODULE_RULE = { mod_almacen: "Perfil Almacén o un permiso de almacén", mod_herramientas: "Perfil Almacén o permiso de herramientas", mod_compras: "Perfil Compras, Almacén, Contabilidad o Gerencia",
  mod_proveedores: "Perfil Compras, Almacén, Contabilidad o Gerencia", mod_gastos: "Permiso Registrar o Autorizar gastos", mod_proyectos: "Permiso Ver proyectos o Administrar presupuestos",
  mod_presupuesto: "Permiso Administrar presupuestos, o Ver proyectos + Ver costos", mod_inventario_fisico: "Perfil Almacén, Gerencia o Contabilidad", mod_costos: "Permiso Ver costos",
  mod_reportes: "Perfil Almacén, Compras, Contabilidad o Gerencia", mod_contpaqi: "Perfil Compras o Contabilidad", mod_admin: "Perfil Gerencia" };
async function accessModal(uid) {
  const d = await api(`/api/users/${uid}/permissions`);
  const eff = new Set(d.effective), role = new Set(d.role_perms);
  const row = (k, label, hint) => `<tr><td><label class="check" style="margin:0"><input type="checkbox" data-pm="${k}" ${eff.has(k) ? "checked" : ""}> ${esc(label.replace("Módulo · ", ""))}</label>${hint ? `<div class="small muted">Necesita: ${esc(hint)}</div>` : ""}</td>
    <td class="small" data-src="${k}"></td></tr>`;
  const r = await modal({ title: `Accesos de ${d.user.name}`, wide: true, body: `<p class="muted small">Perfil: <b>${esc(d.user.role_label)}</b>. Lo marcado es lo que esta persona ve y puede hacer. Lo que cambies aquí aplica solo a este usuario; lo demás sigue lo que diga su perfil en «Permisos». Quitar un módulo lo oculta del menú y el servidor bloquea su información.</p>
    <div class="grid g2"><div><h3>Módulos del menú</h3><div class="table-wrap"><table><tbody>${d.modules.map(([k, l]) => row(k, l, MODULE_RULE[k])).join("")}</tbody></table></div><p class="small muted">«Mi perfil» siempre está disponible.</p></div>
    <div><h3>Funciones</h3><div class="table-wrap"><table><tbody>${d.permissions.map(([k, l]) => row(k, l)).join("")}</tbody></table></div></div></div>`,
    onOpen: (ov) => {
      const mark = () => $$("[data-pm]", ov).forEach((i) => { const k = i.dataset.pm, diff = i.checked !== role.has(k); $(`[data-src="${k}"]`, ov).innerHTML = diff ? `<span class="badge vino">${i.checked ? "Agregado" : "Quitado"} para este usuario</span>` : `<span class="muted">Según perfil</span>`; });
      $$("[data-pm]", ov).forEach((i) => (i.onchange = mark)); mark();
    },
    actions: [{ label: "Cancelar" }, { label: "Restablecer al perfil", run: async () => { if (!(await confirmBox("Restablecer accesos", `${d.user.name} quedará con los accesos de su perfil (${d.user.role_label}).`, "Restablecer"))) return false; return put(`/api/users/${uid}/permissions`, { reset: true }); } },
      { label: "Guardar accesos", cls: "primary", run: (ov) => put(`/api/users/${uid}/permissions`, { perms: Object.fromEntries($$("[data-pm]", ov).map((i) => [i.dataset.pm, i.checked])) }) }] });
  if (r) { toast("Accesos guardados. Se aplican la próxima vez que esa persona abra o recargue la app.", "ok"); router(); }
}

route(/^\/admin\/catalogos$/, async (main) => {
  if (!can.admin()) return;
  const [depts, items] = await Promise.all([api("/api/catalog/departments"), api("/api/catalog-items")]);
  S.meta = await api("/api/meta");
  const toggle = (on, attrs) => `<button class="btn sm ${on ? "ghost" : ""}" ${attrs}>${on ? "Desactivar" : "Activar"}</button>`;
  const kinds = S.meta.catalog_kinds;
  const BUDGET = { costo: "Costo operativo", margen: "Margen", contingencia: "Contingencia" };
  const itemBlock = (k) => {
    const list = items.filter((x) => x.kind === k);
    return `<div class="card"><h2>${esc(kinds[k])}</h2>${table([{ label: "Nombre", key: "name" },
      ...(k === "categorias_presupuestales" ? [{ label: "Tipo", get: (x) => BUDGET[x.extra] || "—" }] : []),
      { label: "Estatus", html: (x) => (x.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>') },
      { label: "", html: (x) => `<button class="btn sm" data-edit-item="${x.id}">Editar</button> ${toggle(x.active, `data-tog-item="${x.id}"`)}` }], list,
      { empty: "Sin opciones. Agrega las que maneja Solmei." })}<button class="btn sm mt" data-new-item="${k}">${icon("plus")}Agregar</button></div>`;
  };
  main.innerHTML = head("Administración", "Listas que alimentan los formularios, filtros y reportes.") + tabs(admTabs(), "#/admin/catalogos") +
    `<div class="grid g2"><div class="card"><h2>Departamentos</h2><p class="muted small">Los inactivos ya no aparecen en las listas, pero conservan su historial.</p>${table([{ label: "Nombre", key: "name" },
      { label: "Empleados", num: true, key: "employees" }, { label: "Estatus", html: (x) => (x.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>') },
      { label: "", html: (x) => `<button class="btn sm" data-ren-dept="${x.id}">Editar</button> ${toggle(x.active, `data-tog-dept="${x.id}"`)}` }], depts)}<button class="btn sm mt" data-new="departments">${icon("plus")}Agregar</button></div>
    <div class="card"><h2>Proyectos y centros de costo</h2>${table([{ label: "Clave", key: "code" }, { label: "Nombre", key: "name" }], S.meta.projects)}<div class="row mt"><button class="btn sm" data-new="projects">${icon("plus")}Agregar rápido</button>${canPrj() ? `<a class="btn sm" href="#/proyectos">Administrar en Proyectos</a>` : ""}</div></div>
    <div class="card"><h2>Categorías de materiales</h2>${table([{ label: "Nombre", key: "name" }], S.meta.categories)}<button class="btn sm mt" data-new="categories">${icon("plus")}Agregar</button></div>
    ${Object.keys(kinds).map(itemBlock).join("")}</div>`;
  $$("[data-new]").forEach((b) => (b.onclick = async () => {
    const k = b.dataset.new, proj = k === "projects";
    const r = await modal({ title: "Agregar", body: `${proj ? `<div class="field"><label for="c_code">Clave</label><input id="c_code" type="text"></div>` : ""}<div class="field mt"><label for="c_name">Nombre</label><input id="c_name" type="text"></div>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => post(`/api/catalog/${k}`, proj ? { code: $("#c_code", ov).value, name: $("#c_name", ov).value } : { name: $("#c_name", ov).value }) }] });
    if (r) { toast("Guardado.", "ok"); router(); }
  }));
  $$("[data-tog-dept]").forEach((b) => (b.onclick = () => run(b, async () => {
    const d = depts.find((x) => x.id === +b.dataset.togDept);
    if (d.active && !(await confirmBox("Desactivar departamento", `${d.name} dejará de aparecer en las listas. Su historial se conserva.${d.employees ? ` Tiene ${d.employees} empleado(s) activo(s): cámbialos de departamento para que sus registros nuevos queden bien.` : ""}`, "Desactivar", "danger"))) return;
    await put(`/api/catalog/departments/${d.id}`, { name: d.name, active: !d.active }); toast("Departamento actualizado.", "ok"); router();
  })));
  $$("[data-ren-dept]").forEach((b) => (b.onclick = async () => {
    const d = depts.find((x) => x.id === +b.dataset.renDept);
    const r = await modal({ title: "Editar departamento", body: `<div class="field"><label for="dn">Nombre *</label><input id="dn" type="text" value="${esc(d.name)}"><span class="hint">El cambio se refleja también en el historial, porque se guarda el mismo departamento.</span></div>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => put(`/api/catalog/departments/${d.id}`, { name: $("#dn", ov).value, active: !!d.active }) }] });
    if (r) { toast("Departamento actualizado.", "ok"); router(); }
  }));
  const itemForm = async (it) => {
    const k = it.kind;
    const r = await modal({ title: it.id ? "Editar opción" : `Agregar · ${kinds[k]}`, body: `<div class="field"><label for="ci_name">Nombre *</label><input id="ci_name" type="text" value="${esc(it.name || "")}"></div>
      ${k === "categorias_presupuestales" ? `<div class="field mt"><label for="ci_extra">Tipo de concepto</label><select id="ci_extra">${opts(Object.entries(BUDGET).map(([id, name]) => ({ id, name })), it.extra || "costo")}</select><span class="hint">Distingue costos operativos de margen y contingencia en el control presupuestal.</span></div>` : ""}`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
        const b = { kind: k, name: $("#ci_name", ov).value, extra: $("#ci_extra", ov)?.value };
        return it.id ? put(`/api/catalog-items/${it.id}`, { ...b, active: !!it.active }) : post("/api/catalog-items", b);
      } }] });
    if (r) { toast("Guardado.", "ok"); router(); }
  };
  $$("[data-new-item]").forEach((b) => (b.onclick = () => itemForm({ kind: b.dataset.newItem })));
  $$("[data-edit-item]").forEach((b) => (b.onclick = () => itemForm(items.find((x) => x.id === +b.dataset.editItem))));
  $$("[data-tog-item]").forEach((b) => (b.onclick = () => run(b, async () => {
    const it = items.find((x) => x.id === +b.dataset.togItem);
    await put(`/api/catalog-items/${it.id}`, { name: it.name, active: !it.active }); toast("Actualizado.", "ok"); router();
  })));
});

// ---------------------------------------------------------------- empleados
route(/^\/admin\/empleados$/, async (main, _m, p) => {
  if (!can.perm("admin_empleados")) { location.hash = "#/inicio"; return; }
  const data = await api("/api/employees" + qs({ q: p.q, department_id: p.dept, active: p.st }));
  const users = can.admin() ? await api("/api/users") : (S.meta.users || []);
  const allDepts = can.admin() ? await api("/api/catalog/departments") : S.meta.departments;
  main.innerHTML = head("Administración", "Catálogo de empleados. Alimenta las listas de retiros, préstamos, solicitudes y gastos.",
    `<button class="btn" id="tpl">${icon("xls")}Plantilla</button><button class="btn" id="imp">${icon("sync")}Importar Excel</button><button class="btn" id="xls">${icon("xls")}Exportar</button><button class="btn primary" id="new">${icon("plus")}Nuevo empleado</button>`) +
    tabs(admTabs(), "#/admin/empleados") +
    `<form class="card" id="ef"><div class="grid g4"><div class="field"><label for="eq">Buscar</label><input id="eq" type="search" value="${esc(p.q || "")}" placeholder="Nombre, ID o puesto"></div>
      <div class="field"><label for="ed">Departamento</label><select id="ed">${opts(allDepts, p.dept, { blank: "Todos" })}</select></div>
      <div class="field"><label for="es">Estatus</label><select id="es"><option value="">Todos</option><option value="1" ${p.st === "1" ? "selected" : ""}>Activos</option><option value="0" ${p.st === "0" ? "selected" : ""}>Inactivos</option></select></div>
      <div class="field"><label>&nbsp;</label><div class="row"><button class="btn primary" type="submit">Filtrar</button><a class="btn ghost" href="#/admin/empleados">Limpiar</a></div></div></div></form>
    <p class="muted small">${num(data.length)} empleado(s) encontrado(s).</p>` +
    table([{ label: "ID", key: "code", cls: "nowrap" }, { label: "Nombre", key: "name" }, { label: "Departamento", key: "department" }, { label: "Puesto", key: "position" },
      { label: "Usuario", key: "username" }, { label: "Estatus", html: (e) => (e.active ? '<span class="badge ok">Activo</span>' : '<span class="badge">Inactivo</span>') },
      { label: "", html: (e) => `<a class="btn sm" href="#/empleados/${e.id}/historial">Historial</a>` }], data,
      { onRow: true, empty: "Todavía no hay empleados. Agrégalos uno por uno o importa la plantilla de Excel." });
  $("#ef").onsubmit = (e) => { e.preventDefault(); location.hash = "#/admin/empleados" + qs({ q: $("#eq").value.trim(), dept: $("#ed").value, st: $("#es").value }); };
  $("#tpl").onclick = () => download("/api/employees/template");
  $("#xls").onclick = () => download("/api/employees/export");
  const form = async (e = {}) => {
    const depts = S.meta.departments.concat(e.department_id && !S.meta.departments.some((d) => d.id === e.department_id) ? [{ id: e.department_id, name: e.department + " (inactivo)" }] : []);
    const r = await modal({ title: e.id ? `Editar ${e.code}` : "Nuevo empleado", body: `<div class="form-grid">
      <div class="field full"><label for="e_name">Nombre completo *</label><input id="e_name" type="text" value="${esc(e.name || "")}"></div>
      <div class="field"><label for="e_dept">Departamento *</label><select id="e_dept">${opts(depts, e.department_id, { blank: "Selecciona" })}</select></div>
      <div class="field"><label for="e_pos">Puesto</label><input id="e_pos" type="text" value="${esc(e.position || "")}"></div>
      <div class="field"><label for="e_user">Usuario asociado</label><select id="e_user">${opts(users, e.user_id, { blank: "Sin usuario", label: (u) => `${u.username} · ${u.name}` })}</select><span class="hint">Opcional. Permite que el empleado vea sus propios movimientos en Mi perfil.</span></div>
      <label class="check"><input id="e_act" type="checkbox" ${e.active === 0 ? "" : "checked"}> Activo</label>
      <div class="field full"><label for="e_notes">Observaciones</label><textarea id="e_notes">${esc(e.notes || "")}</textarea></div></div>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
        const b = { name: $("#e_name", ov).value, department_id: $("#e_dept", ov).value, position: $("#e_pos", ov).value, user_id: $("#e_user", ov).value || null, active: $("#e_act", ov).checked, notes: $("#e_notes", ov).value };
        return e.id ? put(`/api/employees/${e.id}`, b) : post("/api/employees", b);
      } }] });
    if (r) { toast("Empleado guardado.", "ok"); S.meta = await api("/api/meta"); router(); }
  };
  $("#new").onclick = () => form();
  bindRows(main, data, form);
  $("#imp").onclick = async () => {
    let file = null;
    const ST = { valido: '<span class="badge ok">Válido</span>', duplicado: '<span class="badge warn">Duplicado</span>', error: '<span class="badge bad">Con error</span>' };
    const r = await modal({ title: "Importar empleados desde Excel", wide: true,
      body: `<p class="muted small">Usa la plantilla (NOMBRE, DEPARTAMENTO, PUESTO, ACTIVO, USUARIO, OBSERVACIONES). Primero verás una vista previa; nada se guarda hasta que confirmes.</p>
        <div class="field"><label for="ef_file">Archivo .xlsx o .csv</label><input id="ef_file" type="file" accept=".xlsx,.csv"></div><div id="ef_prev" class="mt"></div>`,
      onOpen: (ov) => { $("#ef_file", ov).onchange = async (ev) => {
        file = ev.target.files[0]; if (!file) return;
        const fd = new FormData(); fd.append("file", file);
        try {
          const res = await api("/api/employees/import", { method: "POST", body: fd });
          const s_ = res.summary;
          $("#ef_prev", ov).innerHTML = `<div class="grid g4"><div class="card kpi"><span class="label">Encontrados</span><span class="value">${s_.found}</span></div><div class="card kpi"><span class="label">Válidos</span><span class="value" style="color:var(--ok)">${s_.valid}</span></div>
            <div class="card kpi"><span class="label">Duplicados</span><span class="value" style="color:var(--warn)">${s_.duplicates}</span></div><div class="card kpi"><span class="label">Con error</span><span class="value" style="color:var(--bad)">${s_.errors}</span></div></div>
            <p class="small muted">${s_.pending_fields} registro(s) con campos opcionales por completar. Solo se importan los válidos.</p>` +
            table([{ label: "Fila", key: "row", num: true }, { label: "Nombre", key: "name" }, { label: "Departamento", key: "department" }, { label: "Puesto", key: "position" },
              { label: "Estatus", html: (x) => ST[x.status] }, { label: "Detalle", get: (x) => [...x.errors, ...(x.pending.length ? ["Falta: " + x.pending.join(", ")] : [])].join(" · ") }], res.rows);
        } catch (err) { file = null; $("#ef_prev", ov).innerHTML = `<div class="alert bad">${esc(err.message)}</div>`; }
      }; },
      actions: [{ label: "Cancelar" }, { label: "Confirmar importación", cls: "primary", run: async () => {
        if (!file) { toast("Selecciona un archivo válido.", "bad"); return false; }
        const fd = new FormData(); fd.append("file", file);
        return api("/api/employees/import?confirm=1", { method: "POST", body: fd });
      } }] });
    if (r) { toast(`${r.created} empleado(s) importado(s).`, "ok"); S.meta = await api("/api/meta"); router(); }
  };
});

// ---------------------------------------------------------------- ubicaciones físicas
route(/^\/admin\/ubicaciones$/, async (main, _m, p) => {
  if (!can.admin()) { location.hash = "#/inicio"; return; }
  const all = await api("/api/locations");
  const data = all.filter((l) => (!p.rack || String(l.rack) === p.rack) && (!p.section || l.section === p.section) && (!p.box || String(l.box) === p.box) && (!p.st || String(l.active) === p.st));
  const uniq = (a) => [...new Set(a)];
  main.innerHTML = head("Administración", "Racks, secciones y cajas del almacén. El código se arma solo: R[rack]-[sección][caja].",
    `<button class="btn" id="qrl">${icon("print")}Etiquetas QR</button><button class="btn" id="one">${icon("plus")}Agregar ubicación</button><button class="btn primary" id="bulk">${icon("plus")}Agregar rack o sección</button>`) + tabs(admTabs(), "#/admin/ubicaciones") +
    `<form class="card" id="locf"><div class="grid g4">
      <div class="field"><label for="lr">Rack</label><select id="lr"><option value="">Todos</option>${uniq(all.map((l) => l.rack)).map((v) => `<option ${String(v) === p.rack ? "selected" : ""} value="${v}">Rack ${v}</option>`).join("")}</select></div>
      <div class="field"><label for="ls">Sección</label><select id="ls"><option value="">Todas</option>${uniq(all.map((l) => l.section)).map((v) => `<option ${v === p.section ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>
      <div class="field"><label for="lb">Caja</label><select id="lb"><option value="">Todas</option>${uniq(all.map((l) => l.box)).map((v) => `<option ${String(v) === p.box ? "selected" : ""}>${v}</option>`).join("")}</select></div>
      <div class="field"><label for="lst">Estatus</label><select id="lst"><option value="">Todas</option><option value="1" ${p.st === "1" ? "selected" : ""}>Habilitadas</option><option value="0" ${p.st === "0" ? "selected" : ""}>Deshabilitadas</option></select></div></div>
      <div class="row mt"><button class="btn primary" type="submit">Filtrar</button><a class="btn ghost" href="#/admin/ubicaciones">Limpiar filtros</a><span class="muted small">${num(data.length)} de ${num(all.length)} ubicaciones</span></div></form>` +
    table([{ label: "Código", html: (l) => `<b>${esc(l.code)}</b>` }, { label: "Rack", key: "rack" }, { label: "Sección", key: "section" }, { label: "Caja", key: "box" },
      { label: "Materiales", num: true, key: "materials" }, { label: "Unidades", num: true, get: (l) => num(l.units) }, { label: "Observaciones", key: "notes" },
      { label: "Estatus", html: (l) => (l.active ? '<span class="badge ok">Habilitada</span>' : '<span class="badge">Deshabilitada</span>') + (l.pending_validation ? ' <span class="badge warn" title="Ubicación creada de forma provisional; al editarla se toma como revisada">Provisional</span>' : "") },
      { label: "", html: (l) => `<button class="btn sm" data-ed="${l.id}">Editar</button> <button class="btn sm ${l.active ? "ghost" : ""}" data-tg="${l.id}">${l.active ? "Deshabilitar" : "Habilitar"}</button>` }], data);
  $("#locf").onsubmit = (e) => { e.preventDefault(); location.hash = "#/admin/ubicaciones" + qs({ rack: $("#lr").value, section: $("#ls").value, box: $("#lb").value, st: $("#lst").value }); };
  const refresh = async (msg) => { toast(msg, "ok"); S.meta = await api("/api/meta"); router(); };
  $("#qrl").onclick = async () => {
    const racks = uniq(all.filter((l) => l.active).map((l) => l.rack));
    await modal({ title: "Etiquetas QR de ubicaciones", body: `<div class="form-grid"><div class="field"><label for="q_lv">Una etiqueta por</label><select id="q_lv"><option value="caja">Caja (abre lo que hay en esa caja)</option><option value="seccion">Sección (abre sus materiales)</option><option value="rack">Rack (abre sus materiales)</option></select></div>
      <div class="field"><label for="q_r">Rack</label><select id="q_r"><option value="">Todos</option>${racks.map((r) => `<option ${String(r) === String(p.rack || "") ? "selected" : ""}>${esc(r)}</option>`).join("")}</select></div>
      <div class="field"><label for="q_s">Sección</label><input id="q_s" type="text" value="${esc(p.section || "")}" placeholder="Todas"></div></div><p class="small muted">Se abre una hoja lista para imprimir. El QR usa la dirección configurada en Metas y parámetros.</p>`,
      actions: [{ label: "Cancelar" }, { label: "Generar etiquetas", cls: "primary", run: (ov) => { window.open("/api/labels/locations" + qs({ level: $("#q_lv", ov).value, rack: $("#q_r", ov).value, section: $("#q_s", ov).value.trim().toUpperCase() }), "_blank", "noopener"); } }] });
  };
  $("#bulk").onclick = async () => {
    const r = await modal({ title: "Agregar rack o secciones", body: `<div class="form-grid"><div class="field"><label for="b_r">Rack *</label><input id="b_r" type="number" min="1" step="1" value="${Math.max(0, ...all.map((l) => l.rack)) + 1}"></div>
      <div class="field"><label for="b_s">Secciones *</label><input id="b_s" type="text" value="A, B, C, D"><span class="hint">Separadas por coma.</span></div>
      <div class="field"><label for="b_b">Cajas por sección *</label><input id="b_b" type="number" min="1" step="1" value="3"></div></div>
      <p class="small muted mt">Si alguna ubicación ya existe, se omite.</p>`,
      actions: [{ label: "Cancelar" }, { label: "Agregar", cls: "primary", run: (ov) => post("/api/locations", { rack: $("#b_r", ov).value, sections: $("#b_s", ov).value, boxes: $("#b_b", ov).value }) }] });
    if (r) refresh(`${r.created.length} ubicación(es) agregada(s): ${r.created.slice(0, 6).join(", ")}${r.created.length > 6 ? "…" : ""}`);
  };
  const single = async (l = {}) => {
    const r = await modal({ title: l.id ? `Editar ${l.code}` : "Agregar ubicación", body: `<div class="form-grid"><div class="field"><label for="s_r">Rack *</label><input id="s_r" type="number" min="1" value="${esc(l.rack ?? "")}"></div>
      <div class="field"><label for="s_s">Sección *</label><input id="s_s" type="text" maxlength="3" value="${esc(l.section ?? "")}"></div>
      <div class="field"><label for="s_b">Caja *</label><input id="s_b" type="number" min="1" value="${esc(l.box ?? "")}"></div>
      <div class="field"><label>Código</label><output id="s_c">${esc(l.code || "—")}</output></div>
      <div class="field full"><label for="s_n">Observaciones</label><input id="s_n" type="text" value="${esc(l.notes || "")}"></div></div>
      ${l.id && (l.materials || l.units) ? `<p class="small muted">Esta ubicación tiene existencias: no se puede renombrar.</p>` : ""}`,
      onOpen: (ov) => { const upd = () => ($("#s_c", ov).textContent = $("#s_r", ov).value && $("#s_s", ov).value && $("#s_b", ov).value ? `R${$("#s_r", ov).value}-${$("#s_s", ov).value.toUpperCase()}${$("#s_b", ov).value}` : "—"); $$("input", ov).forEach((i) => (i.oninput = upd)); },
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => {
        const b = { rack: $("#s_r", ov).value, section: $("#s_s", ov).value, box: $("#s_b", ov).value, notes: $("#s_n", ov).value };
        return l.id ? put(`/api/locations/${l.id}`, b) : post("/api/locations", b);
      } }] });
    if (r) refresh("Ubicación guardada.");
  };
  $("#one").onclick = () => single();
  $$("[data-ed]").forEach((b) => (b.onclick = () => single(all.find((l) => l.id === +b.dataset.ed))));
  $$("[data-tg]").forEach((b) => (b.onclick = () => run(b, async () => {
    const l = all.find((x) => x.id === +b.dataset.tg);
    if (l.active && !(await confirmBox("Deshabilitar ubicación", `${l.code} dejará de aparecer en los formularios. Su historial se conserva.`, "Deshabilitar", "danger"))) return;
    await put(`/api/locations/${l.id}`, { active: !l.active }); await refresh(l.active ? "Ubicación deshabilitada." : "Ubicación habilitada.");
  })));
});

// ---------------------------------------------------------------- permisos por rol
route(/^\/admin\/permisos$/, async (main) => {
  if (!can.admin()) { location.hash = "#/inicio"; return; }
  const d = await api("/api/permissions");
  main.innerHTML = head("Administración", "Qué puede hacer cada perfil. El servidor revisa estos permisos en cada operación, no solo oculta botones.",
    `<button class="btn primary" id="save">Guardar permisos</button>`) + tabs(admTabs(), "#/admin/permisos") +
    `<div class="alert info">«Autorizar solicitudes» permite aprobar las solicitudes de material de cualquier departamento y recibir el aviso de cada una. Los jefes de área (casilla del usuario) autorizan las de su departamento. El Administrador siempre tiene todos los permisos.</div>
    <div class="table-wrap"><table class="perm-table"><thead><tr><th scope="col">Permiso</th>${d.roles.map((r) => `<th scope="col">${esc(r.label)}</th>`).join("")}</tr></thead><tbody>
    ${d.permissions.map(([k, label]) => `<tr><td>${esc(label)}</td>${d.roles.map((r) => `<td><input type="checkbox" aria-label="${esc(label)} · ${esc(r.label)}" data-r="${r.id}" data-p="${k}" ${d.matrix[r.id]?.[k] ? "checked" : ""} ${r.id === "admin" ? "disabled" : ""}></td>`).join("")}</tr>`).join("")}
    </tbody></table></div>`;
  $("#save").onclick = (e) => run(e.currentTarget, async () => {
    const b = {};
    $$("input[data-r]").forEach((i) => { if (i.dataset.r !== "admin") (b[i.dataset.r] ||= {})[i.dataset.p] = i.checked; });
    await put("/api/permissions", b); toast("Permisos guardados.", "ok");
  });
});

route(/^\/admin\/config$/, async (main) => {
  const s = await api("/api/settings");
  const ro = !can.admin();
  const f = (k, l, hint = "") => `<div class="field"><label for="s_${k}">${l}</label><input id="s_${k}" type="number" step="any" min="0" value="${esc(s[k] ?? "")}" ${ro ? "disabled" : ""}>${hint ? `<span class="hint">${hint}</span>` : ""}</div>`;
  main.innerHTML = head("Administración", "Metas de las métricas de éxito y parámetros de las alertas.") + tabs(admTabs(), "#/admin/config") +
    `<form class="card" id="sf"><h2>Métricas de éxito</h2><p class="muted small">El PRD dejó la línea base y las metas por definir. Captúralas aquí y el tablero marca en verde o rojo.</p><div class="grid g4">
      ${f("base_dif_conteo", "Línea base · diferencia conteo (%)")}${f("meta_dif_conteo", "Meta · diferencia conteo (%)")}${f("base_compras_urgentes", "Línea base · compras urgentes/mes")}${f("meta_compras_urgentes", "Meta · compras urgentes/mes")}
      ${f("base_horas_entrega", "Línea base · horas a entrega")}${f("meta_horas_entrega", "Meta · horas a entrega")}${f("base_dias_cierre", "Línea base · días para cerrar mes")}${f("meta_dias_cierre", "Meta · días para cerrar mes")}
      ${f("meta_salidas_registradas", "Meta · salidas registradas (%)")}${f("meta_compras_cargadas", "Meta · compras cargadas (%)")}</div>
      <h2 class="mt">Alertas</h2><div class="grid g4">${f("horas_alerta_sin_cargar", "Horas para alertar compra sin cargar")}${f("dias_sin_movimiento", "Días para considerar «sin movimiento»")}</div>
      <h2 class="mt">Semáforo del control presupuestal (% ejercido)</h2><div class="grid g4">${f("semaforo_amarillo", "Amarillo desde (%)")}${f("semaforo_naranja", "Naranja desde (%)")}${f("semaforo_rojo", "Rojo arriba de (%)")}</div>
      <h2 class="mt">Avisos por correo</h2><p class="muted small">Cada aviso de la campanita también se manda al correo del usuario (se captura en Usuarios). Pide estos datos a quien administra el correo de Solmei. Si se dejan vacíos, los avisos solo aparecen en la app.</p>
      <div class="grid g3"><div class="field"><label for="s_smtp_host">Servidor de salida (SMTP)</label><input id="s_smtp_host" type="text" placeholder="smtp.ejemplo.com" value="${esc(s.smtp_host || "")}" ${ro ? "disabled" : ""}></div>
        <div class="field"><label for="s_smtp_port">Puerto</label><input id="s_smtp_port" type="number" min="1" step="1" value="${esc(s.smtp_port || "587")}" ${ro ? "disabled" : ""}><span class="hint">Normalmente 587 o 465.</span></div>
        <div class="field"><label for="s_smtp_from">Correo remitente</label><input id="s_smtp_from" type="email" placeholder="inventarios@solmei..." value="${esc(s.smtp_from || "")}" ${ro ? "disabled" : ""}></div>
        <div class="field"><label for="s_smtp_user">Usuario</label><input id="s_smtp_user" type="text" autocomplete="off" value="${esc(s.smtp_user || "")}" ${ro ? "disabled" : ""}></div>
        <div class="field"><label for="s_smtp_password">Contraseña</label><input id="s_smtp_password" type="password" autocomplete="new-password" placeholder="${s.smtp_password_set ? "Guardada · escribe otra para cambiarla" : ""}" ${ro ? "disabled" : ""}></div>
        ${ro ? "" : `<div class="field"><label>&nbsp;</label><button class="btn" type="button" id="tmail">Enviarme correo de prueba</button></div>`}</div>
      <h2 class="mt">Códigos QR</h2><div class="grid g2"><div class="field"><label for="s_url_base">Dirección de la app en la red</label><input id="s_url_base" type="url" placeholder="http://192.168.100.41:8080" value="${esc(s.url_base || "")}" ${ro ? "disabled" : ""}><span class="hint">La que se imprime en los QR. Si se deja vacía se usa la IP de la PC servidor. Cámbiala solo si cambia la IP fija.</span></div></div>
      ${ro ? "" : `<button class="btn primary mt" type="submit">Guardar</button>`}</form>`;
  const save = async (form) => { const b = {}; $$("input", form).forEach((i) => (b[i.id.slice(2)] = i.value)); await put("/api/settings", b); };
  if (!ro) $("#sf").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => { await save(e.target); toast("Configuración guardada.", "ok"); router(); }); };
  if ($("#tmail")) $("#tmail").onclick = (e) => run(e.target, async () => { await save($("#sf")); const r = await post("/api/settings/test-mail"); toast(`Correo de prueba enviado a ${r.to}.`, "ok"); });
});

route(/^\/admin\/actividad$/, async (main) => {
  const data = await api("/api/activity");
  main.innerHTML = head("Administración", "Quién hizo qué y cuándo. Últimos 500 registros.") + tabs(admTabs(), "#/admin/actividad") +
    table([{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Usuario", key: "user_name" }, { label: "Acción", key: "action" }, { label: "Registro", get: (x) => `${x.entity || ""} ${x.entity_id || ""}` }, { label: "Detalle", key: "detail" }], data);
});

// ================================================================ PERFIL
route(/^\/perfil$/, async (main) => {
  main.innerHTML = head("Mi perfil", `${esc(S.me.name)} · ${esc(S.me.role_label)}${S.me.is_head ? " · Jefe de área" : ""}`) +
    (S.me.must_change ? `<div class="alert warn">Por seguridad, cambia tu contraseña inicial antes de continuar.</div>` : "") +
    `<div class="grid g2"><form class="card" id="pw" novalidate><h2>Cambiar contraseña</h2>
      <div class="field"><label for="pc">Contraseña actual</label><input id="pc" type="password" autocomplete="current-password"></div>
      <div class="field mt"><label for="pn">Nueva contraseña</label><input id="pn" type="password" autocomplete="new-password"><span class="hint">Mínimo 8 caracteres.</span></div>
      <div class="field mt"><label for="pn2">Repite la nueva contraseña</label><input id="pn2" type="password" autocomplete="new-password"></div>
      <button class="btn primary mt" type="submit">Guardar</button></form>
      <div class="card"><h2>Mis datos</h2><dl class="detail-list"><dt>Usuario</dt><dd>${esc(S.me.username)}</dd><dt>Departamento</dt><dd>${esc(S.me.department || "—")}</dd><dt>Correo</dt><dd>${esc(S.me.email || "—")}</dd></dl><div id="emp" class="mt"></div></div></div>
    <div id="mine" class="mt">${S.me.must_change ? "" : loading()}</div>`;
  if (!S.me.must_change) api("/api/me/profile").then((d) => {
    const e = d.employee;
    $("#emp").innerHTML = e ? `<h3>Como empleado</h3><dl class="detail-list"><dt>ID</dt><dd>${esc(e.code)}</dd><dt>Nombre</dt><dd>${esc(e.name)}</dd><dt>Departamento</dt><dd>${esc(e.department || "—")}</dd><dt>Puesto</dt><dd>${esc(e.position || "—")}</dd></dl>
      <a class="btn sm mt" href="#/empleados/${e.id}/historial">Mi historial completo</a>` : `<p class="small muted">Tu usuario no está ligado a un empleado. Pide a Administración que lo ligue para ver tus retiros, devoluciones y herramientas.</p>`;
    const mv = [{ label: "Fecha", get: (x) => dt(x.date), cls: "nowrap" }, { label: "Folio", key: "folio" }, { label: "Material", key: "detail" }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` }, { label: "Proyecto", key: "project", cls: "hide-sm" }];
    $("#mine").innerHTML = `<div class="grid g2"><div class="card"><h2>Mis solicitudes</h2>${table([{ label: "Folio", html: (r) => `<a href="#/solicitudes/${r.id}">${esc(r.folio)}</a>` }, { label: "Fecha", get: (r) => d10(r.created_at) }, { label: "Proyecto", key: "project_code" },
        { label: "Estatus", html: (r) => `<span class="badge ${STATUS_CLS[r.status] || ""}">${esc(r.status_label)}</span>` }], d.requests.slice(0, 15), { empty: "Sin solicitudes." })}</div>
      <div class="card"><h2>Herramientas en mi poder</h2>${table([{ label: "Herramienta", html: (t) => `<a href="#/herramientas/${t.tool_id}">${esc(t.code + " · " + t.name)}</a>` }, { label: "Desde", get: (t) => d10(t.loaned_at) }, { label: "Compromiso", get: (t) => d10(t.due_date) }], d.open_tools || [], { empty: "Ninguna." })}</div>
      <div class="card"><h2>Mis retiros</h2>${table(mv, (d.withdrawals || []).slice(0, 15), { empty: "Sin retiros." })}</div>
      <div class="card"><h2>Mis devoluciones</h2>${table(mv, (d.returns || []).slice(0, 15), { empty: "Sin devoluciones." })}</div></div>
      <div class="card mt"><h2>Mis permisos</h2><div class="chips">${d.permissions.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div></div>`;
  }).catch(() => ($("#mine").innerHTML = ""));
  $("#pw").onsubmit = (e) => { e.preventDefault(); run($('button[type="submit"]', e.target), async () => {
    if ($("#pn").value !== $("#pn2").value) throw new Error("Las contraseñas nuevas no coinciden.");
    await post("/api/me/password", { current: $("#pc").value, new: $("#pn").value });
    S.me.must_change = false; toast("Contraseña actualizada.", "ok"); location.hash = "#/inicio";
  }); };
});

// ================================================================ CONTROL DE GASTOS
const EXP_CLS = { pendiente_autorizacion: "warn", autorizado: "info", en_proceso_compra: "info", compra_realizada: "vino", pendiente_pago: "warn", pagado: "ok", rechazado: "bad", cancelado: "bad" };
const expBadge = (st) => `<span class="badge ${EXP_CLS[st] || ""}">${esc(S.meta.expense_status[st] || st)}</span>`;
const PRJ_CLS = { pendiente: "warn", activo: "info", en_proceso: "info", detenido: "bad", finalizado: "ok", cancelado: "bad" };
const prjBadge = (st) => `<span class="badge ${PRJ_CLS[st] || ""}">${esc(S.meta.project_status[st] || st)}</span>`;
const SEM = { verde: ["ok", "Verde"], amarillo: ["warn", "Amarillo"], naranja: ["orange", "Naranja"], rojo: ["bad", "Rojo · excedido"], na: ["", "No aplica"] };
const semBadge = (l) => `<span class="badge sem ${SEM[l][0]}">${SEM[l][1]}</span>`;
const pct = (v) => (v === null || v === undefined ? "N/A" : nf.format(v) + " %");
const canExp = () => ["registrar_gastos", "autorizar_gastos", "admin_presupuestos"].some(can.perm);
const canPrj = () => ["ver_proyectos", "admin_presupuestos"].some(can.perm);
const canBudget = () => can.perm("admin_presupuestos") || (can.perm("ver_proyectos") && can.perm("ver_costos"));
const prjLabel = (x) => `${x.code} · ${x.name}${x.client ? " · " + x.client : ""}`;
function expTable(data, opts_ = {}) {
  return table([{ label: "Folio", html: (x) => `<a href="#/gastos/${x.id}">${esc(x.folio)}</a>` }, { label: "Fecha", get: (x) => d10(x.expense_date), cls: "nowrap" },
    { label: "Solicitante", key: "requester", cls: "hide-sm" }, { label: "Proyecto", key: "project_code", cls: "hide-sm" }, { label: "Descripción", key: "description" },
    { label: "Proveedor", key: "supplier", cls: "hide-sm" }, { label: "Monto", num: true, get: (x) => `${money(x.amount)}${x.currency !== "MXN" ? " " + x.currency : ""}` },
    { label: "Prioridad", key: "priority", cls: "hide-sm" }, { label: "Docs", cls: "hide-sm", html: (x) => (x.docs ? `<span title="${esc(x.doc_types || "")}">📎 ${x.docs}</span>` : "") },
    { label: "Estatus", html: (x) => expBadge(x.status) }], data, { empty: "Sin gastos con estos filtros.", ...opts_ });
}
function importModal({ title, url, hint, cols }) {
  let file = null;
  const ST = { valido: '<span class="badge ok">Válido</span>', duplicado: '<span class="badge warn">Duplicado</span>', error: '<span class="badge bad">Con error</span>' };
  return modal({ title, wide: true,
    body: `<p class="muted small">${hint} Primero verás una vista previa; nada se guarda hasta que confirmes. Los duplicados y las filas con error no se importan.</p>
      <div class="field"><label for="im_file">Archivo .xlsx o .csv</label><input id="im_file" type="file" accept=".xlsx,.csv"></div><div id="im_prev" class="mt"></div>`,
    onOpen: (ov) => { $("#im_file", ov).onchange = async (ev) => {
      file = ev.target.files[0]; if (!file) return;
      const fd = new FormData(); fd.append("file", file);
      try {
        const res = await api(url, { method: "POST", body: fd }), s_ = res.summary;
        $("#im_prev", ov).innerHTML = `<div class="grid g4"><div class="card kpi"><span class="label">Encontrados</span><span class="value">${s_.found}</span></div><div class="card kpi"><span class="label">Válidos</span><span class="value" style="color:var(--ok)">${s_.valid}</span></div>
          <div class="card kpi"><span class="label">Duplicados</span><span class="value" style="color:var(--warn)">${s_.duplicates}</span></div><div class="card kpi"><span class="label">Con error</span><span class="value" style="color:var(--bad)">${s_.errors}</span></div></div>
          <p class="small muted">${s_.pending_fields} registro(s) con campos por completar después.</p>` +
          table([{ label: "Fila", key: "row", num: true }, ...cols, { label: "Estatus", html: (x) => ST[x.status] },
            { label: "Detalle", get: (x) => [...x.errors, ...(x.pending.length ? ["Por completar: " + x.pending.join(", ")] : [])].join(" · ") }], res.rows);
      } catch (err) { file = null; $("#im_prev", ov).innerHTML = `<div class="alert bad">${esc(err.message)}</div>`; }
    }; },
    actions: [{ label: "Cancelar" }, { label: "Confirmar importación", cls: "primary", run: async () => {
      if (!file) { toast("Selecciona un archivo válido.", "bad"); return false; }
      const fd = new FormData(); fd.append("file", file);
      return api(url + "?confirm=1", { method: "POST", body: fd });
    } }] });
}
const DOC_CLS = { "Cotización": "info", "Factura": "ok", "Orden de compra": "vino", "Comprobante de pago": "ok", "Complemento de pago": "ok", "Evidencia o foto": "", "Otro": "" };
const docBadge = (t) => `<span class="badge ${DOC_CLS[t] || ""}">${esc(t || "Documento")}</span>`;
const DOC_ACCEPT = ".pdf,.jpg,.jpeg,.png,.webp,.xlsx,.xls,.docx,.doc,.csv,.xml";
// Documentos: se suben cuantas veces se necesite (cotización hoy, factura después) y se consultan aquí mismo.
function docsCard(list, url, canUp) {
  const types = S.meta.doc_types || ["Otro"];
  const order = Object.fromEntries(types.map((t, i) => [t, i]));
  const sorted = [...list].sort((a, b) => (order[a.doc_type] ?? 99) - (order[b.doc_type] ?? 99) || a.id - b.id);
  return `<div class="card mt" id="docs"><h2>Documentos <span class="small muted">(${list.length})</span></h2>
    ${sorted.length ? `<ul class="docs">${sorted.map((a) => `<li>${docBadge(a.doc_type)} <a href="/fotos/${encodeURIComponent(a.file)}" target="_blank" rel="noopener">${esc(a.name)}</a>
      <span class="small muted">${dt(a.created_at)} · ${esc(a.user_name || "")}</span>${a.user_id === S.me.id || can.admin() ? ` <button class="btn sm ghost" data-rmdoc="${a.id}" title="Quitar">Quitar</button>` : ""}</li>`).join("")}</ul>` : `<p class="muted small">Todavía no hay documentos.</p>`}
    ${canUp ? `<div class="row mt" style="align-items:flex-end"><div class="field"><label for="dtype">Tipo de documento</label><select id="dtype">${types.map((t) => `<option>${esc(t)}</option>`).join("")}</select></div>
      <label class="btn primary" for="dup">${icon("plus")}Subir archivos</label><input id="dup" type="file" multiple class="sr-only" accept="${DOC_ACCEPT}"></div>
      <p class="small muted">Puedes subir varios a la vez y agregar más en cualquier momento. PDF, imágenes, Excel, Word o XML.</p>` : ""}</div>`;
}
function bindDocs(root, url) {
  const up = $("#dup", root);
  if (up) up.onchange = (ev) => run(null, async () => {
    if (!ev.target.files.length) return;
    const fd = new FormData(); fd.append("doc_type", $("#dtype", root).value); [...ev.target.files].forEach((f) => fd.append("files", f));
    await api(url, { method: "POST", body: fd }); toast("Documento(s) guardado(s).", "ok"); router();
  });
  $$("[data-rmdoc]", root).forEach((b) => (b.onclick = () => run(b, async () => {
    if (!(await confirmBox("Quitar documento", "Dejará de verse aquí. El archivo se conserva en el respaldo y el movimiento queda registrado.", "Quitar", "danger"))) return;
    await post(`/api/attachments/${b.dataset.rmdoc}/remove`); toast("Documento quitado."); router();
  })));
}
const docsField = (id) => `<div class="field"><label for="${id}_t">Tipo de documento</label><select id="${id}_t">${(S.meta.doc_types || ["Otro"]).map((t) => `<option>${esc(t)}</option>`).join("")}</select></div>
  <div class="field"><label for="${id}">Documentos (opcional)</label><input id="${id}" type="file" multiple accept="${DOC_ACCEPT}"><span class="hint">Después puedes subir más desde la ficha.</span></div>`;
async function uploadDocs(url, input) {
  if (!input.files.length) return;
  const fd = new FormData(); [...input.files].forEach((f) => fd.append("files", f));
  await api(url, { method: "POST", body: fd });
}

const EXP_TABS = [["", "Todos"], ["pendiente_autorizacion", "Por autorizar"], ["autorizado", "Autorizados"], ["en_proceso_compra", "En proceso de compra"], ["compra_realizada", "Compra realizada"],
  ["pendiente_pago", "Pendientes de pago"], ["pagado", "Pagados"], ["rechazado,cancelado", "Rechazados y cancelados"]];
route(/^\/gastos$/, async (main, _m, p) => {
  if (!canExp()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso al control de gastos.</div>`; return; }
  const q = Object.fromEntries(Object.entries(p).filter(([k, v]) => v && k !== "view"));
  const [data, sum] = await Promise.all([api("/api/expenses?" + new URLSearchParams(q)), p.view === "resumen" ? api("/api/expenses/summary?" + new URLSearchParams({ ...q, status: "" })) : null]);
  const C = S.meta.catalog || {}, P = S.meta.all_projects || [];
  const sel = (id, label, list, val, lab = "name", key = "id") => `<div class="field"><label for="${id}">${label}</label><select id="${id}">${opts(list, val, { blank: "Todos", label: lab, value: key })}</select></div>`;
  const total = data.reduce((a, x) => a + (x.status === "rechazado" || x.status === "cancelado" ? 0 : x.amount_mxn || 0), 0);
  const acts = [can.perm("registrar_gastos") ? `<a class="btn primary" href="#/gastos/nuevo">${icon("plus")}Registrar gasto</a>` : "",
    can.perm("importar") ? `<button class="btn" id="imp">${icon("xls")}Importar</button>` : "", `<button class="btn" id="tpl">Plantilla</button>`,
    `<button class="btn" id="exp">${icon("xls")}Exportar</button>`].join("");
  const qs = (o) => "#/gastos?" + new URLSearchParams({ ...q, ...o });
  main.innerHTML = head("Control de gastos", "Registro, autorización y seguimiento de cada gasto. Cada cambio de estatus guarda quién lo hizo y cuándo.", acts) +
    `<nav class="tabs">${EXP_TABS.map(([k, l]) => `<a href="${qs({ status: k })}" class="${(p.status || "") === k && p.view !== "resumen" ? "active" : ""}">${l}</a>`).join("")}<a href="${qs({ view: "resumen" })}" class="${p.view === "resumen" ? "active" : ""}">Resumen</a></nav>
    <form class="filters card" id="ff"><div class="field"><label for="f_from">Desde</label><input id="f_from" type="date" value="${esc(p.from || "")}"></div><div class="field"><label for="f_to">Hasta</label><input id="f_to" type="date" value="${esc(p.to || "")}"></div>
      ${sel("f_staff", "Solicitante", S.meta.employees || [], p.staff_id)}${sel("f_dep", "Departamento", S.meta.departments, p.department_id)}${sel("f_prj", "Proyecto", P, p.project_id, (x) => `${x.code} · ${x.name}`)}
      ${sel("f_sup", "Proveedor", S.meta.suppliers || [], p.supplier_id)}${sel("f_pri", "Prioridad", C.prioridades || [], p.priority, "name", "name")}
      <div class="field"><label for="f_q">Folio o descripción</label><input id="f_q" type="search" value="${esc(p.q || "")}"></div><button class="btn" type="submit">Filtrar</button><a class="btn ghost" href="#/gastos">Limpiar</a></form>` +
    (p.view === "resumen" ? `<div class="grid g2 mt"><div class="card"><h2>Por departamento</h2>${bars(sum.by_department)}</div><div class="card"><h2>Por proyecto</h2>${bars(sum.by_project)}</div>
      <div class="card"><h2>Por proveedor</h2>${bars(sum.by_supplier)}</div><div class="card"><h2>Por mes</h2>${columns(sum.by_month.sort((a, b) => (a.label > b.label ? 1 : -1)), { fmt: (v) => "$" + nf.format(Math.round((v || 0) / 1000)) + "k" })}</div></div>
      <p class="small muted mt">Montos en pesos (las otras monedas se convierten con su tipo de cambio). No incluye rechazados ni cancelados.</p>`
      : `<p class="small muted">${num(data.length)} gasto(s) · ${money(total)} en pesos sin rechazados ni cancelados.</p>${expTable(data, { onRow: true })}`);
  if (p.view !== "resumen") bindRows(main, data, (x) => (location.hash = `#/gastos/${x.id}`));
  $("#ff").onsubmit = (e) => { e.preventDefault(); location.hash = "#/gastos?" + new URLSearchParams(Object.fromEntries(Object.entries({ status: p.status || "", view: p.view || "", from: $("#f_from").value, to: $("#f_to").value, staff_id: $("#f_staff").value,
    department_id: $("#f_dep").value, project_id: $("#f_prj").value, supplier_id: $("#f_sup").value, priority: $("#f_pri").value, q: $("#f_q").value }).filter(([, v]) => v))); };
  $("#tpl").onclick = () => download("/api/expenses/template");
  $("#exp").onclick = () => download("/api/expenses/export?" + new URLSearchParams(q));
  if ($("#imp")) $("#imp").onclick = async () => {
    const r = await importModal({ title: "Importar gastos desde Excel", url: "/api/expenses/import", hint: "Usa la plantilla. El solicitante debe existir en Empleados; proyecto y proveedor se buscan por código o nombre.",
      cols: [{ label: "Fecha", get: (x) => d10(x.date) }, { label: "Solicitante", key: "requester" }, { label: "Descripción", key: "description" }, { label: "Monto", num: true, get: (x) => money(x.amount) }, { label: "Folio", key: "folio" }] });
    if (r) { toast(`${r.created} gasto(s) importado(s).`, "ok"); router(); }
  };
});

function expenseFormHtml(e = {}) {
  const C = S.meta.catalog || {}, P = (S.meta.all_projects || []).filter((x) => !["finalizado", "cancelado"].includes(x.status) || x.id === e.project_id);
  return `<div class="form-grid">
    <div class="field"><label for="x_date">Fecha *</label><input id="x_date" type="date" value="${esc(e.expense_date || today())}"></div>
    <div class="field"><label>Solicitante *</label><div id="x_staff"></div><span class="hint" id="x_dep">${e.department ? "Departamento: " + esc(e.department) : "El departamento se toma del empleado."}</span></div>
    <div class="field"><label for="x_prj">Proyecto</label><select id="x_prj">${opts(P, e.project_id, { blank: "Sin proyecto (gasto general)", label: prjLabel })}</select></div>
    <div class="field"><label for="x_sys">Sistema</label><select id="x_sys">${opts(C.sistemas || [], e.system, { blank: "Sin sistema", value: "name" })}</select><span class="hint">Decide de qué presupuesto del proyecto sale el gasto.</span></div>
    <div class="field"><label for="x_sup">Proveedor</label><select id="x_sup" data-sup>${opts(S.meta.suppliers || [], e.supplier_id, { blank: "Sin proveedor", label: (x) => (x.code ? x.code + " · " : "") + x.name })}</select></div>
    <div class="field full"><label for="x_desc">Descripción general *</label><textarea id="x_desc">${esc(e.description || "")}</textarea></div>
    <div class="field"><label for="x_amt">Monto *</label><input id="x_amt" type="number" min="0" step="0.01" value="${esc(e.amount ?? "")}"></div>
    <div class="field"><label for="x_cur">Moneda</label><select id="x_cur">${["MXN", "USD", "EUR"].map((c) => `<option ${c === (e.currency || "MXN") ? "selected" : ""}>${c}</option>`).join("")}</select></div>
    <div class="field"><label for="x_rate">Tipo de cambio</label><input id="x_rate" type="number" min="0" step="0.0001" value="${esc(e.currency && e.currency !== "MXN" ? e.exchange_rate : "")}"><span class="hint">Solo si la moneda no es MXN.</span></div>
    <div class="field"><label for="x_pri">Prioridad</label><select id="x_pri">${opts(C.prioridades || [], e.priority, { blank: "Sin prioridad", value: "name" })}</select></div>
    <div class="field"><label for="x_qref">Folio de cotización</label><input id="x_qref" type="text" value="${esc(e.quote_ref || "")}"></div>
    <div class="field"><label for="x_del">Tiempo de entrega</label><input id="x_del" type="text" value="${esc(e.delivery_time || "")}" placeholder="Ej. 5 días hábiles"></div>
    ${e.id ? "" : `<div class="field"><label for="x_folio">Folio</label><input id="x_folio" type="text" placeholder="Automático si se deja vacío"></div>`}
    <div class="field full"><label for="x_notes">Observaciones</label><textarea id="x_notes">${esc(e.notes || "")}</textarea></div>${e.id ? "" : docsField("x_files")}</div>`;
}
function bindExpenseForm(root, e = {}) {
  const picker = employeePicker($("#x_staff", root), { selected: e.staff_id, onPick: (x) => ($("#x_dep", root).textContent = x ? "Departamento: " + (x.department || "sin departamento") : "El departamento se toma del empleado.") });
  const rate = () => { const mx = $("#x_cur", root).value === "MXN"; $("#x_rate", root).disabled = mx; if (mx) $("#x_rate", root).value = ""; };
  $("#x_cur", root).onchange = rate; rate();
  return () => ({ expense_date: $("#x_date", root).value, staff_id: picker.value, project_id: $("#x_prj", root).value, system: $("#x_sys", root).value, supplier_id: $("#x_sup", root).value,
    description: $("#x_desc", root).value, amount: $("#x_amt", root).value, currency: $("#x_cur", root).value, exchange_rate: $("#x_rate", root).value,
    priority: $("#x_pri", root).value, delivery_time: $("#x_del", root).value, folio: $("#x_folio", root)?.value || "", notes: $("#x_notes", root).value, quote_ref: $("#x_qref", root).value });
}
route(/^\/gastos\/nuevo$/, async (main, _m, p) => {
  if (!can.perm("registrar_gastos")) { main.innerHTML = `<div class="alert bad">Tu perfil no puede registrar gastos.</div>`; return; }
  main.innerHTML = head("Registrar gasto", "Queda «Pendiente de autorización» hasta que alguien con permiso lo autorice.", "", `<a href="#/gastos">Control de gastos</a> / Nuevo`) +
    `<form class="card" id="xf" novalidate>${expenseFormHtml({ project_id: p.project ? +p.project : null })}<div class="row mt"><button class="btn primary" type="submit">Registrar gasto</button><a class="btn ghost" href="#/gastos">Cancelar</a></div></form>`;
  const values = bindExpenseForm(main), token = formToken();
  $("#xf").onsubmit = (ev) => { ev.preventDefault(); run($('button[type="submit"]', ev.target), async () => {
    const v = values();
    if (!v.staff_id) throw new Error("Selecciona al solicitante de la lista.");
    const fd = new FormData(); Object.entries({ ...v, token }).forEach(([k, val]) => fd.append(k, val ?? ""));
    [...$("#x_files").files].forEach((f) => fd.append("files", f)); fd.append("doc_type", $("#x_files_t").value);
    const r = await api("/api/expenses", { method: "POST", body: fd });
    toast(`Gasto ${r.folio} registrado.`, "ok"); location.hash = `#/gastos/${r.id}`;
  }); };
});
route(/^\/gastos\/(\d+)$/, async (main, [id]) => {
  const e = await api(`/api/expenses/${id}`);
  const FLOW = { pendiente_autorizacion: ["autorizado", "rechazado", "cancelado"], autorizado: ["en_proceso_compra", "compra_realizada", "cancelado"], en_proceso_compra: ["compra_realizada", "cancelado"],
    compra_realizada: ["pendiente_pago", "pagado"], pendiente_pago: ["pagado"] };
  const LBL = { autorizado: "Autorizar", rechazado: "Rechazar", cancelado: "Cancelar gasto", en_proceso_compra: "Pasar a «En proceso de compra»", compra_realizada: "Marcar «Compra realizada»", pendiente_pago: "Marcar «Pendiente de pago»", pagado: "Marcar «Pagado»" };
  const allowed = (FLOW[e.status] || []).filter((st) => (["autorizado", "rechazado"].includes(st) ? can.perm("autorizar_gastos") : can.perm("registrar_gastos") || can.perm("autorizar_gastos")));
  let actions = allowed.map((st) => `<button class="btn ${st === "autorizado" || st === "pagado" ? "primary" : st === "rechazado" || st === "cancelado" ? "danger" : ""}" data-st="${st}">${LBL[st]}</button>`).join("");
  if (e.status === "pendiente_autorizacion" && can.perm("registrar_gastos")) actions = `<button class="btn" id="ed">Editar</button>` + actions;
  if (["autorizado", "en_proceso_compra"].includes(e.status) && can.buy()) actions += `<a class="btn" href="#/compras/nueva?expense=${e.id}${e.supplier_id ? "&supplier=" + e.supplier_id : ""}">${icon("cart")}Crear orden de compra</a>`;
  const row = (l, v) => `<dt>${l}</dt><dd>${v}</dd>`;
  main.innerHTML = head(`Gasto ${e.folio}`, `${expBadge(e.status)} · ${esc(e.description.slice(0, 90))}`, actions, `<a href="#/gastos">Control de gastos</a> / ${esc(e.folio)}`) +
    `<div class="grid g2"><div class="card"><h2>Datos del gasto</h2><dl class="detail-list">${row("Fecha", d10(e.expense_date))}${row("Solicitante", esc(e.requester || "—"))}${row("Departamento", esc(e.department || "—"))}
      ${row("Proyecto", e.project_id ? (canPrj() ? `<a href="#/proyectos/${e.project_id}">${esc(e.project_code + " · " + e.project_name)}</a>` : esc(e.project_code + " · " + e.project_name)) : "Sin proyecto")}${row("Sistema", esc(e.system || "—"))}
      ${row("Proveedor", esc(e.supplier || "—"))}${row("Descripción", esc(e.description))}${row("Tiempo de entrega", esc(e.delivery_time || "—"))}
      ${row("Monto", `<b>${money(e.amount)} ${esc(e.currency)}</b>${e.currency !== "MXN" ? ` · T.C. ${nf.format(e.exchange_rate)} = ${money(e.amount_mxn)} MXN` : ""}`)}${row("Prioridad", esc(e.priority || "—"))}
${row("Órdenes de compra", e.purchase_orders.length ? e.purchase_orders.map((o) => `<a href="#/compras/${o.id}">${esc(o.folio)}</a>`).join(", ") : "—")}
      ${row("Observaciones", esc(e.notes || "—"))}${row("Registró", `${esc(e.created_name || "")} · ${dt(e.created_at)}${e.source === "importacion" ? " · importado de Excel" : ""}`)}</dl></div>
    <div><div class="card"><h2>Historial de estatus</h2><ol class="timeline">${e.events.map((ev) => `<li><b>${esc(ev.to_label)}</b> <span class="small muted">${dt(ev.created_at)} · ${esc(ev.user_name || "")}</span>${ev.notes ? `<p class="small">${esc(ev.notes)}</p>` : ""}</li>`).join("")}</ol></div>
      <div class="card mt"><h2>Folios</h2><dl class="detail-list"><dt>Cotización</dt><dd>${esc(e.quote_ref || "—")}</dd><dt>Factura</dt><dd>${esc(e.invoice_ref || "—")}</dd><dt>Pago o complemento</dt><dd>${esc(e.payment_ref || "—")}</dd></dl>
        <button class="btn sm mt" id="refs">Capturar folios</button></div>
      ${docsCard(e.attachments, `/api/expenses/${id}/files`, true)}</div></div>`;
  bindDocs(main, `/api/expenses/${id}/files`);
  $("#refs").onclick = async () => {
    const r = await modal({ title: `Folios de ${e.folio}`, body: `<div class="form-grid"><div class="field"><label for="r_q">Folio de cotización</label><input id="r_q" type="text" value="${esc(e.quote_ref || "")}"></div>
      <div class="field"><label for="r_i">Folio de factura</label><input id="r_i" type="text" value="${esc(e.invoice_ref || "")}"></div><div class="field"><label for="r_p">Pago o complemento</label><input id="r_p" type="text" value="${esc(e.payment_ref || "")}" placeholder="Transferencia, débito, folio del complemento…"></div></div>`,
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: (ov) => put(`/api/expenses/${id}/refs`, { quote_ref: $("#r_q", ov).value, invoice_ref: $("#r_i", ov).value, payment_ref: $("#r_p", ov).value }) }] });
    if (r) { toast("Folios guardados.", "ok"); router(); }
  };
  $$("[data-st]").forEach((b) => (b.onclick = () => run(b, async () => {
    const st = b.dataset.st; let notes = "";
    if (st === "rechazado" || st === "cancelado") { notes = await askReason(LBL[st]); if (!notes) return; }
    else if (!(await confirmBox(LBL[st], `¿${LBL[st]} el gasto ${e.folio}?`))) return;
    await post(`/api/expenses/${id}/status`, { status: st, notes }); toast("Estatus actualizado.", "ok"); router();
  })));
  if ($("#ed")) $("#ed").onclick = async () => {
    let values;
    const r = await modal({ title: `Editar ${e.folio}`, wide: true, body: expenseFormHtml(e), onOpen: (ov) => (values = bindExpenseForm(ov, e)),
      actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: () => put(`/api/expenses/${id}`, values()) }] });
    if (r) { toast("Gasto actualizado.", "ok"); router(); }
  };
});

// ================================================================ PROYECTOS
route(/^\/proyectos$/, async (main, _m, p) => {
  if (!canPrj()) { main.innerHTML = `<div class="alert bad">Tu perfil no tiene acceso a proyectos.</div>`; return; }
  const all = await api("/api/projects" + (p.q ? "?q=" + encodeURIComponent(p.q) : ""));
  const data = all.filter((x) => !p.status || x.status === p.status);
  const adm = can.perm("admin_presupuestos");
  main.innerHTML = head("Proyectos", "Datos generales, responsable y presupuesto por categoría. Toca uno para ver su ficha.",
    [adm ? `<button class="btn primary" id="new">${icon("plus")}Nuevo proyecto</button><button class="btn" id="imp">${icon("xls")}Importar</button><button class="btn" id="tpl">Plantilla</button>` : "", `<button class="btn" id="exp">${icon("xls")}Exportar</button>`].join("")) +
    `<div class="chips">${[["", "Todos", all.length], ...Object.entries(S.meta.project_status).map(([k, l]) => [k, l, all.filter((x) => x.status === k).length])].map(([k, l, n]) => `<a class="chip ${(p.status || "") === k ? "on" : ""}" href="#/proyectos?${new URLSearchParams({ q: p.q || "", status: k })}">${esc(l)} <b>${n}</b></a>`).join("")}</div>
    <form class="filters card mt" id="ff"><div class="field"><label for="f_q">Buscar</label><input id="f_q" type="search" value="${esc(p.q || "")}" placeholder="ID, nombre, cliente u orden de compra"></div><button class="btn" type="submit">Buscar</button></form>` +
    table([{ label: "ID", key: "code" }, { label: "Proyecto", key: "name" }, { label: "Cliente", key: "client", cls: "hide-sm" }, { label: "Responsable", key: "responsible", cls: "hide-sm" },
      { label: "Inicio", get: (x) => d10(x.start_date), cls: "hide-sm" }, { label: "Fin estimado", get: (x) => d10(x.end_date), cls: "hide-sm" },
      ...(can.cost() ? [{ label: "Monto total", num: true, get: (x) => money(x.total_amount) }] : []), { label: "Estatus", html: (x) => prjBadge(x.status) }], data, { onRow: true, empty: "Sin proyectos." });
  bindRows(main, data, (x) => (location.hash = `#/proyectos/${x.id}`));
  $("#ff").onsubmit = (e) => { e.preventDefault(); location.hash = "#/proyectos?" + new URLSearchParams({ q: $("#f_q").value, status: p.status || "" }); };
  $("#exp").onclick = () => download("/api/projects/export");
  if (adm) {
    $("#new").onclick = () => projectForm();
    $("#tpl").onclick = () => download("/api/projects/template");
    $("#imp").onclick = async () => {
      const r = await importModal({ title: "Importar proyectos desde Excel", url: "/api/projects/import", hint: "Usa la plantilla. Un proyecto con el mismo nombre y cliente se marca como duplicado. Presupuesto en porcentaje: escribe por ejemplo 10%.",
        cols: [{ label: "Nombre", key: "name" }, { label: "Cliente", key: "client" }, { label: "Estatus", get: (x) => S.meta.project_status[x.state] || "" }] });
      if (r) { toast(`${r.created} proyecto(s) importado(s).`, "ok"); S.meta = await api("/api/meta"); router(); }
    };
  }
});
async function projectForm(pr = {}) {
  const C = S.meta.catalog || {}, cats = C.categorias_presupuestales || [];
  const b = Object.fromEntries((pr.budgets || []).map((x) => [x.category_id, x]));
  let picker;
  const sumCost = (ov) => $$("[data-cat]", ov).reduce((a, i) => a + ((cats.find((c) => c.id === +i.dataset.cat)?.extra || "costo") === "costo" && $(`[data-mode="${i.dataset.cat}"]`, ov).value === "monto" ? +i.value || 0 : 0), 0);
  const r = await modal({ title: pr.id ? `Editar ${pr.code}` : "Nuevo proyecto", wide: true, body: `<div class="form-grid">
    ${pr.id ? "" : `<div class="field"><label for="j_code">ID del proyecto</label><input id="j_code" type="text" placeholder="Automático (PRY-AAAA-0001)"></div>`}
    <div class="field"><label for="j_name">Nombre del proyecto *</label><input id="j_name" type="text" value="${esc(pr.name || "")}"></div>
    <div class="field"><label for="j_client">Cliente</label><input id="j_client" type="text" value="${esc(pr.client || "")}"></div>
    <div class="field"><label for="j_po">Orden de compra del cliente</label><input id="j_po" type="text" value="${esc(pr.client_po || "")}"></div>
    <div class="field"><label for="j_ident">Identificación</label><input id="j_ident" type="text" value="${esc(pr.identification || "")}" placeholder="Si se deja vacía: cliente + OC + proyecto"></div>
    <div class="field"><label for="j_class">Clasificación</label><select id="j_class">${opts(C.clasificaciones_proyecto || [], pr.classification, { blank: "Sin clasificación", value: "name" })}</select></div>
    <div class="field"><label>Responsable</label><div id="j_resp"></div></div>
    <div class="field"><label for="j_total">Monto total del proyecto</label><input id="j_total" type="number" min="0" step="0.01" value="${esc(pr.total_amount ?? "")}"><span class="hint" id="j_hint">Se captura; no se calcula. Suma de costos capturados: —</span></div>
    <div class="field"><label for="j_start">Fecha de inicio</label><input id="j_start" type="date" value="${esc(pr.start_date || "")}"></div>
    <div class="field"><label for="j_end">Fecha estimada de finalización</label><input id="j_end" type="date" value="${esc(pr.end_date || "")}"></div>
    <div class="field"><label for="j_st">Estatus</label><select id="j_st">${Object.entries(S.meta.project_status).map(([k, l]) => `<option value="${k}" ${k === (pr.status || "activo") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>
    <div class="field full"><label for="j_notes">Observaciones</label><textarea id="j_notes">${esc(pr.notes || "")}</textarea></div>
    <div class="field full"><label>Presupuesto por categoría</label><div class="table-wrap"><table><thead><tr><th>Categoría</th><th>Tipo</th><th>Captura</th><th class="num">Valor</th></tr></thead><tbody>
      ${cats.map((c) => `<tr><td>${esc(c.name)}</td><td class="small muted">${c.extra === "margen" ? "Margen" : c.extra === "contingencia" ? "Contingencia" : "Costo"}</td>
        <td><select data-mode="${c.id}" aria-label="Captura de ${esc(c.name)}"><option value="monto">Monto $</option><option value="porcentaje" ${b[c.id]?.mode === "porcentaje" ? "selected" : ""}>Porcentaje %</option></select></td>
        <td class="num"><input data-cat="${c.id}" type="number" min="0" step="0.01" style="max-width:140px" value="${esc(b[c.id]?.amount ?? "")}" aria-label="Presupuesto de ${esc(c.name)}"></td></tr>`).join("")}</tbody></table></div>
      <span class="hint">Las categorías se administran en Usuarios y administración › Catálogos. Ganancia, factor de riesgo y contingencia se muestran aparte y no se suman a los costos.</span></div>
    ${pr.id ? "" : docsField("j_files")}</div>`,
    onOpen: (ov) => { picker = employeePicker($("#j_resp", ov), { selected: pr.responsible_id });
      const upd = () => ($("#j_hint", ov).textContent = `Se captura; no se calcula. Suma de costos capturados: ${money(sumCost(ov))}`);
      $$("[data-cat],[data-mode]", ov).forEach((i) => (i.oninput = i.onchange = upd)); upd(); },
    actions: [{ label: "Cancelar" }, { label: "Guardar", cls: "primary", run: async (ov) => {
      const v = { code: $("#j_code", ov)?.value || "", name: $("#j_name", ov).value, client: $("#j_client", ov).value, client_po: $("#j_po", ov).value, identification: $("#j_ident", ov).value,
        classification: $("#j_class", ov).value, responsible_id: picker.value || "", total_amount: $("#j_total", ov).value, start_date: $("#j_start", ov).value, end_date: $("#j_end", ov).value,
        status: $("#j_st", ov).value, notes: $("#j_notes", ov).value,
        budgets: $$("[data-cat]", ov).filter((i) => i.value !== "" || b[i.dataset.cat]).map((i) => ({ category_id: +i.dataset.cat, amount: i.value || 0, mode: $(`[data-mode="${i.dataset.cat}"]`, ov).value })) };
      if (pr.id) return put(`/api/projects/${pr.id}`, v);
      const fd = new FormData(); Object.entries(v).forEach(([k, val]) => fd.append(k, k === "budgets" ? JSON.stringify(val) : val ?? "")); fd.append("token", formToken());
      [...$("#j_files", ov).files].forEach((f) => fd.append("files", f)); fd.append("doc_type", $("#j_files_t", ov).value);
      return api("/api/projects", { method: "POST", body: fd });
    } }] });
  if (r) { toast(`Proyecto ${r.code} guardado.`, "ok"); S.meta = await api("/api/meta"); location.hash = `#/proyectos/${r.id}`; router(); }
}
function budgetTable(pc) {
  const L = pc.lines;
  if (!L.length) return emptyState("Sin presupuesto capturado ni gastos autorizados.");
  const cell = (l) => (l.mode === "porcentaje" ? `<span class="muted">${nf.format(l.percentage)} %</span>` : money(l.assigned));
  const barH = (l) => (l.pct === null ? "" : `<span class="meter"><span class="${SEM[l.light][0]}" style="width:${Math.min(100, l.pct)}%"></span></span>`);
  const op = L.filter((l) => l.nature === "costo"), ex = L.filter((l) => l.nature !== "costo");
  const rowH = (l) => `<tr><td>${esc(l.category)}</td><td class="num">${cell(l)}</td><td class="num hide-sm">${money(l.authorized)}</td><td class="num hide-sm">${money(l.committed)}</td><td class="num">${money(l.exercised)}</td>
    <td class="num hide-sm">${money(l.paid)}</td><td class="num" style="color:${l.available < 0 ? "var(--bad)" : "inherit"}">${l.mode === "porcentaje" ? "—" : money(l.available)}</td><td class="num nowrap">${pct(l.pct)} ${barH(l)}</td><td>${semBadge(l.light)}</td></tr>`;
  const t = pc.totals;
  return `<div class="table-wrap"><table><thead><tr><th>Categoría</th><th class="num">Asignado</th><th class="num hide-sm">Autorizado</th><th class="num hide-sm">Comprometido</th><th class="num">Ejercido</th><th class="num hide-sm">Pagado</th><th class="num">Disponible</th><th class="num">% ejercido</th><th>Semáforo</th></tr></thead>
    <tbody>${op.map(rowH).join("")}</tbody><tfoot><tr class="total"><td>Total costos</td><td class="num">${money(t.assigned)}</td><td class="num hide-sm">${money(t.authorized)}</td><td class="num hide-sm">${money(t.committed)}</td><td class="num">${money(t.exercised)}</td>
    <td class="num hide-sm">${money(t.paid)}</td><td class="num">${money(t.available)}</td><td class="num">${pct(t.pct)}</td><td>${semBadge(t.light)}</td></tr></tfoot>
    ${ex.length ? `<tbody><tr><td colspan="9" class="small muted">Margen y contingencia (no se suman a los costos)</td></tr>${ex.map(rowH).join("")}</tbody>` : ""}</table></div>`;
}
route(/^\/proyectos\/(\d+)$/, async (main, [id]) => {
  const pr = await api(`/api/projects/${id}`);
  const adm = can.perm("admin_presupuestos");
  const row = (l, v) => `<dt>${l}</dt><dd>${v}</dd>`;
  const acts = [adm ? `<button class="btn" id="ed">Editar</button>` : "", can.perm("registrar_gastos") ? `<a class="btn primary" href="#/gastos/nuevo?project=${pr.id}">${icon("plus")}Registrar gasto</a>` : "",
    canBudget() ? `<a class="btn" href="#/presupuesto?project_id=${pr.id}">Control presupuestal</a>` : ""].join("");
  const ctl = pr.control;
  main.innerHTML = head(`${pr.code} · ${pr.name}`, `${prjBadge(pr.status)}${pr.client ? " · " + esc(pr.client) : ""}`, acts, `<a href="#/proyectos">Proyectos</a> / ${esc(pr.code)}`) +
    `<div class="grid g2"><div class="card"><h2>Datos generales</h2><dl class="detail-list">${row("Responsable", esc(pr.responsible || "—"))}${row("Cliente", esc(pr.client || "—"))}${row("Orden de compra del cliente", esc(pr.client_po || "—"))}
      ${row("Identificación", esc(pr.identification || "—"))}${row("Clasificación", esc(pr.classification || "—"))}${can.cost() ? row("Monto total", money(pr.total_amount)) : ""}${row("Inicio", d10(pr.start_date))}${row("Fin estimado", d10(pr.end_date))}
      ${row("Observaciones", esc(pr.notes || "—"))}</dl></div>
      <div>${docsCard(pr.attachments, `/api/projects/${id}/files`, adm || can.perm("registrar_gastos")).replace('class="card mt"', 'class="card"')}</div></div>` +
    (ctl ? `<div class="card mt"><h2>Presupuesto y control</h2>${ctl.pending_authorization ? `<p class="small muted">Hay ${money(ctl.pending_authorization)} en gastos pendientes de autorización (no cuentan todavía).</p>` : ""}${budgetTable(ctl)}</div>` : "") +
    `<div class="card mt"><h2>Gastos del proyecto</h2>${expTable(pr.expenses)}</div>
    <div class="grid g2 mt"><div class="card"><h2>Órdenes de compra</h2>${table([{ label: "Orden", html: (x) => `<a href="#/compras/${x.id}">${esc(x.folio)}</a>` }, { label: "Proveedor", key: "supplier" }, { label: "Gasto", key: "expense_folio" },
      { label: "Estatus", html: (x) => poBadge(x.status) }, ...(can.cost() ? [{ label: "Total", num: true, get: (x) => money(x.total) }] : [])], pr.purchase_orders, { empty: "Sin órdenes." })}</div>
      <div class="card"><h2>Materiales entregados</h2>${table([{ label: "Código", key: "code" }, { label: "Material", key: "description" }, { label: "Cantidad", num: true, get: (x) => `${num(x.qty)} ${x.unit}` },
        ...(can.cost() ? [{ label: "Costo", num: true, get: (x) => money(x.cost) }] : [])], pr.materials, { empty: "Sin salidas de almacén a este proyecto." })}</div></div>
    <div class="card mt"><h2>Movimientos de inventario</h2>${table([{ label: "Fecha", get: (x) => dt(x.created_at), cls: "nowrap" }, { label: "Folio", key: "folio" }, { label: "Tipo", html: (x) => movBadge(x.type) },
      { label: "Material", get: (x) => `${x.code} · ${x.description}` }, { label: "Cantidad", num: true, get: (x) => num(x.qty) }], pr.movements, { empty: "Sin movimientos." })}</div>`;
  bindDocs(main, `/api/projects/${id}/files`);
  if ($("#ed")) $("#ed").onclick = () => projectForm(pr);
});

// ================================================================ CONTROL PRESUPUESTAL
route(/^\/presupuesto$/, async (main, _m, p) => {
  if (!canBudget()) { main.innerHTML = `<div class="alert bad">El control presupuestal es solo para personal autorizado.</div>`; return; }
  const d = await api("/api/budget?" + new URLSearchParams(Object.fromEntries(Object.entries({ project_id: p.project_id || "", over: p.over || "" }).filter(([, v]) => v))));
  const T = d.thresholds, P = S.meta.all_projects || [];
  const kp = (l, v, c = "") => `<div class="card kpi"><span class="label">${l}</span><span class="value" ${c ? `style="color:${c}"` : ""}>${v}</span></div>`;
  // Texto en el que busca la barra: proyecto, cliente, responsable, estatus, semáforo y categorías de su presupuesto
  const LIGHT = { verde: "verde", amarillo: "amarillo", naranja: "naranja", rojo: "rojo excedido" };
  const txt = (x) => normTxt([x.code, x.name, x.client, x.responsible, S.meta.project_status[x.status] || x.status, LIGHT[x.totals.light] || x.totals.light || "",
    ...x.lines.map((l) => l.category)].join(" "));
  main.innerHTML = head("Control presupuestal", `Asignado contra autorizado, comprometido, ejercido y pagado por proyecto y categoría. Semáforo: amarillo desde ${esc(T.semaforo_amarillo)} %, naranja desde ${esc(T.semaforo_naranja)} %, rojo arriba de ${esc(T.semaforo_rojo)} %.`,
    `<button class="btn" id="exp">${icon("xls")}Exportar</button>`) +
    `<form class="filters card" id="ff"><div class="field" style="flex:2 1 320px"><label for="f_q">Buscar</label><input id="f_q" type="search" value="${esc(p.q || "")}" placeholder="Proyecto, cliente, responsable, categoría o estatus" autocomplete="off"></div>
      <div class="field"><label for="f_p">Proyecto</label><select id="f_p">${opts(P, p.project_id, { blank: "Todos los proyectos", label: prjLabel })}</select></div>
      <label class="check"><input id="f_over" type="checkbox" ${p.over === "1" ? "checked" : ""}> Solo excedidos</label><button class="btn" type="submit">Ver</button></form>
    <div id="b_res"></div>`;
  const draw = () => {
    const q = normTxt($("#f_q").value), words = q ? q.split(" ") : [];
    const list = words.length ? d.projects.filter((x) => { const t = txt(x); return words.every((w) => t.includes(w)); }) : d.projects;
    const sum = (k) => list.reduce((a, x) => a + x.totals[k], 0);
    const asg = sum("assigned"), exe = sum("exercised");
    const byCat = {}; list.forEach((x) => x.lines.filter((l) => l.nature === "costo").forEach((l) => (byCat[l.category] = (byCat[l.category] || 0) + l.exercised)));
    $("#b_res").innerHTML = (words.length ? `<p class="small muted mt">${num(list.length)} de ${num(d.projects.length)} proyectos coinciden con «${esc($("#f_q").value.trim())}». Los totales y gráficas corresponden solo a ellos.</p>` : "") +
      `<div class="grid g4 mt">${kp("Asignado (costos)", money(asg))}${kp("Comprometido", money(sum("committed")))}${kp("Ejercido", money(exe))}${kp("Disponible", money(sum("available")), sum("available") < 0 ? "var(--bad)" : "")}</div>
    <p class="small muted">Cada gasto cuenta una sola vez según su estatus: Comprometido = autorizado o en proceso de compra; Ejercido = compra realizada, pendiente de pago o pagado; Pagado = pagado. Las órdenes de compra no se suman aparte. Disponible = asignado − ejercido.</p>` +
    (!p.project_id && list.length > 1 ? `<div class="grid g2 mt"><div class="card"><h2>% ejercido por proyecto</h2>${bars(list.filter((x) => x.totals.pct !== null).map((x) => ({ label: x.code + " · " + x.name, value: x.totals.pct })).sort((a, b) => b.value - a.value), { fmt: (v) => nf.format(v) + " %", max: 15 })}</div>
      <div class="card"><h2>Ejercido por categoría</h2>${bars(Object.entries(byCat).map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value))}</div></div>` : "") +
    (list.some((x) => x.lines.length) ? list.filter((x) => x.lines.length).map((x) => `<div class="card mt"><div class="row" style="justify-content:space-between;align-items:flex-start"><div><h2 style="margin:0"><a href="#/proyectos/${x.project_id}">${esc(x.code)} · ${esc(x.name)}</a></h2>
      <p class="small muted">${esc(x.client || "Sin cliente")} · Responsable: ${esc(x.responsible || "—")} · ${esc(S.meta.project_status[x.status] || x.status)}${x.pending_authorization ? ` · ${money(x.pending_authorization)} pendientes de autorizar` : ""}</p></div>${semBadge(x.totals.light)}</div>${budgetTable(x)}</div>`).join("")
      : `<div class="card mt">${emptyState(words.length ? "Ningún proyecto con presupuesto coincide con la búsqueda." : p.over ? "Ningún proyecto rebasa su presupuesto." : "Todavía no hay proyectos con presupuesto.")}</div>`) +
    (list.some((x) => !x.lines.length) ? `<div class="card mt"><h2>Proyectos sin presupuesto capturado</h2><p class="small muted">No tienen montos asignados ni gastos autorizados. Captura su presupuesto desde la ficha del proyecto.</p>
      <ul class="docs">${list.filter((x) => !x.lines.length).map((x) => `<li><a href="#/proyectos/${x.project_id}">${esc(x.code)} · ${esc(x.name)}</a></li>`).join("")}</ul></div>` : "");
  };
  draw();
  let tm; $("#f_q").addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(() => { draw(); history.replaceState(null, "", "#/presupuesto?" + new URLSearchParams(Object.fromEntries(Object.entries({ q: $("#f_q").value.trim(), project_id: p.project_id || "", over: p.over || "" }).filter(([, v]) => v)))); }, 250); });
  $("#ff").onsubmit = (e) => { e.preventDefault(); location.hash = "#/presupuesto?" + new URLSearchParams(Object.fromEntries(Object.entries({ q: $("#f_q").value.trim(), project_id: $("#f_p").value, over: $("#f_over").checked ? "1" : "" }).filter(([, v]) => v))); };
  $("#exp").onclick = () => download("/api/budget/export");
});

// ---------------------------------------------------------------- arranque
async function boot() {
  try { const t = localStorage.getItem("theme"); document.documentElement.dataset.theme = t || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"); } catch {}
  if (!S.me) { try { S.me = await api("/api/me"); } catch { return renderLogin(); } }
  S.meta = await api("/api/meta");
  renderShell();
  refreshUnread();
  if (!S.bell) S.bell = setInterval(refreshUnread, 30000);
  if (!location.hash || location.hash === "#/") location.hash = "#/inicio";
  router();
}
boot();
