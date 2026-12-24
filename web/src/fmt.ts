/** Mise en forme française. Aucun calcul métier ici : le navigateur n'invente ni seuil ni indicateur. */
export type Num = number | null | undefined;
const cache = new Map<string, Intl.NumberFormat>();
const nf = (d: number, sign = false) => {
  const k = `${d}${sign}`;
  let f = cache.get(k);
  if (!f) cache.set(k, (f = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d, signDisplay: sign ? "exceptZero" : "auto" })));
  return f;
};
export const ND = "N/D";
export const num = (x: Num, d = 2) => (x == null || !isFinite(x) ? ND : nf(d).format(Math.abs(x) < 0.5 * 10 ** -d ? 0 : x));          // jamais « -0,00 »
export const sgn = (x: Num, d = 2) => (x == null || !isFinite(x) ? ND : nf(d, true).format(x));
export const usd = (cents: Num, sign = false, d = 2) => (cents == null ? ND : `${sign ? sgn(cents / 100, d) : num(cents / 100, d)} $`);
export const pct = (x: Num, d = 1) => (x == null ? ND : `${num(x, d)} %`);
const tf = (tz: string, o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("fr-FR", { timeZone: tz, hour12: false, ...o });
const NYs = tf("America/New_York", { hour: "2-digit", minute: "2-digit", second: "2-digit" }), NYm = tf("America/New_York", { hour: "2-digit", minute: "2-digit" });
const PAs = tf("Europe/Paris", { hour: "2-digit", minute: "2-digit", second: "2-digit" }), PAm = tf("Europe/Paris", { hour: "2-digit", minute: "2-digit" });
const NYd = tf("America/New_York", { day: "2-digit", month: "2-digit", year: "numeric" }), NYdm = tf("America/New_York", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const D = (us: Num) => new Date((us ?? 0) / 1000);
export const ny = (us: Num, s = false) => (us == null ? ND : (s ? NYs : NYm).format(D(us)));
export const paris = (us: Num, s = false) => (us == null ? ND : (s ? PAs : PAm).format(D(us)));
export const day = (us: Num) => (us == null ? ND : NYd.format(D(us)));
export const dayTime = (us: Num) => (us == null ? ND : NYdm.format(D(us)));
export const local = (sec: Num) => (sec == null ? "jamais" : new Date(sec * 1000).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }));
export const dur = (s: number) => { const a = Math.abs(Math.round(s)), h = Math.floor(a / 3600), m = Math.floor((a % 3600) / 60); return h ? `${h} h ${String(m).padStart(2, "0")}` : m ? `${m} min ${String(a % 60).padStart(2, "0")} s` : `${a} s`; };
export const big = (x: Num) => (x == null ? ND : Math.abs(x) >= 1e9 ? `${num(x / 1e9, 2)} Md` : Math.abs(x) >= 1e6 ? `${num(x / 1e6, 1)} M` : Math.abs(x) >= 1e4 ? `${num(x / 1e3, 0)} k` : num(x, 0));
/** Messages du serveur : virgule décimale et symboles lisibles. */
export const frs = (x: unknown) => String(x).replace(/(\d)\.(\d)/g, "$1,$2").replace(">=", "≥").replace("<=", "≤");
export const cls = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");
export const SCN = { hausse: "Hausse", baisse: "Baisse", range: "Range" } as const;
export type Scn = keyof typeof SCN;
/** Durée projetée d'une ligne d'analyse : réglable, donc distincte du profil 5 ou 30. */
export const mins = (r: { minutes?: number; horizon: number }) => r.minutes ?? r.horizon;
/** Heure d'une annonce selon la précision donnée par sa source. */
export const when = (e: { scheduled: number; precision?: string }, f: (t: number) => string = ny) => (e.precision === "jour" ? "heure inconnue" : (e.precision === "approximatif" ? "vers " : "") + f(e.scheduled));
export const EXIT: Record<string, string> = { scalping: "Scalping", day: "Day trading", hybrid: "Hybride" };
