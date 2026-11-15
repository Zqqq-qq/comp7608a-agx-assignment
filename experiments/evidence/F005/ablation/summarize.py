from pathlib import Path
import collections
import csv
import datetime
import hashlib
import io
import json
import statistics

ROOT=Path(__file__).resolve().parent
plan=json.loads((ROOT/'plan.json').read_text())
rows=json.loads((ROOT/'results.json').read_text())
labels=list(plan['variants'])
assert len(rows)==plan['num_matches']
assert len({r['task_id'] for r in rows})==len(rows)
issues=[]
for r in rows:
    if r['status']!='completed' or r.get('all_faults',0):
        issues.append(r['task_id']);continue
    m=json.loads((ROOT/'runs'/r['task_id']/'manifest.json').read_text())
    for seat,a in enumerate(m['agents']):
        h=plan['variants'][r['variant']]['sha256'] if seat//5==r['candidate_team'] else plan['opponent']['source_sha256']
        assert a['sha256']==h,(r['task_id'],seat)
    assert m['config']['map']==r['map'] and m['config']['seed']==r['seed']

def aggregate(data):
    valid=[r for r in data if r['status']=='completed' and not r.get('all_faults',0)]
    c=collections.Counter()
    for r in valid:c.update(r['candidate_counters'])
    rw=sum(r['round_wins'] for r in valid);rl=sum(r['round_losses'] for r in valid)
    return dict(attempted=len(data),valid=len(valid),wins=sum(r['won'] is True for r in valid),
        losses=sum(r['won'] is False for r in valid),ties=sum(r['won'] is None for r in valid),
        rounds_won=rw,rounds_lost=rl,round_win_share=rw/(rw+rl) if rw+rl else None,
        mean_match_round_win_share=statistics.mean(r['round_win_share'] for r in valid) if valid else None,
        damage=sum(r['candidate_damage'] for r in valid),
        kills=sum(r['candidate_kills'] for r in valid),deaths=sum(r['candidate_deaths'] for r in valid),
        actual_fire_events=sum(r['actual_fire_events'] for r in valid),
        plant_completions=sum(r['plant_completions'] for r in valid),defuse_completions=sum(r['defuse_completions'] for r in valid),
        fault_count=sum(r.get('all_faults',0) for r in data),zero_visible_matches=sum(r['candidate_counters'].get('visible_callbacks',0)==0 for r in valid),
        visible_callback_share=c['visible_callbacks']/c['alive_live_callbacks'] if c['alive_live_callbacks'] else 0,
        eligible_sound_callback_share=c['callbacks_with_eligible_sound']/c['alive_live_callbacks'] if c['alive_live_callbacks'] else 0,
        observation_counters=dict(c))

agg={label:aggregate([r for r in rows if r['variant']==label]) for label in labels}
by_map={m:{label:aggregate([r for r in rows if r['map']==m and r['variant']==label]) for label in labels} for m in plan['maps']}
def key(r):return r['map'],r['seed'],r['candidate_team']
base={key(r):r for r in rows if r['variant']=='baseline' and r['status']=='completed' and not r.get('all_faults',0)}
paired={}
for label in labels[1:]:
    pairs=[(base[key(r)],r) for r in rows if r['variant']==label and key(r) in base and r['status']=='completed' and not r.get('all_faults',0)]
    diffs=[b['round_win_share']-a['round_win_share'] for a,b in pairs]
    # Same-condition views of all arms, not independently sampled round trials.
    paired[label]=dict(pairs=len(pairs),mean_round_share_delta=statistics.mean(diffs) if diffs else None,
        improved=sum(d>1e-10 for d in diffs),worse=sum(d< -1e-10 for d in diffs),same=sum(abs(d)<=1e-10 for d in diffs),
        total_damage_delta=sum(b['candidate_damage']-a['candidate_damage'] for a,b in pairs))
summary=dict(record_id=plan['record_id'],finished_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
    completed_matches=len(rows),issues=issues,by_variant=agg,by_map=by_map,paired_vs_baseline=paired,
    caveats=['FPSLab approximate quick preset, not AGX; shortened timing and coarse collision/audio',
             'Five homogeneous agents per team; does not identify the gain for a single learning seat',
             'Only two seeds per map, correlated paired conditions, no significance or universal-superiority claim',
             'Eligible sounds may be teammates; counts are opportunities, not proof of useful enemy information',
             'Zero-contact matches cannot measure combat benefit; report them explicitly',
             'No training, AGX upload/activation or default-policy change'])
(ROOT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
with (ROOT/'matches.csv').open('w',newline='') as f:
    cols=['task_id','variant','map','seed','candidate_team','status','won','round_wins','round_losses','candidate_kills','candidate_deaths','candidate_damage','actual_fire_events','all_faults']
    w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows(sorted(rows,key=lambda r:r['task_id']))
names={'baseline':'声音关、扫视关','sound_only':'仅声音开','scan_only':'仅扫视开','sound_and_scan':'声音＋扫视开'}
lines=['# JUN-LOCAL-002：声音与扫视独立/组合对照', '',
    '用户要求：在 FPSLab 对照测试声音、扫视及其组合，对手固定为 HowseaonLink V3.1。', '',
    '## 固定条件', '',
    '- Jun v0.1 五人队对 V3.1 五人队；基准与三个变体仅声音/扫视开关不同，记忆等配置不变。',
    '- 五图 × 两种子（36160、36161）× 起始队伍位置互换；每配置20场，共80场。',
    '- 使用冻结 FPSLab 0.3 的 quick 短局预设；不是 AGX 或官方标准赛程。完整时钟/配置见逐场 manifest.json。',
    '- 主指标为回合胜率；辅以比赛胜负平、伤害、实际开火、接敌和声音机会。未按中途结果调参或换种子。',
    '- 保留代码/参数/hash、引擎快照、完整本地事件、逐席观察/动作计数及结果；未保存训练轨迹、未训练。', '',
    '## 实测汇总', '',
    '| 配置 | 有效场数 | 胜/平/负 | 回合得分 | 回合胜率 | 总伤害 | 实际开火 | 击杀/阵亡 |',
    '|---|---:|---:|---:|---:|---:|---:|---:|']
for label,a in agg.items():
    lines.append(f"| {names[label]} | {a['valid']} | {a['wins']}/{a['ties']}/{a['losses']} | {a['rounds_won']}:{a['rounds_lost']} | {a['round_win_share']:.1%} | {a['damage']:.1f} | {a['actual_fire_events']} | {a['kills']}/{a['deaths']} |")
lines+=['','## 与基准逐条件配对比较','','| 配置 | 回合胜率平均差（百分点） | 改善/相同/变差条件数 | 总伤害差 |','|---|---:|---:|---:|']
for label,p in paired.items():
    lines.append(f"| {names[label]} | {p['mean_round_share_delta']*100:+.2f} | {p['improved']}/{p['same']}/{p['worse']} | {p['total_damage_delta']:+.1f} |")
lines+=['','## 地图与接敌覆盖','','| 地图 | 基准回合 | 声音回合 | 扫视回合 | 组合回合 |','|---|---:|---:|---:|---:|']
for m,arms in by_map.items():lines.append('| '+m+' | '+' | '.join(f"{arms[l]['rounds_won']}:{arms[l]['rounds_lost']}" for l in labels)+' |')
lines+=['','## 本轮观察','',
    f"- 仅声音：比赛胜场 {agg['sound_only']['wins']}，基准 {agg['baseline']['wins']}；逐条件配对的场均回合胜率差 {paired['sound_only']['mean_round_share_delta']*100:+.2f} 个百分点。改善/相同/变差为 {paired['sound_only']['improved']}/{paired['sound_only']['same']}/{paired['sound_only']['worse']}，不是所有条件都受益。",
    f"- 仅扫视：总伤害比基准变化 {(agg['scan_only']['damage']/agg['baseline']['damage']-1)*100:+.1f}%，总阵亡 {agg['baseline']['deaths']} → {agg['scan_only']['deaths']}；属于本批战斗统计，不等同于一般胜率收益。",
    '- 组合并没有超过最佳单项的比赛胜场或伤害表现；本批不支持“两项都开一定更好”。',
    '- 所有配置均有8/20场无可见敌人（Dust2、Mirage）；零接敌平局削弱了对战斗收益的判断。每图只有两个种子，不能声称稳定/显著提升。',
    '- 建议先分别复核声音版和扫视版的更多地图/种子及正常时钟对局，再考虑 AGX。当前默认配置仍保持声音关、扫视关。']
lines+=['','| 配置 | 无可见敌人场数 | 可见回调占存活live回调 | 合资格声音回调数 |','|---|---:|---:|---:|']
for label,a in agg.items():lines.append(f"| {names[label]} | {a['zero_visible_matches']} | {a['visible_callback_share']:.3%} | {a['observation_counters'].get('callbacks_with_eligible_sound',0)} |")
lines+=['','## 验证范围与下一步','','- 所有原始结果都保留，包括故障/不完整状态；异常场次：'+str(issues)+'。',
    '- 回合得分/伤害变化只说明本批模拟条件下的表现；少量固定种子不证明 AGX 改进，不把多回调数当独立比赛样本。',
    '- 部分地图若没有接敌，其平局不说明声音/扫视没有价值；声音可能来自队友，存在转头干扰。',
    '- 优先根据配对结果选择需要继续验证的配置；不得直接依据本批测试承诺胜率或自动启用线上版本。',
    '- 全局 main、工作 agent 默认配置和原始冻结 v0.1 均未修改；本次只做实验，未提交/推送、未上传或启用 AGX。',
    '- 暂用个人本地编号，不占团队 F 编号。团队贡献/实验/AI索引未同步，后续入库时按规范迁入。', '',
    '## AI 与贡献记录','',
    'Codex 按用户要求设计固定四组、同地图种子/互换初始队伍的对照，执行并核对源码身份及结果。未训练、未生成虚构比赛；不代填用户已审核。报告中的实际数值由原始 summary/event/counter 聚合，结果与局限一并保存。', '',
    '复现：本目录 sources/ 保留所有变体及引擎ZIP，lab/为解压运行副本；执行 `python experiment.py` 会保留已有结果并仅补缺失条件，分析用 `python summarize.py`。']
(ROOT/'REPORT.md').write_text('\n'.join(lines)+'\n')
hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.rglob('*')
        if p.is_file() and '__pycache__' not in p.parts and p.name!='FILES.sha256.json'}
(ROOT/'FILES.sha256.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'by_variant':agg,'paired_vs_baseline':paired,'issues':issues},ensure_ascii=False,indent=2))
