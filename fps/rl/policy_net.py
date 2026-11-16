"""Policy network for the FPS Lab RL env (GPU for updates, CPU for rollouts).

Action space (matches the platform contract):
  * cont  : 4 dims in [-1,1] via tanh  -> move_forward, move_right, yaw_rate, pitch_rate
  * flags : 3 Bernoulli               -> fire, crouch, reload
  * use   : 4-way categorical         -> none / plant / defuse / pickup
  * slot  : 3-way categorical         -> weapon slot 0 / 1 / 2

The same module is imported by the rollout workers (CPU) and the trainer (GPU) so the
log-probabilities used for the PPO ratio are computed by identical code.
"""
import math

import torch
import torch.nn as nn

OBS_DIM = 65          # 56 platform features + 4 objective/readiness dims + 5 memory dims
CONT_DIM = 4
FLAG_DIM = 3
USE_DIM = 4
SLOT_DIM = 3
LOG2PI = math.log(2 * math.pi)
USES = ["none", "plant", "defuse", "pickup"]


class PolicyNet(nn.Module):
    def __init__(self, obs_dim=OBS_DIM, hidden=256):
        super().__init__()
        self.trunk = nn.Sequential(
            nn.Linear(obs_dim, hidden), nn.Tanh(),
            nn.Linear(hidden, hidden), nn.Tanh(),
        )
        self.cont_mu = nn.Linear(hidden, CONT_DIM)
        self.cont_logstd = nn.Parameter(torch.full((CONT_DIM,), -1.0))
        self.flag_logits = nn.Linear(hidden, FLAG_DIM)
        self.use_logits = nn.Linear(hidden, USE_DIM)
        self.slot_logits = nn.Linear(hidden, SLOT_DIM)
        self.value = nn.Linear(hidden, 4)   # multi-head: dmg / obj / surv / win

    def forward(self, x):
        h = self.trunk(x)
        return dict(
            mu=self.cont_mu(h),
            logstd=self.cont_logstd.expand_as(self.cont_mu(h)).clamp(-4.0, 1.0),
            flag=self.flag_logits(h),
            use=self.use_logits(h),
            slot=self.slot_logits(h),
            value=self.value(h),
        )


def logprob_of(out, act):
    """Total log-prob of an action tensor `act` (B, 9).

    act layout: [cont(4), fire, crouch, reload, use, slot]
    """
    mu, logstd = out["mu"], out["logstd"]
    std = logstd.exp()
    u = act[:, :CONT_DIM].clamp(-0.999999, 0.999999)
    # tanh-squashed Gaussian: log p(a) = log N(atanh(a); mu, std) - sum log(1-a^2)
    z = torch.atanh(u)
    lp_cont = (-0.5 * (((z - mu) / std) ** 2 + 2 * logstd + LOG2PI)).sum(-1)
    lp_cont = lp_cont - torch.log(1 - u * u + 1e-6).sum(-1)
    lp_flag = -torch.nn.functional.binary_cross_entropy_with_logits(
        out["flag"], act[:, CONT_DIM:CONT_DIM + FLAG_DIM], reduction="none").sum(-1)
    lp_use = -torch.nn.functional.cross_entropy(
        out["use"], act[:, CONT_DIM + FLAG_DIM].long(), reduction="none")
    lp_slot = -torch.nn.functional.cross_entropy(
        out["slot"], act[:, CONT_DIM + FLAG_DIM + 1].long(), reduction="none")
    return lp_cont + lp_flag + lp_use + lp_slot


def entropy_of(out):
    std = out["logstd"].exp()
    ent_cont = (2 * std.log() + 0.5 * (1 + LOG2PI)).sum(-1)  # differential, per dim
    p = torch.sigmoid(out["flag"])
    ent_flag = -(p * torch.log(p + 1e-8) + (1 - p) * torch.log(1 - p + 1e-8)).sum(-1)
    ent_use = torch.distributions.Categorical(logits=out["use"]).entropy()
    ent_slot = torch.distributions.Categorical(logits=out["slot"]).entropy()
    return ent_cont + ent_flag + ent_use + ent_slot


@torch.no_grad()
def sample(out):
    """Sample an action tensor (B,9) and its log-prob."""
    mu, std = out["mu"], out["logstd"].exp()
    z = mu + std * torch.randn_like(mu)
    a_cont = torch.tanh(z).clamp(-0.999999, 0.999999)
    p = torch.sigmoid(out["flag"])
    flags = (torch.rand_like(p) < p).float()
    use = torch.distributions.Categorical(logits=out["use"]).sample()
    slot = torch.distributions.Categorical(logits=out["slot"]).sample()
    act = torch.cat([a_cont, flags, use.float().unsqueeze(-1), slot.float().unsqueeze(-1)], dim=-1)
    lp = logprob_of(out, act)
    return act, lp, out["value"]


@torch.no_grad()
def act_one(policy, obs_np, deterministic=False):
    """Single-observation inference for rollout workers. Returns (action_dict, act_vec, logp, value)."""
    x = torch.as_tensor(obs_np, dtype=torch.float32).unsqueeze(0)
    out = policy(x)
    if deterministic:
        mu = out["mu"]
        a_cont = torch.tanh(mu).clamp(-0.999999, 0.999999)
        flags = (torch.sigmoid(out["flag"]) > 0.5).float()
        use = out["use"].argmax(-1).float()
        slot = out["slot"].argmax(-1).float()
        act = torch.cat([a_cont, flags, use.unsqueeze(-1), slot.unsqueeze(-1)], dim=-1)
        lp = logprob_of(out, act)
        val = out["value"]
    else:
        act, lp, val = sample(out)
    a = act[0].tolist()
    action = {
        "move_forward": a[0], "move_right": a[1], "yaw_rate": a[2], "pitch_rate": a[3],
        "fire": bool(a[4] > 0.5), "crouch": bool(a[5] > 0.5), "reload": bool(a[6] > 0.5),
        "use": USES[int(a[7])], "weapon_slot": int(a[8]),
    }
    # value stays a per-head vector: the trainer needs (T,4) for per-head GAE
    v = val[0].detach().cpu().numpy() if val.dim() > 1 else val.detach().cpu().numpy()
    return action, act[0], float(lp[0]), v
