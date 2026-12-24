// The picture behind the subtitle: a street at night, a lit shop, somebody saying something.
const SHOPS = { fr: 'BOULANGERIE', de: 'BÄCKEREI', it: 'PANIFICIO', es: 'PANADERÍA', en: 'BAKERY' };

export function scene(code) {
  const holder = document.createElement('div');
  const windows = [[40, 60], [120, 60], [40, 170], [200, 170], [900, 50], [1060, 50], [980, 150], [1120, 150]]
    .map(([x, y], i) => `<rect x="${x}" y="${y}" width="44" height="64" fill="${i % 3 ? '#12313b' : '#8a6a35'}"/>`).join('');
  holder.innerHTML = `<svg viewBox="0 0 1200 560" preserveAspectRatio="xMinYMax slice" aria-hidden="true">
    <rect width="1200" height="560" fill="#0d242d"/>
    <path d="M0 0h290v560H0zM860 0h340v560H860z" fill="#0f2c36"/>${windows}
    <rect x="290" y="20" width="570" height="540" fill="#17404a"/>
    <rect x="320" y="66" width="510" height="52" fill="#0a1a20"/>
    <text x="690" y="104" text-anchor="middle" font-family="Atkinson, sans-serif" font-weight="700" font-size="29" letter-spacing="4" fill="#f2c069">${SHOPS[code]}</text>
    <path d="M320 118h510l22 46H298z" fill="#7d2f2a"/><path d="M383 118h64l3 46h-70zM511 118h64v46h-64zM639 118h64l5 46h-66zM767 118h63l22 46h-73z" fill="#d9cfb8"/>
    <rect x="320" y="164" width="350" height="304" fill="#c98f3c"/><rect x="332" y="176" width="326" height="280" fill="#e6b259"/>
    <path d="M332 392h326v12H332z" fill="#8a5a22"/>
    <g fill="#a8682a"><ellipse cx="380" cy="380" rx="34" ry="13"/><ellipse cx="455" cy="380" rx="34" ry="13"/><ellipse cx="530" cy="380" rx="34" ry="13"/><ellipse cx="605" cy="380" rx="34" ry="13"/></g>
    <rect x="700" y="164" width="130" height="396" fill="#0a1a20"/><rect x="712" y="178" width="106" height="204" fill="#e6b259"/>
    <rect y="520" width="1200" height="40" fill="#0a1a20"/><path d="M320 520h350l60 40H270z" fill="#6d5426"/>
    <g fill="#050c10"><path d="M196 560c0-92 22-128 66-134 -26-12-34-36-30-60 5-30 30-46 58-42 30 4 48 26 45 54l14 24-14 5c0 26-10 36-30 34 42 12 62 46 64 119z"/>
    <path d="M1016 560c-4-78-20-104-60-112 26-8 32-30 30-50-3-28-24-44-52-42-26 2-44 18-46 42-12 4-18 40 4 48-48 8-66 40-70 114z"/></g>
    <g fill="none" stroke="#ffe04a" stroke-width="7" stroke-linecap="round"><path d="M372 392q10 12 0 26"/><path d="M396 380q20 24 0 50"/><path d="M420 368q30 36 0 74"/></g>
  </svg>`;
  return holder.firstElementChild;
}
