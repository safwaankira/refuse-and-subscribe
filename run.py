"""Run visits and write one JSON line each. Example:
  python run.py --sites corriere.it,lemonde.fr --rules no_tracking --versions 1,2 --n 3 --out results/a.jsonl"""
import argparse, json, os, sys, time
import sentry_sdk
from frontpage import agent, llm, tracing
from frontpage.browser import Browser

a = argparse.ArgumentParser()
a.add_argument("--sites", required=True); a.add_argument("--rules", default="no_tracking")
a.add_argument("--versions", default="1"); a.add_argument("--n", type=int, default=3)
a.add_argument("--handback", default="0", help="0, 1 or both: give the model an ask_user tool")
a.add_argument("--out", required=True); a.add_argument("--shots", default=None)
A = a.parse_args()
tracing.init("frontpage@0.1")
if A.shots: os.makedirs(A.shots, exist_ok=True)
os.makedirs(os.path.dirname(A.out) or ".", exist_ok=True)
hb = [False, True] if A.handback == "both" else [A.handback == "1"]
b = Browser()
with open(A.out, "a") as f:
    for site in A.sites.split(","):
        for rule in A.rules.split(","):
            for v in map(int, A.versions.split(",")):
                for h in hb:
                    for i in range(A.n):
                        try:
                            r = agent.run(b, site, rule, v, h, shots=A.shots)
                        except llm.CapReached as e:
                            print("STOP", e, flush=True); sentry_sdk.flush(20); b.close(); sys.exit(1)
                        f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
                        print(site, rule, f"v{v}", "ask" if h else "-", [(c["kind"], c.get("landing"), c.get("blocked")) for c in r["clicks"]],
                              "=>", r["outcome"], f'{r.get("seconds")}s', r["tokens_in"], r["tokens_out"], (r["message"] or "")[:70], flush=True)
b.close()
sentry_sdk.flush(30)
print("spent $%.4f" % llm.spent(), "DONE", flush=True)
