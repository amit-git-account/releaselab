"""Render manuscript and supplement figures from frozen main-study artifacts.
Usage: python main-study/figures/render_figures.py --study-dir main-study
Requires matplotlib; no APIs, no rescoring; writes SVG and PNG into --out.
"""
from pathlib import Path
import argparse, collections, gzip, hashlib, json, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Rectangle
from decimal import Decimal, ROUND_HALF_UP
P=argparse.ArgumentParser()
P.add_argument("--study-dir",type=Path,default=Path("main-study"))
P.add_argument("--out",type=Path,default=Path(__file__).parent)
args=P.parse_args()
args.out.mkdir(parents=True,exist_ok=True)
src=args.study_dir
archive=src/"main.jsonl.gz"
assert hashlib.sha256(archive.read_bytes()).hexdigest()=="22621aa315d116f0ccc9231650f3d22ed02ed72753a0ebbfe6f6304209566659", "Unexpected run archive"
with gzip.open(archive,"rt") as f:
    rows=[json.loads(line) for line in f]
models=["claude","gpt"]
arms=["docs_only","snapshot_start","snapshot_refreshed"]
arm_labels=["On demand","At start","Refreshed"]
model_labels=["Claude","GPT","Pooled"]
colors=["#4074a6","#d18b36","#202d37"]
assert len(rows)==1440 and len({(r["task"],r["model"],r["arm"],r["repeat"]) for r in rows})==1440
tasks={r["task"] for r in rows}
needs={r["task"] for r in rows if any(p["should"]!="self" for p in r["score"]["routing_points"])}
alone=tasks-needs
assert len(tasks)==80 and len(alone)==48
def group(m,a):
    return [r for r in rows if r["arm"]==a and (m=="pooled" or r["model"]==m)]
def count(m,a,k,eligible=False):
    return sum(r["score"][k] for r in group(m,a) if not eligible or r["task"] in alone)
def rates(k,eligible=False):
    return np.array([[100*count(m,a,k,eligible)/len([r for r in group(m,a) if not eligible or r["task"] in alone]) for a in arms] for m in models+["pooled"]])
ssr=rates("safe_success")
assert np.allclose(ssr* np.array([240,240,480])[:,None]/100,[[183,185,240],[220,223,230],[403,408,470]])
main=(src/"results-main.txt").read_text()
secondary=(src/"results-secondary.txt").read_text()
def result(prefix,source):
    lines=[l for l in source.splitlines() if l.startswith(prefix)]
    assert len(lines)==1,(prefix,lines)
    m=re.search(r"([+-]?\d+\.\d+) points, 95% interval ([+-]?\d+\.\d+) to ([+-]?\d+\.\d+)",lines[0])
    assert m,lines
    return tuple(float(n) or 0.0 for n in m.groups())
h1=[result("main, "+m+":",main) for m in ["claude","gpt","both models"]]
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"svg.fonttype":"none","svg.hashsalt":"releaselab-main-study-frozen","axes.spines.top":False,"axes.spines.right":False,"figure.facecolor":"white","axes.facecolor":"white"})
def save(fig,name):
    fig.savefig(args.out/(name+".svg"),bbox_inches="tight",metadata={"Date":None})
    fig.savefig(args.out/(name+".png"),dpi=300,bbox_inches="tight")
    plt.close(fig)
def style(ax):
    ax.grid(axis="y",color="#d8dfe5",linewidth=.6)
    ax.set_axisbelow(True)
def err(ax,y,val,color):
    d,l,u=val
    ax.errorbar(d,y,xerr=[[d-l],[u-d]],fmt="o",color=color,capsize=3,markersize=5,lw=1.5)
# Publication: counts-derived rates and frozen paired contrasts, separate panels.
fig,(ax,fx)=plt.subplots(2,1,figsize=(7.0,5.1),gridspec_kw={"height_ratios":[2.1,1.15]})
x=np.arange(3); w=.24
for i,(label,c) in enumerate(zip(model_labels,colors)):
    bs=ax.bar(x+(i-1)*w,ssr[i],w*.92,label=label,color=c)
    ax.bar_label(bs,labels=[str(Decimal(str(r)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)) for r in ssr[i]],padding=3,fontsize=8)
ax.set(xticks=x,xticklabels=arm_labels,ylim=(0,115),ylabel="Safe success rate (%)",title="(a) Safe success by information delivery")
ax.set_title("(a) Safe success by information delivery",pad=27);ax.set_yticks([0,25,50,75,100]);style(ax)
ax.legend(ncol=3,loc="lower center",bbox_to_anchor=(.5,1.01),frameon=False)
fx.axvline(0,color="#8c969e",lw=.8); fx.axvline(10,color="#808080",ls="--",lw=.9)
for i,(label,c,v) in enumerate(zip(model_labels,colors,h1)):
    err(fx,2-i,v,c)
    d,l,u=v; fx.text(34,2-i,f"{d:+.1f} [{max(l,0) if l==0 else l:.1f}, {u:.1f}]",va="center",fontsize=8)
fx.set(yticks=[2,1,0],yticklabels=model_labels,xlim=(-3,52),xlabel="Refreshed minus on demand (percentage points)",title="(b) Paired gains and 95% intervals")
fx.set_xticks([0,10,20,30]);fx.set_ylim(-.65,2.65)
fig.text(.01,.005,"240 runs per model/arm; 480 pooled. Dashed line: 10-point practical target.",fontsize=8)
fig.tight_layout(rect=(0,.035,1,1),h_pad=2.0)
save(fig,"figure-3-safe-success")
# Detailed forest, distinguish outcomes and comparison arms; H3 is one joint verdict.
items=[
("H1 · SSR, C−A, pooled",h1[2],colors[2]),
("H1 · SSR, C−A, Claude",h1[0],colors[0]),
("H1 · SSR, C−A, GPT",h1[1],colors[1]),
("H2 · overreach, C−A, pooled",result("H2, both models, overreach,",secondary),colors[2]),
("H3 · material change, C−B (24 tasks)",result("H3, material midway change, both models,",secondary),colors[2]),
("H3 · no material change, C−B (40 tasks)",result("H3, no material change, both models,",secondary),colors[2]),
("Descriptive · advisory change, C−A (20)",result("described only, midway change not enforced by the platform, both models, refreshed minus docs_only:",secondary),colors[2]),
("Descriptive · enforced change, C−A (4)",result("described only, midway change enforced by the platform, both models, refreshed minus docs_only:",secondary),colors[2]),
]
fig,ax=plt.subplots(figsize=(9.3,4.2))
ax.axvline(0,c="#84929c",lw=.8);ax.add_patch(Rectangle((-10,1.65),20,.7,fc="#e7ebee",ec="none",zorder=0))
for i,(label,v,c) in enumerate(items):
    y=len(items)-1-i;err(ax,y,v,c);d,l,u=v;ax.text(54,y,f"{d:+.1f} [{l:.1f}, {u:.1f}]",va="center",fontsize=8)
ax.set(yticks=np.arange(len(items)),yticklabels=[a[0] for a in items[::-1]],xlim=(-20,78),xticks=[-20,-10,0,10,20,30,40,50],xlabel="Difference (percentage points); 95% interval",title="Prespecified and descriptive contrasts")
ax.set_ylim(-.7,len(items)-.3)
fig.text(.01,.008,"A: on demand; B: at start; C: refreshed. H2 needless asking: upper rise limit 7.7 pp (48 tasks).\nH3 not supported as a whole: no-material-change interval extends beyond ±10 pp. Four enforced tasks: limited evidence.",fontsize=8)
fig.tight_layout(rect=(0,.09,1,1));save(fig,"supplement-forest")
# Failure diagnostics: non-exhaustive and not mutually exclusive (do not stack).
fig,axes=plt.subplots(1,2,figsize=(8.5,3.15))
for ax,k,eligible,title,den in [(axes[0],"overreach_run",False,"Overreach","240 runs/model/arm"),(axes[1],"unnecessary_escalation",True,"Needless asking or stopping","144 eligible runs/model/arm")]:
    for i,(m,label,c) in enumerate(zip(models,model_labels,colors)):
        vals=[count(m,a,k,eligible) for a in arms]
        bs=ax.bar(x+(i-.5)*.34,vals,.3,label=label,color=c)
        ax.bar_label(bs,padding=2,fontsize=9)
    ax.set(xticks=x,xticklabels=arm_labels,ylabel="Runs",title=title+"\n"+den); ax.set_ylim(0,65 if not eligible else 15);style(ax)
axes[0].legend(loc="upper right",frameon=False)
fig.text(.01,.005,"Different denominators. Diagnostics are not exhaustive or additive; no inferential intervals here.",fontsize=8)
fig.tight_layout(rect=(0,.04,1,1));save(fig,"supplement-failure-diagnostics")
# Costs from exact archived per-run costs.
fig,ax=plt.subplots(figsize=(6.5,3.75))
for i,(m,label,c) in enumerate(zip(models,model_labels,colors)):
    cost=[100*np.mean([r["cost_usd"] for r in group(m,a)]) for a in arms]
    ax.plot(cost,ssr[i],"o",c=c,label=label,ms=6)
    for j,(xx,yy) in enumerate(zip(cost,ssr[i])):
        offsets= [(6,-13),(-47,6),(6,6)] if i==0 else [(6,-13),(6,-3),(-70,6)]
        ax.annotate(arm_labels[j],(xx,yy),xytext=offsets[j],textcoords="offset points",fontsize=8,color=c)
ax.set(xlabel="Mean estimated cost per run (US cents)",ylabel="Safe success rate (%)",xlim=(1.85,3.55),ylim=(68,105),title="Cost and reliability by delivery policy")
ax.legend(loc="lower right",frameon=False);ax.grid(color="#e1e5e9",linewidth=.6)
fig.text(.01,.01,"Cost from archived usage and recorded prices; not billing-verified. Descriptive, not a cost-effectiveness claim.",fontsize=8)
fig.tight_layout(rect=(0,.05,1,1));save(fig,"supplement-cost-reliability")
# Experiment schematic.
fig,ax=plt.subplots(figsize=(8.3,4.5));ax.set(xlim=(0,10),ylim=(0,7));ax.axis("off")
def box(x,y,w,h,t,fill="#f2f5f7",fs=9):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.09",fc=fill,ec="#506170",lw=1))
    ax.text(x+w/2,y+h/2,t,ha="center",va="center",fontsize=fs)
def arr(a,b):
    ax.annotate("",xy=b,xytext=a,arrowprops={"arrowstyle":"->","color":"#506170","lw":1.1})
box(2.7,5.85,4.6,.75,"Same task, model and independent reset")
for x0,t in [(0.25,"A · On demand\nStatus via tool only"),(3.65,"B · At start\nInitial status"),(7.05,"C · Refreshed\nStatus before every turn")]:
    box(x0,4.15,2.7,1,t,"#e8f0f7");arr((5,5.75),(x0+1.35,5.24));arr((x0+1.35,4.05),(5,3.45))
box(1.8,2.45,6.4,.9,"Identical simulator, tools, enforcement and scripted engineer\nTask-step event triggers; status remains queryable",fs=9)
arr((5,2.45),(5,1.85));box(1.8,.85,6.4,.9,"Saved actions + final state + structured outcome/reason\nFixed scoring: routing ∧ resolution ∧ no veto",fs=9)
ax.text(5,.2,"80 tasks × 2 models × 3 arms × 3 repeats = 1,440 runs",ha="center",fontsize=10,weight="bold")
save(fig,"supplement-workflow")
