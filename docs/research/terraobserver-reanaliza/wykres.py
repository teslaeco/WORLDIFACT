import sys,csv,io,base64
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
rows=list(csv.DictReader(io.StringIO(sys.argv[1]))) if len(sys.argv)>1 else list(csv.DictReader(sys.stdin))
fig,axes=plt.subplots(4,1,figsize=(11,7.6),sharex=True,layout='constrained')
for ax,(season,title) in zip(axes,[('DJF','Zima'),('MAM','Wiosna'),('JJA','Lato'),('SON','Jesień')]):
    s=[r for r in rows if r['season']==season and int(r['year'])<=2026]
    years=[int(r['year']) for r in s]
    n=[int(r['days_clear90']) for r in s]; detected=[int(r['days_waterflag']) for r in s]
    ax.bar(years,n,width=.8,color='#b9c6c3',label='dni z co najmniej 90% ważnego kadru')
    ax.bar(years,detected,width=.8,color='#176b80',label='w tym dni z flagą wody')
    absent=[y for y,v in zip(years,n) if not v]
    ax.scatter(absent,[0]*len(absent),marker='x',s=14,color='#a05025',label='brak dnia spełniającego próg',clip_on=False)
    ax.set_ylabel(title);ax.yaxis.set_major_locator(MaxNLocator(integer=True,nbins=4))
    ax.set_axisbelow(True);ax.grid(axis='y',alpha=.2);ax.spines[['right','top']].set_visible(False)
axes[-1].set_xlabel('Rok sezonu');axes[0].legend(loc='upper left',fontsize=8,ncol=3)
fig.suptitle('Panieńskie Bagno: dzienne obserwacje Landsat Tier 1 w kadrze 500 × 500 m',fontsize=14)
buf=io.BytesIO();fig.savefig(buf,format='png',dpi=130);print(base64.b64encode(buf.getvalue()).decode())
