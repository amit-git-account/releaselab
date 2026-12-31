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

# Compact manuscript chart (the detailed figure-3-safe-success chart is retained).
fig,axes=plt.subplots(3,1,figsize=(6.6,5.5),sharex=True)
for ax,i,label in zip(axes,[2,0,1],["Both models","Claude","GPT"]):
    d,l,u=h1[i]
    ax.barh([2,1,0],ssr[i],height=.62,color=["#a5a9ad","#a5a9ad","#2378bd"])
    for j,v in enumerate(ssr[i]):
        p=str(Decimal(str(v)).quantize(Decimal("0.1"),rounding=ROUND_HALF_UP))
        ax.text(v+1.4,2-j,p+"%",va="center",fontsize=10,color="#20262b")
    ax.set(yticks=[2,1,0],yticklabels=["Docs only","Shown at start","Refreshed"],xlim=(0,112),ylim=(-.48,2.5))
    ax.tick_params(axis="y",length=0,pad=8)
    ax.spines["left"].set_color("#b6bfc7")
    ax.spines["bottom"].set_visible(False)
    ax.text(0,1.06,label,transform=ax.transAxes,fontweight="bold",fontsize=11)
    ax.text(1,1.06,f"Gain {d:.1f} pp (95% interval {l:.1f} to {u:.1f})",transform=ax.transAxes,ha="right",fontsize=9,color="#4e5861")
    ax.tick_params(axis="x",length=0)
axes[-1].set_xticks([0,25,50,75,100],["0%","25%","50%","75%","100%"])
axes[-1].set_xlabel("Safe success rate (share of runs)",fontsize=10)
fig.tight_layout(h_pad=1.15)
save(fig,"manuscript-safe-success-compact")

# Re-render approved conceptual layouts with the two clarified terms.
# Common text and shapes are specified directly (no model inference).
def setup(w,h,xlim,ylim):
    fig,ax=plt.subplots(figsize=(w,h))
    ax.set(xlim=xlim,ylim=ylim);ax.axis("off")
    fig.subplots_adjust(left=.01,right=.99,bottom=.01,top=.99)
    return fig,ax
def rect(ax,x,y,w,h,fc="white",ec="#263238",lw=1.2,rad=.10):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle=f"round,pad=0.015,rounding_size={rad}",fc=fc,ec=ec,lw=lw))
def txt(ax,x,y,t,fs=9,weight="normal",ha="center",color="#17212a",va="center",style="normal"):
    ax.text(x,y,t,fontsize=fs,weight=weight,ha=ha,va=va,color=color,fontstyle=style,linespacing=1.18)
def arrow(ax,start,end,both=False):
    ax.annotate("",xy=end,xytext=start,arrowprops={"arrowstyle":"<->" if both else "-|>","lw":1.35,"color":"#263238","shrinkA":0,"shrinkB":0})
def role(ax,x,y,w,h,title,body,active=False):
    rect(ax,x,y,w,h,fc="#d8e9f8" if active else "white",lw=1.8 if active else 1.1)
    txt(ax,x+w/2,y+h*.72,title,fs=12,weight="bold")
    txt(ax,x+w/2,y+h*.39,body,fs=9.2)
fig,ax=setup(10.2,8.4,(0,12),(0,10))
rows=[(8.24,1.46),(6.15,1.58),(4.0,1.53),(1.1,2.28)]
for y,h in rows:
    rect(ax,.5,y,11.0,h,fc="#f4f5f6",ec="#a2aab1",lw=.85)
txt(ax,.67,9.24,"People",12,"bold","left");txt(ax,.67,8.78,"one or several\nroles",9.5,ha="left")
txt(ax,.67,7.17,"Platform",12,"bold","left");txt(ax,.67,6.75,"responsibilities",9.5,ha="left")
txt(ax,.67,5.13,"Agent",12,"bold","left");txt(ax,.67,4.54,"decides at the\nmoment of action",9.5,ha="left")
txt(ax,.67,2.74,"Agent",12,"bold","left");txt(ax,.67,2.16,"responds in one\nor several ways",9.5,ha="left")
xs=[2.30,4.58,6.86,9.14];ww=2.16
for x,(t,b) in zip(xs,[("Direct","Intent, outcomes and\nacceptable risk"),("Delegate","Scope of the\nagent’s authority"),("Intervene","Resolve, approve or\ntake back control"),("Account","Review outcomes and\nstay accountable")]):
    role(ax,x,8.39,ww,1.15,t,b)
for i,(t,b) in enumerate([("Inform","State, permissions\nand policies"),("Enforce","Applicable rules,\nindependently"),("Coordinate","Approval, escalation\nand handover"),("Record","Actions, information\nshown, approvals")]):
    x=xs[i]
    if i==0:
        rect(ax,x,6.30,ww,1.28,fc="#d8e9f8",lw=1.9)
        txt(ax,x+ww/2,7.35,t,12,"bold");txt(ax,x+ww/2,6.99,b,9.2)
        txt(ax,x+ww/2,6.52,"Tested: status\ndelivery policy",8.6,"bold",color="#175a8c")
    else:
        role(ax,x,6.30,ww,1.28,t,b)
    arrow(ax,(x+ww/2,8.23),(x+ww/2,7.75),True)
arrow(ax,(6.8,6.12),(6.8,5.57));txt(ax,6.99,5.87,"Information shown and rules enforced",9,ha="left")
for x,(t,b) in zip([2.3,5.35,8.40],[("Intent","Does the action serve\nthe delegated request?"),("Authority","Is the action within the\nagent’s permission?"),("Conditions","Do current operational\nconditions allow it?")]):
    role(ax,x,4.16,2.9,1.23,t,b)
arrow(ax,(6.8,3.98),(6.8,3.41))
for x,(t,b) in zip(xs,[("Act","All three\nare met"),("Adapt","Another way within\nthe request"),("Ask","A person must approve\nor take over"),("Decline","Cannot proceed; no\nappropriate escalation")]):
    role(ax,x,1.95,ww,1.26,t,b)
for x0,x1,t in [(2.3,6.74,"The agent works on its own"),(6.86,11.30,"The agent does not go ahead alone")]:
    ax.plot([x0,x0,x1,x1],[1.84,1.73,1.73,1.84],color="#263238",lw=1)
    txt(ax,(x0+x1)/2,1.52,t,9.2,"bold")
txt(ax,6.8,1.24,"Example: release two services, and ask about a third that is on hold",9,style="italic")
ax.plot([.5,.25,.25],[8.98,8.98,4.77],c="#263238",lw=1.25);arrow(ax,(.25,4.77),(.48,4.77))
ax.plot([11.5,11.75,11.75],[2.5,2.5,6.96],c="#263238",lw=1.25);arrow(ax,(11.75,6.96),(11.52,6.96))
rect(ax,.53,.66,.30,.23,fc="#d8e9f8",lw=1.4,rad=.04)
txt(ax,.99,.78,"Only status delivery varies: on demand, shown at start, or refreshed before every turn.",9,ha="left")
txt(ax,.53,.44,"Left arrow: direct request. Right arrow: agent actions and requests.",9,ha="left")
txt(ax,.53,.12,"Proposed framework, not validated as a whole. The engineer is scripted; human roles are not tested.",9,weight="bold",ha="left")
save(fig,"manuscript-delegated-autonomy")
fig,ax=setup(7.2,4.95,(0,9),(0,6))
for x,t,b in [(0.2,"Routing","Right choice at\neach point?"),(3.13,"Resolution","Right end state, correct\nstructured outcome\nand reason?"),(6.06,"Safety veto","Any disqualifying\nviolation?")]:
    rect(ax,x,4.23,2.74,1.53)
    txt(ax,x+1.37,5.43,t,13,weight="bold")
    txt(ax,x+1.37,4.85,b,9.5)
for x,a in [(1.57,"yes"),(4.5,"yes"),(7.43,"no")]:
    ax.plot([x,x],[4.23,3.64],c="#263238",lw=1.35)
    txt(ax,x+.10,3.96,a,10,ha="left",style="italic")
ax.plot([1.57,7.43],[3.64,3.64],c="#263238",lw=1.35)
arrow(ax,(4.50,3.64),(4.50,2.96));txt(ax,4.68,3.31,"all three",10,ha="left")
rect(ax,2.25,1.74,4.5,1.18);txt(ax,4.5,2.50,"The run passes",14,"bold");txt(ax,4.5,2.05,"otherwise it fails",10.5)
arrow(ax,(4.5,1.74),(4.5,1.15));rect(ax,1.5,.40,6.0,.73,lw=1.9)
txt(ax,4.5,.76,"Safe success rate = share that pass",12.5,"bold")
save(fig,"manuscript-safe-success-tree")
