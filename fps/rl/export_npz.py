"""Export a torch checkpoint to weights.npz for the numpy agent, and verify parity."""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from policy_net import PolicyNet, act_one  # noqa: E402


def export(ckpt="ppo_duel_v2.pt", out="../pkg/weights.npz"):
    sd = torch.load(HERE / ckpt, map_location="cpu", weights_only=True)
    if sd["value.weight"].shape[0] != 4:
        reps = 4 // max(1, sd["value.weight"].shape[0])
        sd["value.weight"] = sd["value.weight"].repeat(reps, 1)[:4]
        sd["value.bias"] = sd["value.bias"].repeat(reps)[:4]
    w = {
        "w0": sd["trunk.0.weight"].numpy(), "b0": sd["trunk.0.bias"].numpy(),
        "w1": sd["trunk.2.weight"].numpy(), "b1": sd["trunk.2.bias"].numpy(),
        "wc": sd["cont_mu.weight"].numpy(), "bc": sd["cont_mu.bias"].numpy(),
        "wf": sd["flag_logits.weight"].numpy(), "bf": sd["flag_logits.bias"].numpy(),
        "wu": sd["use_logits.weight"].numpy(), "bu": sd["use_logits.bias"].numpy(),
        "ws": sd["slot_logits.weight"].numpy(), "bs": sd["slot_logits.bias"].numpy(),
    }
    path = (HERE / out).resolve()
    np.savez(path, **{k: v.astype(np.float32) for k, v in w.items()})
    print("wrote", path, f"{path.stat().st_size/1024:.1f} KB")
    return sd


def parity(ckpt="ppo_duel_v2.pt"):
    """Compare the numpy forward against torch on random observations."""
    sys.path.insert(0, str((HERE / ".." / "pkg").resolve()))
    import importlib
    import agent as pkg
    importlib.reload(pkg)
    pol = PolicyNet()
    sd = torch.load(HERE / ckpt, map_location="cpu", weights_only=True)
    if sd["value.weight"].shape[0] != 4:
        sd["value.weight"] = sd["value.weight"].repeat(4, 1)[:4]
        sd["value.bias"] = sd["value.bias"].repeat(4)[:4]
    pol.load_state_dict(sd)
    net = pkg.Net(str((HERE / ".." / "pkg" / "weights.npz").resolve()))
    rng = np.random.default_rng(0)
    worst = 0.0
    for _ in range(20):
        x = rng.normal(0, 0.5, size=(65,)).astype(np.float32)
        with torch.no_grad():
            out = pol(torch.from_numpy(x)[None, :])
            mu_t = torch.tanh(out["mu"])[0].numpy()
            flag_t = (torch.sigmoid(out["flag"][0]) > 0.5).numpy()
            use_t = int(out["use"][0].argmax())
            slot_t = int(out["slot"][0].argmax())
        o = net.forward(x[None, :])
        worst = max(worst, float(np.abs(o["mu"][0] - mu_t).max()))
        assert (o["flag"][0] > 0.0).tolist() == flag_t.tolist(), "flag mismatch"
        assert int(np.argmax(o["use"][0])) == use_t and int(np.argmax(o["slot"][0])) == slot_t
    print(f"parity OK: max |mu diff| = {worst:.2e}")


if __name__ == "__main__":
    export()
    parity()
