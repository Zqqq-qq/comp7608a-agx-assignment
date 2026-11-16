import fs from "node:fs";
const rows = JSON.parse(fs.readFileSync(".agx-tools/data/top/profile.json","utf8"));
const q = (arr, p) => { const a = arr.filter(x => x !== null && Number.isFinite(x)).sort((x,y)=>x-y); return a.length ? a[Math.floor((a.length-1)*p)] : null; };
const pick = k => rows.map(r => r[k]);
const med = k => q(pick(k), 0.5);
const top10 = rows.filter(r => r.matches >= 4);
console.log("players:", rows.length, "| with >=4 matches:", top10.length);
console.log("\n=== 全体中位数 ===");
for (const k of ["firePerRound","hitRate","dmgPerRound","killsPerRound","deathsPerRound","engMedian","stationary","crouch","yawDegPerFrame"]) {
  console.log(`  ${k.padEnd(18)} median=${med(k)} p25=${q(pick(k),0.25)} p75=${q(pick(k),0.75)}`);
}
const z = rows.find(r => r.name === "Zqqq-qq");
console.log("\nZqqq-qq(官方v2):", JSON.stringify(z));
const best = rows.filter(r=>r.matches>=4).sort((a,b)=>b.firePerRound-a.firePerRound).slice(0,5);
console.log("\n开火最多的前 5 名（>=4 场）:", best.map(r=>`${r.name} ${r.firePerRound}/回合`).join(" | "));
console.log("\nprofile.json 大小:", fs.statSync(".agx-tools/data/top/profile.json").size, "字节");
