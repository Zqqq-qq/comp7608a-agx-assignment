// Behaviour profile of top-ranked players from public frames + events.
// Streaming version: gunzip line-by-line (frames are ~35 MB gz, ~500 MB raw).
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import zlib from "node:zlib";

// auth is optional: pass --key=<path> or set AGX_API_KEY_FILE.
// without a key the script still works on cached data but cannot fetch new matches.
const argv = process.argv.slice(2);
const argOf = (name, dflt = null) => {
  const hit = argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.split("=").slice(1).join("=") : dflt;
};
const KEY_FILE = argOf("key", process.env.AGX_API_KEY_FILE || null);
const key = KEY_FILE && fs.existsSync(KEY_FILE) ? fs.readFileSync(KEY_FILE, "utf8").trim() : null;
if (!key) console.warn("[warn] 未提供 API key（--key / AGX_API_KEY_FILE），将只能使用已缓存的对局");
const AH = key ? { Authorization: "Bearer " + key, "User-Agent": "dsh", Accept: "application/json" }
               : { "User-Agent": "dsh", Accept: "application/json" };
const H = { "User-Agent": "dsh", Accept: "application/json" };
const CID = "2a97f94f-816a-52b7-b4b8-5925db160245";
const DIR = argOf("out", ".agx-tools/data/top");
fs.mkdirSync(DIR, { recursive: true });

const TOP_N = 18;
const MATCHES_PER_PLAYER = 6;
const CONCURRENCY = 10;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getJSON(url, headers = H, tries = 4) {
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { headers });
      if (r.status === 200) return await r.json();
      await sleep(600 * (i + 1));
    } catch { await sleep(600 * (i + 1)); }
  }
  return null;
}

async function download(url, dest, headers = H, tries = 3) {
  if (fs.existsSync(dest) && fs.statSync(dest).size > 1000) return fs.statSync(dest).size;
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { headers });
      if (r.status !== 200) { await sleep(1000 * (i + 1)); continue; }
      fs.writeFileSync(dest, Buffer.from(await r.arrayBuffer()));
      return fs.statSync(dest).size;
    } catch { await sleep(1000 * (i + 1)); }
  }
  return -1;
}

async function* frameLines(frPath) {
  const input = fs.createReadStream(frPath).pipe(zlib.createGunzip());
  const rl = readline.createInterface({ input, crlfDelay: Infinity });
  for await (const line of rl) if (line.trim()) yield JSON.parse(line);
}

// ---------------------------------------------------------------- players
const lb = await getJSON(`https://agx.cool/api/v1/competitions/${CID}/leaderboard`, AH);
const board = (lb?.items ?? []).slice(0, TOP_N);
console.log(`top ${board.length}:`, board.slice(0, 6).map((p) => `#${p.rank} ${p.display_name} ${p.rating}`).join(" | "));

const matches = [];
for (let off = 0; off < 300; off += 100) {
  const page = await getJSON(`https://agx.cool/api/v1/matches?competition_id=${CID}&limit=100&offset=${off}`);
  if (!page?.items?.length) break;
  matches.push(...page.items);
  if (page.items.length < 100) break;
}
console.log("matches in pool:", matches.length);

const byPlayer = new Map(board.map((p) => [p.display_name, []]));
for (const m of matches) for (const q of m.participants || []) {
  if (byPlayer.has(q.display_name)) byPlayer.get(q.display_name).push(m.id);
}
const chosen = [];
for (const p of board) {
  const list = byPlayer.get(p.display_name) || [];
  if (list.length < 2) continue;
  chosen.push({ ...p, available: list.length, matches: list.slice(0, MATCHES_PER_PLAYER) });
}
const wanted = [...new Set(chosen.flatMap((c) => c.matches))];
console.log(`players: ${chosen.length} | unique matches: ${wanted.length} (~${(wanted.length * 35 / 1024).toFixed(1)} GB)`);

let done = 0;
async function fetchOne(mid) {
  await download(`https://agx.cool/api/v1/python-submissions/recordings/${mid}/events`, path.join(DIR, `${mid}.events.jsonl`));
  await download(`https://agx.cool/api/v1/python-submissions/recordings/${mid}/frames`, path.join(DIR, `${mid}.frames.jsonl.gz`), AH);
  done++;
  if (done % 3 === 0) console.log(`  fetched ${done}/${wanted.length}`);
}
for (let i = 0; i < wanted.length; i += CONCURRENCY) await Promise.all(wanted.slice(i, i + CONCURRENCY).map(fetchOne));
console.log("download done");

// ---------------------------------------------------------------- analysis
const seatOf = new Map();
for (const m of matches) {
  const map = new Map();
  for (const q of m.participants || []) map.set(q.display_name, { seat: q.seat, team: q.team });
  seatOf.set(m.id, map);
}

const stats = new Map();
function acc(name) {
  if (!stats.has(name)) stats.set(name, {
    matches: new Set(), frames: 0, alive: 0, speedSum: 0, speedN: 0, slow: 0,
    yawSum: 0, yawN: 0, crouch: 0, fires: 0, hits: 0, kills: 0, deaths: 0, damage: 0,
    rounds: 0, plantStart: 0, plantDone: 0, defuseStart: 0, defuseDone: 0, engage: [],
  });
  return stats.get(name);
}

for (const mid of wanted) {
  const evPath = path.join(DIR, `${mid}.events.jsonl`);
  const frPath = path.join(DIR, `${mid}.frames.jsonl.gz`);
  if (!fs.existsSync(evPath) || !fs.existsSync(frPath)) { console.log("  skip (missing)", mid.slice(0, 8)); continue; }
  const seats = seatOf.get(mid) || new Map();
  const nameOfSeat = new Map([...seats.entries()].map(([n, v]) => [v.seat, n]));
  const watched = new Set(nameOfSeat.values());

  const fireTicks = new Set();
  const fires = [];
  let rounds = 0;
  for (const line of fs.readFileSync(evPath, "utf8").split("\n")) {
    if (!line.trim()) continue;
    const e = JSON.parse(line);
    if (e.type === "round_end") { rounds++; continue; }
    if (e.type === "fire") {
      const n = nameOfSeat.get(e.player);
      if (!n) continue;
      acc(n).fires++;
      if (e.match_tick != null) { fireTicks.add(e.match_tick); fires.push({ name: n, tick: e.match_tick, from: e.from }); }
    } else if (e.type === "hit") {
      const n = nameOfSeat.get(e.player);
      if (n) { acc(n).hits++; acc(n).damage += e.hp_damage || 0; }
    } else if (e.type === "kill") {
      const v = nameOfSeat.get(e.target); if (v) acc(v).deaths++;
      for (const a of e.attackers || []) { const k = nameOfSeat.get(a); if (k) acc(k).kills++; }
    } else if (e.type === "plant_start") { const n = nameOfSeat.get(e.player); if (n) acc(n).plantStart++; }
    else if (e.type === "plant_complete_detail") { const n = nameOfSeat.get(e.player); if (n) acc(n).plantDone++; }
    else if (e.type === "defuse_start") { const n = nameOfSeat.get(e.player); if (n) acc(n).defuseStart++; }
    else if (e.type === "defuse_complete_detail") { const n = nameOfSeat.get(e.player); if (n) acc(n).defuseDone++; }
  }

  const positions = new Map();
  const prevYaw = new Map();
  for await (const f of frameLines(frPath)) {
    const row = {};
    const want = fireTicks.has(f.match_tick);
    for (const p of f.players) {
      row[p.seat] = { x: p.x, y: p.y, team: p.team };
      const name = nameOfSeat.get(p.seat);
      if (!name) continue;
      const s = acc(name);
      s.matches.add(mid);
      s.frames++;
      if (p.alive) s.alive++;
      const sp = Math.hypot(p.vx || 0, p.vy || 0);
      s.speedSum += sp; s.speedN++;
      if (sp < 0.5) s.slow++;
      if (p.crouch) s.crouch++;
      const py = prevYaw.get(p.seat);
      if (py !== undefined) {
        const d = Math.abs(((p.yaw - py + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI);
        s.yawSum += d; s.yawN++;
      }
      prevYaw.set(p.seat, p.yaw);
    }
    if (want) positions.set(f.match_tick, row);
  }

  for (const fr of fires) {
    const row = positions.get(fr.tick);
    if (!row || !fr.from) continue;
    const meSeat = Object.entries(row).find(([, p]) => Math.abs(p.x - fr.from[0]) < 0.02 && Math.abs(p.y - fr.from[1]) < 0.02)?.[0];
    const myTeam = meSeat !== undefined ? row[meSeat].team : null;
    let best = null;
    for (const p of Object.values(row)) {
      if (myTeam !== null && p.team === myTeam) continue;
      const d = Math.hypot(p.x - fr.from[0], p.y - fr.from[1]);
      if (best === null || d < best) best = d;
    }
    if (best !== null) acc(fr.name).engage.push(best);
  }
  // only players who actually appear in THIS match get the rounds counted
  for (const [name, s] of stats.entries()) if (s.matches.has(mid)) s.rounds += rounds;
}

const rows = [...stats.entries()].map(([name, s]) => {
  const eng = s.engage.slice().sort((a, b) => a - b);
  return {
    name, matches: s.matches.size, rounds: s.rounds,
    firePerRound: s.rounds ? +(s.fires / s.rounds).toFixed(2) : 0,
    hitRate: s.fires ? +(s.hits / s.fires).toFixed(3) : 0,
    dmgPerRound: s.rounds ? +(s.damage / s.rounds).toFixed(0) : 0,
    killsPerRound: s.rounds ? +(s.kills / s.rounds).toFixed(2) : 0,
    deathsPerRound: s.rounds ? +(s.deaths / s.rounds).toFixed(2) : 0,
    engMedian: eng.length ? +eng[Math.floor(eng.length / 2)].toFixed(1) : null,
    stationary: s.speedN ? +(100 * s.slow / s.speedN).toFixed(1) : 0,
    crouch: s.frames ? +(100 * s.crouch / s.frames).toFixed(1) : 0,
    yawDegPerFrame: s.yawN ? +(180 / Math.PI * s.yawSum / s.yawN).toFixed(2) : 0,
    plantPerRound: s.rounds ? +(s.plantStart / s.rounds).toFixed(2) : 0,
  };
}).sort((a, b) => b.firePerRound - a.firePerRound);

fs.writeFileSync(path.join(DIR, "profile.json"), JSON.stringify(rows, null, 2));
console.log(`\nwrote ${path.join(DIR, "profile.json")} (${rows.length} players)`);
console.log("name                       | matches rounds fire/rd hit%  dmg/rd k/rd d/rd | engMed | still% crouch% yaw°/f");
for (const r of rows) {
  console.log(
    `${String(r.name).padEnd(26).slice(0, 26)}| ${String(r.matches).padStart(7)} ${String(r.rounds).padStart(6)} ` +
    `${r.firePerRound.toFixed(2).padStart(7)} ${(100 * r.hitRate).toFixed(0).padStart(4)}% ${String(r.dmgPerRound).padStart(6)} ` +
    `${r.killsPerRound.toFixed(2).padStart(4)} ${r.deathsPerRound.toFixed(2).padStart(4)} | ${String(r.engMedian).padStart(6)} | ` +
    `${r.stationary.toFixed(0).padStart(5)}% ${r.crouch.toFixed(0).padStart(6)}% ${r.yawDegPerFrame.toFixed(1).padStart(6)}`);
}
