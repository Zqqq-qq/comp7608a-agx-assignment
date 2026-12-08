"""Shot -> damage pipeline for E matches (port of fpssim.arena._do_shot / _do_knife / _damage), see docs/gpu_rounds.md.

    D = Damage(rounds, shooter, grenades=None)
    D.run(out, tick)          # out = gpusim.weapons.tick(...) result of this tick; applies spread, bullets, damage, kills

Stages (one `.tolist()` sync per tick, to size the pellet arrays):
  1. rows: one per pellet of every shot (ordered by match, seat, pellet = the CPU call order);
  2. rounds_cuda.build_rays: cs2-web accuracy from the pre-kick punch / penalty (`out['ap_pitch'/'ap_yaw'/'pen']`, zoom after the
     shot like the CPU), two-disc spread with the counter-based RNG u01(seed, 1, match tick, seat*16 + pellet, 0..3);
  3. gpusim.shoot.Shooter.trace: hit volumes + wall penetration, per pellet at most 4 player hits with their penetration scale;
  4. gpusim.grenades carve_bullet (smoke carving by bullets), if a grenade module is attached;
  5. rounds_cuda.settle: sequential per match over shooter seats 0..9: combat.damage formula x penetration scale, armor, kill
     processing (Rounds' `kill_one`: drops, rewards, CT bonus), knife swings (fpssim.melee), 'fire'/'hit' counters.
Known, documented differences to the CPU (see docs/gpu_rounds.md): a shooter killed by a lower seat in the same tick does not
fire (its weapon state was already advanced by the batched weapons tick); bullets are traced against the players alive at the
start of the tick, so a later pellet of the same tick still 'sees' a player that an earlier pellet / shooter just killed.
"""
import torch


class Damage:
    def __init__(self, rounds, shooter, grenades=None):
        self.R = rounds
        self.shooter = shooter
        self.grenades = grenades
        dv = rounds.dev
        self.zero_l = torch.zeros(1, dtype=torch.long, device=dv)
        self.zero_d = torch.zeros(1, dtype=torch.float64, device=dv)
        self.arange = torch.arange(rounds.E * 10, device=dv)
        self.last = dict(rows=0, knives=0)
        self.keep = False; self.dbg = []          # test hook: keep the rays and trace results of every tick (debugging only)

    def run(self, out, tick):
        R = self.R; s = R.s; E = R.E; dv = R.dev; T = R.T
        wid = out['wid'].contiguous()                                    # [E,10] long: weapon fired this tick
        shot, kn = out['shot'], out['knife']
        npel = torch.where(shot, T['pellets'][wid.clamp(min=0)], torch.zeros_like(wid)).reshape(-1).contiguous()
        csum = npel.cumsum(0)
        tot, nk = torch.stack([csum[-1], kn.sum()]).tolist()             # the only host sync of the stage
        self.last = dict(rows=tot, knives=nk)
        evm = [out[k].contiguous().reshape(-1) for k in ('ev_reload_start', 'ev_commit', 'ev_finish', 'ev_draw')]
        row_start = (csum - npel).contiguous()
        if tot:
            row_player = torch.repeat_interleave(self.arange, npel, output_size=tot)
            org = torch.empty(tot, 3, dtype=torch.float64, device=dv); dr = torch.empty_like(org)
            env = torch.empty(tot, dtype=torch.long, device=dv); seat = torch.empty_like(env)
            wr = torch.empty(tot, dtype=torch.float64, device=dv); wp = torch.empty_like(wr); wd = torch.empty_like(wr)
            R.k.build_rays(R.tab, row_player, row_start, wid.reshape(-1), out['ap_pitch'].reshape(-1).contiguous(),
                           out['ap_yaw'].reshape(-1).contiguous(), out['pen'].reshape(-1).contiguous(), org, dr, env, seat, wr, wp, wd)
            ppos = torch.stack([s['x'], s['y'], s['z']], -1).contiguous()
            tr = self.shooter.trace(org, dr, env, seat, wr, wp, wd, ppos, s['yaw'], s['crouch'], s['alive'])
            if self.keep:
                self.dbg.append(dict(tick=tick, org=org.cpu().numpy(), dir=dr.cpu().numpy(), env=env.cpu().numpy(), shooter=seat.cpu().numpy(),
                                     **{k: v.cpu().numpy() for k, v in tr.items() if k in ('end', 'seat', 'dist', 'part', 'scale', 'nhit')}))
            if self.grenades is not None:
                p1 = org + dr * tr['end'][:, None]
                self.grenades.carve_bullet(org, p1, env, tick)
            args = (tr['seat'], tr['dist'], tr['part'], tr['scale'], tr['nhit'])
        else:
            z = torch.zeros(4, dtype=torch.long, device=dv)
            args = (z, torch.zeros(4, dtype=torch.float64, device=dv), z, torch.zeros(4, dtype=torch.float64, device=dv), self.zero_l)
        R.k.settle(R.tab, E, row_start, npel, kn.reshape(-1).contiguous(), wid.reshape(-1), *args, *evm)
