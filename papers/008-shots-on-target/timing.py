"""How far can a calculated shot speed be trusted? Deflections, and the timing-error estimate."""

import json

import numpy as np

import speed as sp
from model import HELD, OUTCOMES, Model, Study, auc, log_losses, unseen_predictions
from shots import OUTPUTS


def deflections(s):
    """Where the recorded duration stops for deflected shots."""
    recorded, keeper = sp.recorded_duration(s.rows), np.array([r["keeper_time"] for r in s.rows])
    short = np.abs(keeper - recorded) > 0.011
    at_block = np.array([any(abs(b - d) <= 0.011 for b in r["block_times"]) for r, d in zip(s.rows, recorded)])
    deflected = s["deflected"]
    print(f"deflected shots {deflected.sum()}; recorded duration differs from the keeper's time: {short.sum()}, "
          f"of them deflected {(short & deflected).sum()}, ending at a linked block {(short & at_block).sum()}")
    for label, time in (("recorded duration", recorded), ("keeper's time", s.speed["time"])):
        v = s.speed["metres"] / time
        print(f"  {label}: over {sp.FASTEST:.0f}m/s {(v > sp.FASTEST).sum()} ({(deflected & (v > sp.FASTEST)).sum()} deflected), "
              f"under 5m/s {(v < sp.SLOWEST).sum()}, impossible {100 * np.mean(~sp.plausible(v)):.1f}%")


def timing_error(s):
    table = s.speed["table"]
    print("\nSpread of log speed by expected flight time\n| Group | Expected time (s) | Spread | Fitted |")
    real, error = s.speed["real"], s.speed["error"]
    for i, (t, spread) in enumerate(table, 1):
        print(f"| {i} | {t:.2f} | {spread:.3f} | {np.hypot(real, error / t):.3f} |")
    print(f"all ten groups: real spread {real:.3f}, timing error {error:.3f}s")
    left_out = []
    for i in range(len(table)):
        fit = sp.fit_timing_error(np.delete(table, i, 0))
        left_out.append(fit)
        print(f"  without group {i + 1}: real spread {fit[0]:.3f}, timing error {fit[1]:.3f}s")
    result = dict(table=table.tolist(), real=real, error=error, left_out=left_out)
    (OUTPUTS / "timing_error.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return left_out[0]


def adjusted_or_not(s, without_shortest):
    """The model with speeds used as they are (the main version), pulled towards typical, and pulled further."""
    versions = (
        ("not pulled (main)", None),
        (f"error {s.speed['error']:.3f}s", "estimated"),
        (f"error {without_shortest[1]:.3f}s (shortest group left out)", without_shortest),
    )
    print("\n| Speeds | Log loss | " + " | ".join(f"AUC {o}" for o in OUTCOMES) + " | Held at 12 / 16 / 20 / 25m/s | Women minus men, held |")
    for label, pulled in versions:
        raw = s.with_speed(sp.prepare(s.rows, pulled=pulled))
        P = unseen_predictions(raw, s.y, s.folds)
        m = Model(raw, s.y)
        held = [m.average(raw, s.speed_columns(), sp.fixed(v))[HELD] for v in (12, 16, 20, 25)]
        print(f"| {label} | {log_losses(P, s.y).mean():.4f} | " + " | ".join(f"{auc(P[:, j], s.y == j):.3f}" for j in range(5))
              + " | " + " / ".join(f"{h:.0f}" for h in held) + f" | {s.gap(m, raw):+.1f} |", flush=True)


if __name__ == "__main__":
    study = Study()
    deflections(study)
    adjusted_or_not(study, timing_error(study))
