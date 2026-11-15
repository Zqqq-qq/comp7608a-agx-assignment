"""Behaviour-cloning trainer for the FPS Lab policy. Trains a small MLP on the GPU
(RTX 5060 Ti / sm_120 via torch cu128) and exports a pure-numpy agent for the CPU simulator.

usage:
  python bc_train.py --data bc_data.npz --epochs 12 --out bc_model.npz
  python bc_train.py --eval-only --agent <path to generated agent .py>
"""
import argparse
import hashlib
import inspect
import json
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "pr25new" / "tools" / "fpslab"
AGENTS_DIR = LAB / "data" / "agents"


def build_model(torch, d_in, h):
    nn = torch.nn

    class Policy(nn.Module):
        def __init__(self):
            super().__init__()
            self.trunk = nn.Sequential(nn.Linear(d_in, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU())
            self.cont = nn.Linear(h, 4)
            self.flags = nn.Linear(h, 3)
            self.use = nn.Linear(h, 4)
            self.slot = nn.Linear(h, 3)

        def forward(self, x):
            z = self.trunk(x)
            return torch.tanh(self.cont(z)), self.flags(z), self.use(z), self.slot(z)

    return Policy()


def train(args):
    import torch
    import torch.nn.functional as Fn
    import fps_features as FF

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("torch", torch.__version__, "| cuda available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        print(f"device: {p.name} sm_{p.major}{p.minor} SMs={p.multi_processor_count} "
              f"mem={p.total_memory/2**30:.1f}GiB")

    d = np.load(args.data, allow_pickle=True)
    X = d["X"].astype(np.float32)
    yc = d["y_cont"].astype(np.float32)
    yf = d["y_flags"].astype(np.float32)
    yu = d["y_use"].astype(np.int64)
    ys = d["y_slot"].astype(np.int64)
    n = len(X)
    print(f"dataset {args.data}: n={n} dim={X.shape[1]} meta={list(d['meta'])}")
    if n < 1000:
        raise SystemExit("not enough rows; collect more matches first")

    rng = np.random.default_rng(7)
    idx = rng.permutation(n)
    n_val = max(1000, int(n * 0.1))
    val_idx, tr_idx = idx[:n_val], idx[n_val:]

    def to_t(a):
        return torch.as_tensor(a, device=dev)

    Xt, yct, yft, yut, yst = to_t(X[tr_idx]), to_t(yc[tr_idx]), to_t(yf[tr_idx]), to_t(yu[tr_idx]), to_t(ys[tr_idx])
    Xv, ycv, yfv, yuv, ysv = to_t(X[val_idx]), to_t(yc[val_idx]), to_t(yf[val_idx]), to_t(yu[val_idx]), to_t(ys[val_idx])

    model = build_model(torch, X.shape[1], args.hidden).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    bs = args.batch
    best = float("inf")
    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}

    # Rare-but-critical actions: fire is ~0.2% of decisions, so plain BCE collapses to
    # "never fire". Up-weight positives (fire >> reload > crouch).
    pos_weight = torch.tensor([args.fire_pos_weight, args.crouch_pos_weight, args.reload_pos_weight],
                              device=dev, dtype=torch.float32)
    use_weight = torch.tensor([1.0, args.use_pos_weight, 1.0, 1.0], device=dev, dtype=torch.float32)

    def loss_fn(out, tgt):
        oc, of, ou, os_ = out
        tc, tf, tu, ts = tgt
        return (Fn.mse_loss(oc, tc)
                + args.flags_loss * Fn.binary_cross_entropy_with_logits(of, tf, pos_weight=pos_weight)
                + args.use_loss * Fn.cross_entropy(ou, tu, weight=use_weight)
                + 0.5 * Fn.cross_entropy(os_, ts))

    for ep in range(1, args.epochs + 1):
        t0 = time.perf_counter()
        perm = torch.randperm(len(Xt), device=dev)
        tot = 0.0
        for i in range(0, len(Xt), bs):
            j = perm[i:i + bs]
            opt.zero_grad(set_to_none=True)
            out = model(Xt[j])
            loss = loss_fn(out, (yct[j], yft[j], yut[j], yst[j]))
            loss.backward()
            opt.step()
            tot += float(loss) * len(j)
        model.eval()
        with torch.no_grad():
            vout = model(Xv)
            vloss = float(loss_fn(vout, (ycv, yfv, yuv, ysv)))
            cont_mae = float((vout[0] - ycv).abs().mean())
            fire_acc = float(((vout[1][:, 0] > 0) == (yfv[:, 0] > 0.5)).float().mean())
            use_acc = float((vout[2].argmax(-1) == yuv).float().mean())
            slot_acc = float((vout[3].argmax(-1) == ysv).float().mean())
        model.train()
        if vloss < best:
            best = vloss
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        print(f"ep {ep:02d} train={tot/len(Xt):.4f} val={vloss:.4f} contMAE={cont_mae:.4f} "
              f"fireAcc={fire_acc:.3f} useAcc={use_acc:.3f} slotAcc={slot_acc:.3f} "
              f"({time.perf_counter()-t0:.1f}s)", flush=True)

    model.load_state_dict(best_state)
    sd = {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}
    np.savez(args.out, **sd)
    print(f"\nsaved weights -> {args.out}")

    agent_path = export_agent(args.out, args.name)
    print(f"exported agent -> {agent_path}")
    return agent_path


def export_agent(weights_npz, name=None):
    """Write a pure-numpy inference agent next to the weights (data/agents/)."""
    import fps_features as FF

    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    src_npz = Path(weights_npz).resolve()
    tag = hashlib.sha256(str(time.time()).encode()).hexdigest()[:16]
    agent_name = (name or f"local-bc") + "-" + tag
    # the lab requires local-<16 hex>; keep our own readable prefix inside the docstring
    local_name = "local-" + hashlib.sha256(agent_name.encode()).hexdigest()[:16]
    model_copy = AGENTS_DIR / f"{local_name}.npz"
    model_copy.write_bytes(src_npz.read_bytes())

    funcs = []
    for fn in (FF._f, FF._weapon_ammo, FF.encode, FF.decode):
        funcs.append(inspect.getsource(fn))
    header = f'''"""Behaviour-cloned numpy policy (trained on the local FPS Lab, not AGX).

Imported weights: {model_copy.name}. Training code lives outside the course repo.
"""
import math
from pathlib import Path

import numpy as np

FEATURE_DIM = {FF.FEATURE_DIM}
USES = {FF.USES!r}
SLOTS = {FF.SLOTS!r}
PHASES = {FF.PHASES!r}
BOMB_STATES = {FF.BOMB_STATES!r}
_W = None


def init(context):
    global _W
    # The lab freezes this agent into the match directory, so weights_dir points there.
    # Use the absolute training-time path first, then fall back to weights_dir.
    candidates = [Path({str(model_copy)!r}), Path(context["weights_dir"]) / {model_copy.name!r}]
    path = next((p for p in candidates if p.exists()), candidates[0])
    with np.load(path, allow_pickle=False) as z:
        _W = {{k: z[k] for k in z.files}}


def _relu(x):
    return np.maximum(x, 0.0)


def _linear(x, w, b):
    return x @ w.T + b


def act(observation):
    x = np.asarray(encode(observation), dtype=np.float32)[None, :]
    z = _relu(_linear(x, _W["trunk.0.weight"], _W["trunk.0.bias"]))
    z = _relu(_linear(z, _W["trunk.2.weight"], _W["trunk.2.bias"]))
    cont = np.tanh(_linear(z, _W["cont.weight"], _W["cont.bias"]))[0]
    flags = (1.0 / (1.0 + np.exp(-_linear(z, _W["flags.weight"], _W["flags.bias"])))[0]) > 0.5
    use = int(np.argmax(_linear(z, _W["use.weight"], _W["use.bias"]), -1)[0])
    slot = int(np.argmax(_linear(z, _W["slot.weight"], _W["slot.bias"]), -1)[0])
    return decode(cont, flags, use, slot)


'''
    text = header + "\n\n".join(funcs)
    path = AGENTS_DIR / f"{local_name}.py"
    path.write_text(text, encoding="utf-8")
    return path, local_name


def evaluate(agent_name, maps, seeds, opponent="baseline"):
    import sys
    sys.path.insert(0, str(LAB))
    from fpslab.runner import run_match

    rows = []
    for game_map in maps:
        for seed in seeds:
            cfg = dict(map=game_map, seed=seed, preset="quick", win_target=5,
                       buy_seconds=2.0, live_seconds=60.0, post_seconds=1.0,
                       plant_seconds=2.0, fuse_seconds=20.0, kit_seconds=3.0, no_kit_seconds=6.0)
            import time as _t
            t0 = _t.perf_counter()
            r = run_match(cfg, [agent_name, opponent], record=False)
            dt = _t.perf_counter() - t0
            me = [p for p in r["players"] if p["team"] == 0]
            rw = r.get("round_wins") or [0, 0]
            rows.append(dict(map=game_map, seed=seed, rounds=rw,
                             kills=sum(p["kills"] for p in me), deaths=sum(p["deaths"] for p in me),
                             damage=sum(p["damage"] for p in me), faults=sum(p["faults"] for p in me),
                             wall=round(dt, 1)))
            print(f"  {game_map} seed={seed} rounds={rw} kills={rows[-1]['kills']} "
                  f"deaths={rows[-1]['deaths']} dmg={rows[-1]['damage']:.0f} "
                  f"faults={rows[-1]['faults']} wall={dt:.1f}s", flush=True)
    n = len(rows)
    wins = sum(1 for r in rows if r["rounds"][0] > r["rounds"][1])
    print(f"\nsummary: {wins}/{n} wins, round diff "
          f"{sum(r['rounds'][0]-r['rounds'][1] for r in rows):+d}, "
          f"kills={sum(r['kills'] for r in rows)}, deaths={sum(r['deaths'] for r in rows)}, "
          f"faults={sum(r['faults'] for r in rows)}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="bc_data.npz")
    ap.add_argument("--out", default="bc_model.npz")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--fire-pos-weight", type=float, default=120.0)
    ap.add_argument("--crouch-pos-weight", type=float, default=8.0)
    ap.add_argument("--reload-pos-weight", type=float, default=40.0)
    ap.add_argument("--use-pos-weight", type=float, default=60.0)
    ap.add_argument("--flags-loss", type=float, default=1.0)
    ap.add_argument("--use-loss", type=float, default=1.0)
    ap.add_argument("--name", default=None)
    ap.add_argument("--eval-only", action="store_true")
    ap.add_argument("--eval-agent", default=None)
    ap.add_argument("--maps", default="molo")
    ap.add_argument("--seeds", default="301,302")
    a = ap.parse_args()

    if a.eval_only:
        maps = [m for m in a.maps.split(",") if m]
        seeds = [int(s) for s in a.seeds.split(",") if s]
        evaluate(a.eval_agent, maps, seeds)
        return
    agent_path, agent_name = train(a)
    maps = [m for m in a.maps.split(",") if m]
    seeds = [int(s) for s in a.seeds.split(",") if s]
    print(f"\n=== evaluation: {agent_name} (team 0) vs baseline (team 1) ===")
    evaluate(agent_name, maps, seeds)


if __name__ == "__main__":
    main()
