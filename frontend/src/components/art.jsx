/**
 * Poster art, drawn in code so that every film has some, even one added a minute ago.
 *
 * A film's genres pick a scene; its title picks one of two ink sets. Scenes have no background of
 * their own and run past their edges, so the same drawing works as a poster and as a wide banner.
 */

const hash = (text) => [...text].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);

function Orbit({ i }) {
  return (
    <>
      {[[22, 128, 2.5], [168, 122, 3.5], [180, 262, 2.5], [30, 270, 3.5], [-60, 200, 3], [-140, 140, 4], [260, 150, 3], [150, 288, 2]].map(
        ([x, y, r]) => <circle key={x} cx={x} cy={y} r={r} fill={i.b} />)}
      <g transform="rotate(-20 100 205)">
        <ellipse cx="100" cy="205" rx="92" ry="22" fill="none" stroke={i.b} strokeWidth="9" />
        <circle cx="100" cy="205" r="56" fill={i.a} />
        <path d="M46 190h108a56 56 0 0 0-9-24H55a56 56 0 0 0-9 24zM48 226h104a56 56 0 0 1-13 19H61a56 56 0 0 1-13-19z" fill={i.c} />
        <path d="M8 205a92 22 0 0 0 184 0" fill="none" stroke={i.b} strokeWidth="9" />
        <rect x="24" y="211" width="20" height="13" rx="3" fill={i.text} />
      </g>
    </>
  );
}

function Tumbler({ i }) {
  return (
    <>
      <ellipse cx="100" cy="280" rx="66" ry="10" fill={i.c} />
      <path d="M62 178h76l-10 98a6 6 0 0 1-6 5H78a6 6 0 0 1-6-5z" fill={i.b} />
      <path d="M66.500 200h67l-7.500 70a4 4 0 0 1-4 4H78a4 4 0 0 1-4-4z" fill={i.a} />
      <path d="M66.500 200h67l-1.200 11h-64.600z" fill={i.c} />
      <g fill="none" stroke={i.b} strokeWidth="9" strokeLinecap="round">
        <path d="M80 164c-14-14 12-22 0-38" /><path d="M121 164c-14-14 12-22 0-38" />
      </g>
      <path d="M100 160l-8-14 16-12-8-18" fill="none" stroke={i.a} strokeWidth="9" strokeLinejoin="round" strokeLinecap="round" />
    </>
  );
}

function Signals({ i }) {
  const rings = [14, 32, 50, 68, 86];
  return (
    <>
      {[-20, 0, 40, 80, 120, 160, 200, 240, 280].map((x, n) => (
        <path key={x} d={`M${x + 20} ${128 + (n % 3) * 22}l-12 34M${x + 4} ${214 + (n % 2) * 26}l-12 34`} stroke={i.c} strokeWidth="4" strokeLinecap="round" />
      ))}
      <g fill="none" strokeWidth="7">
        {rings.map((r) => <circle key={r} cx="52" cy="250" r={r} stroke={i.a} />)}
        {rings.map((r) => <circle key={r} cx="152" cy="178" r={r} stroke={i.b} />)}
      </g>
      <circle cx="52" cy="250" r="8" fill={i.a} /><circle cx="152" cy="178" r="8" fill={i.b} />
    </>
  );
}

const Kite = ({ x, y, s, turn, one, two }) => (
  <g transform={`translate(${x} ${y}) rotate(${turn}) scale(${s})`}>
    <path d="M0 46c14 16-12 26 2 44s-10 22 0 40" fill="none" stroke={one} strokeWidth="3.500" />
    <path d="M0-50L36 0 0 48-36 0z" fill={one} /><path d="M0-50L36 0H0zM0 48L-36 0H0z" fill={two} />
  </g>
);

function Kites({ i }) {
  return (
    <>
      <path d="M-900 262q225-40 450 0t450 0 450 0 450 0v400h-1800z" fill={i.c} />
      <Kite x={128} y={168} s={1.05} turn={24} one={i.a} two={i.b} />
      <Kite x={48} y={196} s={0.6} turn={-16} one={i.b} two={i.text} />
      <Kite x={176} y={244} s={0.4} turn={10} one={i.text} two={i.a} />
    </>
  );
}

function NightTrain({ i }) {
  return (
    <>
      <circle cx="100" cy="190" r="78" fill={i.b} />
      <path d="M-900 268h2000v400h-2000z" fill={i.c} />
      <path d="M70 268L10 330M130 268l60 62" stroke={i.b} strokeWidth="5" />
      <path d="M60 170a22 22 0 0 1 22-22h36a22 22 0 0 1 22 22v92a8 8 0 0 1-8 8H68a8 8 0 0 1-8-8z" fill={i.a} />
      <path d="M70 176a10 10 0 0 1 10-10h15v34H70zM130 176a10 10 0 0 0-10-10h-15v34h25z" fill={i.c} />
      <path d="M60 212h80v10H60z" fill={i.b} />
      <circle cx="100" cy="242" r="13" fill={i.b} /><circle cx="100" cy="242" r="7" fill={i.text} />
    </>
  );
}

function Projector({ i }) {
  const reel = (x, y, r) => (
    <g key={x}>
      <circle cx={x} cy={y} r={r} fill={i.c} />
      {[0, 72, 144, 216, 288].map((t) => (
        <circle key={t} cx={x + Math.cos((t * Math.PI) / 180) * r * 0.58} cy={y + Math.sin((t * Math.PI) / 180) * r * 0.58} r={r * 0.2} fill={i.a} />
      ))}
    </g>
  );
  return (
    <>
      <path d="M104 226L-900-60v720L104 246z" fill={i.b} />
      {reel(128, 170, 30)}{reel(176, 182, 22)}
      <rect x="112" y="204" width="80" height="58" rx="7" fill={i.c} />
      <rect x="98" y="222" width="18" height="28" rx="3" fill={i.a} />
      <path d="M128 262l-14 60M176 262l14 60" stroke={i.c} strokeWidth="8" />
    </>
  );
}

function Well({ i }) {
  return (
    <>
      {[[150, i.c], [92, i.a], [70, i.c], [50, i.a], [31, "#050807"]].map(([r, fill]) => (
        <ellipse key={r} cx="100" cy="214" rx={r} ry={r * 0.72} fill={fill} />
      ))}
      <path d="M78 214q9-11 18 0-9 9-18 0zM104 214q9-11 18 0-9 9-18 0z" fill={i.b} />
      <circle cx="87" cy="213" r="2.500" /><circle cx="113" cy="213" r="2.500" />
    </>
  );
}

function Burst({ i }) {
  const points = Array.from({ length: 32 }, (_, n) => {
    const r = n % 2 ? 46 : 88, a = (n * Math.PI) / 16;
    return `${100 + Math.cos(a) * r},${210 + Math.sin(a) * r}`;
  }).join(" ");
  return (
    <>
      {[-16, 14, 44].map((y) => <path key={y} d={`M-900 ${470 + y}L1100 ${-90 + y}`} stroke={i.c} strokeWidth="10" />)}
      <polygon points={points} fill={i.a} />
      <circle cx="100" cy="210" r="33" fill={i.b} />
      <path d="M92 194l22 16-22 16z" fill={i.c} />
    </>
  );
}

// Earlier entries win, so a romantic drama gets the romance scene. Inks: a, b, c, then the title.
const ink = (bg, a, b, c, text) => ({ bg, a, b, c, text });
const SCENES = [
  [["Sci-Fi", "Fantasy"], Orbit, ink("#c3e4ff", "#ff6b3d", "#3556c9", "#d93f2b", "#132a6b"), ink("#ded6ff", "#ff8a3d", "#4a2fa8", "#e2601f", "#2a1670")],
  [["Horror"], Well, ink("#dcf29a", "#4f8f3a", "#f9ff9a", "#97c765", "#173316"), ink("#ffd0c2", "#9a2f46", "#ffe3a0", "#e4776a", "#4a0f1f")],
  [["Family", "Adventure", "Animation"], Kites, ink("#a9dcf7", "#e23a2e", "#ffcf2b", "#2f9e66", "#12306b"), ink("#ffdc75", "#1c56a8", "#f2542d", "#3aa57a", "#4a1408")],
  [["Romance", "Musical"], Signals, ink("#c9efec", "#e8486a", "#147a84", "#86cdc9", "#0c3f45"), ink("#ffdbe3", "#d97400", "#b3264a", "#f2a7b8", "#6e0f2a")],
  [["Comedy"], Tumbler, ink("#ffc14d", "#b2431a", "#fff1cf", "#7c2a10", "#5c1a08"), ink("#ff9d8a", "#8c2f1b", "#fff1cf", "#6e2114", "#3b0f06")],
  [["Action", "Sports"], Burst, ink("#ffd43d", "#e0302a", "#fff3d0", "#1b1b1b", "#1b1b1b"), ink("#c6e3ff", "#ff5a36", "#ffd21f", "#2563a8", "#0f2f55")],
  [["Mystery", "Crime", "Thriller"], NightTrain, ink("#e8dbf8", "#e4572e", "#ffdf85", "#6b468a", "#3b1457"), ink("#cdeaf5", "#d6483a", "#ffe39a", "#2f6d91", "#14324d")],
  [["Drama", "Historical", "Documentary"], Projector, ink("#ffdfbd", "#f29a2e", "#fff4e2", "#7a3420", "#5a1a0a"), ink("#d9efd4", "#e9a52f", "#f5fcf0", "#3d7350", "#17361f")],
];

function look(film) {
  const genres = film.genres ?? [];
  const [, Scene, ...inks] = SCENES.find(([names]) => names.some((n) => genres.includes(n))) ?? SCENES.at(-1);
  return { Scene, inks: inks[hash(film.title) % 2] };
}

export const inksOf = (film) => look(film).inks;

export function Scene({ film, className = "", box = "0 0 200 300" }) {
  const { Scene: Drawing, inks } = look(film);
  return (
    <svg viewBox={box} aria-hidden="true" className={`overflow-visible ${className}`}><Drawing i={inks} /></svg>
  );
}

/** Text sized to the poster (cqw), so that the longest word always fits on one line. */
function PosterTitle({ title, color }) {
  const longest = Math.max(...title.split(/\s+/).map((w) => w.length));
  return (
    <span className="title absolute inset-x-[7%] top-[5.5%] block text-balance" style={{ color, fontSize: `${Math.min(title.length > 20 ? 11.5 : 16.5, 132 / longest)}cqw` }}>
      {title}
    </span>
  );
}

export function Poster({ film, className = "" }) {
  const inks = inksOf(film);
  if (film.poster_url) {
    return <img src={film.poster_url} alt="" loading="lazy" className={`aspect-[2/3] w-full object-cover ${className}`} />;
  }
  return (
    <span aria-hidden="true" className={`relative block aspect-[2/3] w-full overflow-hidden [container-type:inline-size] ${className}`} style={{ background: inks.bg }}>
      <Scene film={film} className="absolute inset-0 size-full" />
      <PosterTitle title={film.title} color={inks.text} />
    </span>
  );
}

/** A small square of the scene, for lists. */
export function Stamp({ film, className = "" }) {
  return (
    <span aria-hidden="true" className={`relative block overflow-hidden ${className}`} style={{ background: inksOf(film).bg }}>
      <Scene film={film} box="0 108 200 190" className="absolute inset-0 size-full" />
    </span>
  );
}
