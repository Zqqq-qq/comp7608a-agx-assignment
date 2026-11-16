"""Behaviour-cloning pretraining with the 65-dim encoding.

Maximises log-probability of the teacher's action under the same PolicyNet that PPO
will later fine-tune, so the checkpoint transfers directly.

usage: python bc_train.py --data bc65.npz --epochs 8 --out bc65.pt
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from policy_net import PolicyNet, logprob_of   # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="bc65.npz")
    ap.add_argument("--out", default="bc65.pt")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=4096)
    ap.add_argument("--lr", type=float, default=1e-3)
    a = ap.parse_args()

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    d = np.load(HERE / a.data)
    X = torch.as_tensor(d["X"], device=dev)
    A = torch.as_tensor(d["A"], device=dev)
    n = len(X)
    print(f"data {a.data}: n={n} obs_dim={X.shape[1]} act_dim={A.shape[1]} device={dev}")

    rng = np.random.default_rng(3)
    idx = rng.permutation(n)
    n_val = max(2000, int(n * 0.05))
    val, tr = idx[:n_val], idx[n_val:]

    pol = PolicyNet(obs_dim=X.shape[1]).to(dev)
    opt = torch.optim.Adam(pol.parameters(), lr=a.lr)
    best = float("inf")
    for ep in range(1, a.epochs + 1):
        t0 = time.perf_counter()
        perm = torch.as_tensor(rng.permutation(tr), device=dev)
        tot = 0.0
        for i in range(0, len(perm), a.batch):
            b = perm[i:i + a.batch]
            out = pol(X[b])
            loss = -logprob_of(out, A[b]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pol.parameters(), 1.0)
            opt.step()
            tot += float(loss.detach()) * len(b)
        with torch.no_grad():
            vout = pol(X[val])
            vloss = float(-logprob_of(vout, A[val]).mean())
            cont_mae = float((vout["mu"].tanh() - A[val][:, :4]).abs().mean())
            fire_acc = float(((vout["flag"][:, 0] > 0) == (A[val][:, 4] > 0.5)).float().mean())
            use_acc = float((vout["use"].argmax(-1) == A[val][:, 7].long()).float().mean())
            slot_acc = float((vout["slot"].argmax(-1) == A[val][:, 8].long()).float().mean())
        print(f"ep {ep:02d} train_nll={tot/len(perm):.4f} val_nll={vloss:.4f} "
              f"contMAE={cont_mae:.4f} fireAcc={fire_acc:.3f} useAcc={use_acc:.3f} "
              f"slotAcc={slot_acc:.3f} ({time.perf_counter()-t0:.1f}s)", flush=True)
        if vloss < best:
            best = vloss
            torch.save(pol.state_dict(), HERE / a.out)
    print(f"saved {HERE / a.out} (best val_nll={best:.4f})")


if __name__ == "__main__":
    main()
