"""Writes the design workbook. Every design quantity is a live Excel formula; only the grillage load sharing,
the option dimensions and the Other Spans table are values from the script."""
import json, math
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.chart import LineChart, Reference
from psc_engine import INPUTS, VEH, WH, HTF, NSTR, GR, defaults
from code_reference import CODES

F='Calibri'; NAVY='1F3864'; thin=Side(style='thin',color='BFBFBF'); BX=Border(thin,thin,thin,thin); fill=lambda c: PatternFill('solid',fgColor=c)
ST={'Given':'DDEBF7','Code':'E2EFDA','ASSUMED':'FFF2CC','Adopted':'FCE4D6','Script':'EDEDED'}
SCRIPT=('Lee','off','B','kb','n','ts','tdia')     # inputs the stored load sharing depends on

def itp(x, X, Y):
    """clamped linear interpolation written out as a formula; X, Y numbers or cell references"""
    s=[]
    for i in range(len(X)-1):
        a,b,c,d=X[i],X[i+1],Y[i],Y[i+1]; num=all(isinstance(v,(int,float)) for v in (a,b,c,d))
        if num:
            k=(d-c)/(b-a)
            if s and abs(s[-1][2]-k)<1e-12: s[-1][1]=b
            else: s.append([a,b,k])
        else: s.append([a,b,'(%s-%s)/(%s-%s)'%(d,c,b,a)])
    f=lambda v: repr(v) if isinstance(v,float) else str(v)
    return '(%s%s)'%(f(Y[0]),''.join('+(%s)*(MIN(MAX(%s,%s),%s)-%s)'%(f(k),x,f(a),f(b),f(a)) for a,b,k in s if k!=0))

def build(P, res, others, path, extra):
    """P inputs, res list of 5 option results (engine dicts, cleaned), others [(P, best result or None, depth results)], extra script settings"""
    wb=Workbook(); wb.remove(wb.active); names=set()
    good=[q for q in res if q['ok']]; best=min(good,key=lambda q:q['cost']); ib=res.index(best)+1
    def sheet(n,title,widths,land=True,fz=None):
        w=wb.create_sheet(n); w.sheet_view.showGridLines=False
        for i,x in enumerate(widths): w.column_dimensions[CL(i+1)].width=x
        c=w.cell(1,1,title); c.font=Font(name=F,size=14,bold=True,color=NAVY); p=w.page_setup; p.orientation='landscape' if land else 'portrait'; p.paperSize=9; p.fitToWidth=1; p.fitToHeight=0
        w.sheet_properties.pageSetUpPr.fitToPage=True; w.oddFooter.center.text='&A  -  page &P of &N'; w.freeze_panes=fz; return w
    def put(w,r,c,v,fmt=None,b=False,col=None,bg=None,al='center',it=False):
        x=w.cell(r,c,v); x.font=Font(name=F,bold=b,color=col or '000000',italic=it); x.border=BX; x.alignment=Alignment(wrap_text=True,vertical='center',horizontal=al)
        if fmt: x.number_format=fmt
        if bg: x.fill=fill(bg)
        return x
    def head(w,r,vals):
        for i,v in enumerate(vals): put(w,r,i+1,v,b=True,col='FFFFFF',bg=NAVY,al='left' if i==0 else 'center')
    def sect(w,r,t): w.cell(r,1,t).font=Font(name=F,size=12,bold=True,color=NAVY)
    def note(w,r,t,nc,lines=1):
        c=w.cell(r,1,t); c.font=Font(name=F,italic=True,color='595959'); c.alignment=Alignment(wrap_text=True,vertical='top'); w.merge_cells(start_row=r,end_row=r,start_column=1,end_column=nc); w.row_dimensions[r].height=15.5*lines
    sm=sheet('Summary','PSC I-girder: section optimization',[40]+[15]*7,fz='B5')
    # ------------------------------------------------ Input
    w=sheet('Input','Inputs',[52,13,12,78,12],False,'A5'); note(w,2,'Change the blue cells only. Section dimensions and checks update at once. After changing the span, width, girder count, slab or diaphragm, run OPTIMIZE.bat again: the load sharing and the optimum come from the script.',5,2)
    r=4; head(w,r,('Item','Value','Unit','Basis','Status')); r+=1; I={}
    def inp(k,v,u,b,s):
        nonlocal r
        put(w,r,1,NM.get(k,b.split(',')[0].split('(')[0].split(';')[0].strip()) if True else k,al='left'); put(w,r,2,v,col='0000FF'); put(w,r,3,u); put(w,r,4,b,al='left'); put(w,r,5,s,bg=ST[s]); w.row_dimensions[r].height=15.5*max(1,-(-len(b)//84))
        I[k]='in_'+k; wb.defined_names['in_'+k]=DefinedName('in_'+k,attr_text="Input!$B$%d"%r); r+=1
    for g,d in INPUTS.items():
        sect(w,r,g); r+=1
        for k,(v,u,b,s) in d.items(): inp(k,P[k],u,b,s)
        r+=1
    sect(w,r,'Choices for the calculation sheets'); r+=1
    inp('sel',ib,'1 to 6','Option shown on Along Span: 1 to 5 = script options, 6 = My trial','Adopted'); inp('base',ib,'1 to 5','Option whose grillage load sharing is used for My trial (take the nearest depth)','Adopted'); r+=1
    sect(w,r,'Script settings (read by OPTIMIZE.bat)'); r+=1
    inp('spans',extra['spans'],'m','Spans for the Other Spans sheet, comma separated','Adopted'); inp('counts',extra['counts'],'nos','Girder counts tried, comma separated, or AUTO (spacing 2.0 to 3.3 m)','Adopted')
    for k,f in (('sel','1,2,3,4,5,6'),('base','1,2,3,4,5'),('basis','1,2'),('dist','1,2'),('SV','0,1'),('strict','0,1'),('tgon','0,1'),('dson','0,1')):
        dv=DataValidation(type='list',formula1='"%s"'%f,allow_blank=False); w.add_data_validation(dv); dv.add(wb.defined_names['in_'+k].attr_text.split('!')[1].replace('$',''))
    n_=I  # names
    # ------------------------------------------------ Live load: 6 stations
    ll=sheet('Live Load','Live load on one simple span, impact included (IRC:6-2017 cl. 204 and 208)',[30,10,8,10,10]+[11]*12,fz='F6')
    ST6=['F','H','J','L','N','P']; L='(in_Lee-2*in_off)'
    put(ll,3,1,'Effective span, m',al='left'); put(ll,3,4,'='+L,'0.00'); Lc='$D$3'
    put(ll,4,1,'Distance of section from bearing, m',al='left',b=True); xB='(in_Ls-in_proj+in_Lt)'
    for i,c in enumerate(ST6):
        ll.merge_cells('%s4:%s4'%(c,CL(6+2*i+1))); put(ll,4,6+2*i,'=0' if i==0 else '=%s+%d/4*(%s/2-%s)'%(xB,i-1,Lc,xB),'0.000',b=True); put(ll,5,6+2*i,'M kNm',b=True,bg='D9E1F2'); put(ll,5,7+2*i,'V kN',b=True,bg='D9E1F2')
    rows={}; r=16; blocks={}
    for v,nm in (('A','Class A, two trains'),('RW','Class 70R wheeled, two'),('SV','Special Vehicle 385 t')):
        Pv,Sp=VEH[v]; pos=[0]
        for q in Sp: pos.append(round(pos[-1]+q,4))
        blocks[v]=[]
        for d,ps in (('forward',pos),('reverse',[round(pos[-1]-q,4) for q in pos])):
            sect(ll,r,'%s, %s: each axle in turn at the section'%(nm,d)); r+=1; head(ll,r,('Vehicle','Direction','Axle','Load kN','Position m')+('M','V')*6); r+=1; a=r; z=r+len(ps)-1
            for i,(p,q) in enumerate(zip(Pv,ps)):
                for j,x in enumerate((nm,d,i+1,p,q)): put(ll,r,j+1,x,al='left' if j==0 else 'center')
                for k in range(6):
                    X=ST6[k]+'$4'; s='(%s+$E$%d:$E$%d-$E%d)'%(X,a,z,r); on='$D$%d:$D$%d*(%s>=-0.000000001)*(%s<=%s+0.000000001)'%(a,z,s,s,Lc)
                    put(ll,r,6+2*k,'=SUMPRODUCT(%s*((%s<%s)*%s*(%s-%s)+(%s>=%s)*%s*(%s-%s)))/%s'%(on,s,X,s,Lc,X,s,X,X,Lc,s,Lc),'0.0')
                    put(ll,r,7+2*k,'=SUMPRODUCT(%s*(%s*(%s>=%s-0.000000001)-%s))/%s'%(on,Lc,s,X,s,Lc),'0.0')
                r+=1
            blocks[v].append((a,z)); r+=1
    imp={'A':'4.5/(6+MIN(%s,45))'%Lc,'RW':'IF(%s<=12,0.25,4.5/(6+MIN(%s,45)))'%(Lc,Lc),'RT':'IF(%s>40,4.5/(6+MIN(%s,45)),IF(%s>=9,0.1,IF(%s<=5,0.25,0.25-0.15*(%s-5)/4)))'%((Lc,)*5),'SV':'0'}
    put(ll,6,1,'Largest value with impact',b=True,al='left'); put(ll,6,4,'Impact',b=True)
    for rr,(v,nm) in enumerate((('A','Class A, two trains 20 m apart'),('RW','Class 70R wheeled, two 30 m apart'),('RT','Class 70R tracked (700 kN on 4.57 m)'),('SV','Special Vehicle')),7):
        put(ll,rr,1,nm,al='left'); put(ll,rr,4,'='+imp[v],'0.000'); rows[v]=rr
        for k in range(6):
            X=ST6[k]+'$4'
            for h in (0,1):
                c=CL(6+2*k+h)
                if v=='RT': f=('700*%s*(%s-%s)/%s*(1-4.57/(2*%s))'%(X,Lc,X,Lc,Lc)) if h==0 else '700*(%s-MIN(%s,%s-4.57)-4.57/2)/%s'%(Lc,X,Lc,Lc)
                else: f='MAX(0,%s)'%','.join('%s%d:%s%d'%(c,a,c,z) for a,z in blocks[v])
                put(ll,rr,6+2*k+h,'=(1+$D%d)*%s'%(rr,f),'0.0')
    put(ll,11,1,'70R, larger of wheeled and tracked',al='left',b=True)
    for k in range(12): c=CL(6+k); put(ll,11,6+k,'=MAX(%s8,%s9)'%(c,c),'0.0',b=True)
    def LLr(st,v,h): return "'Live Load'!%s$%d"%(CL(6+2*st+h) if isinstance(st,int) else st,{'A':7,'R':11,'SV':10}[v])
    # ------------------------------------------------ Load sharing
    lk=list(res[0]['DF'][0]) if res[0]['ok'] else list(best['DF'][0]); nk=len(lk)
    ls=sheet('Load Sharing','Load sharing between girders',[34,9]+[9]*(3+6*7),fz='C8')
    note(ls,2,'Grey values: deck grillage solved by the script for each option (girders, slab strips, diaphragms), vehicles slid across the carriageway in 7 steps with IRC:6 clearances. R, A, SV = part of one 70R, Class A or Special Vehicle taken by the worst girder. Near the bearing, shear is not less than the lever rule. Courbon values are for comparison and are used when in_dist = 2.',20,3)
    sig='=IF(AND(%s),"OK","RE-RUN SCRIPT")'%','.join('ABS(in_%s-%r)<0.000001'%(k,P[k]) for k in SCRIPT); put(ls,4,1,'Do these values belong to the present Input?',al='left',b=True); put(ls,4,2,sig,b=True); ls.merge_cells('B4:D4')
    put(ls,7,1,'Arrangement | girder',b=True,bg='D9E1F2',al='left'); put(ls,7,2,'Lane reduction',b=True,bg='D9E1F2')
    hd=['Courbon']+['Option %d'%i for i in range(1,6)]+['My trial','Selected']; LB={}
    for b,t in enumerate(hd):
        c0=3 if b==0 else 6+6*(b-1); nc=3 if b==0 else 6; ls.merge_cells(start_row=6,end_row=6,start_column=c0,end_column=c0+nc-1); put(ls,6,c0,t,b=True,col='FFFFFF',bg=NAVY); LB[b]=c0
        for j,q in enumerate(('M: 70R','M: A','M: SV','V: 70R','V: A','V: SV')[:nc]): put(ls,7,c0+j,q,b=True,bg='D9E1F2')
    a0,a1=8,7+nk
    for i,k in enumerate(lk):
        rr=8+i; nm,ty=k.split('|') if isinstance(k,str) else k; put(ls,rr,1,'%s | %s girder'%(nm,ty),al='left'); put(ls,rr,2,(best['DF'][0])[k]['red'],'0.00',bg=ST['Script'])
        for j in range(3): put(ls,rr,3+j,best['DF'][0][k]['c'][j],'0.000',bg=ST['Script'])
        for o in range(1,8):
            for j in range(6):
                c=LB[o]+j
                if o<=5: q=(res[o-1] if res[o-1]['ok'] else best)['DF'][0][k]; v=(tuple(q['m'])+tuple(q['v']))[j]
                elif o==6: v='=CHOOSE(in_base,%s)'%','.join('%s%d'%(CL(LB[t]+j),rr) for t in range(1,6))
                else: v='=CHOOSE(in_sel,%s)'%','.join('%s%d'%(CL(LB[t]+j),rr) for t in range(1,7))
                put(ls,rr,c,v,'0.000',bg=ST['Script'] if o<=5 else None)
    rb=a1+2; put(ls,rb,1,'Barrier load: midspan moment on the worst girder / (load of one barrier x L^2/8)',al='left'); ls.row_dimensions[rb].height=31
    for o in range(1,8):
        c=LB[o]; v=(res[o-1] if res[o-1]['ok'] else best)['DF'][1] if False else (res[o-1] if o<=5 and res[o-1]['ok'] else best)['DF'][1]
        put(ls,rb,c,v if o<=5 else '=CHOOSE(in_base,%s)'%','.join('%s%d'%(CL(LB[t]),rb) for t in range(1,6)) if o==6 else '=CHOOSE(in_sel,%s)'%','.join('%s%d'%(CL(LB[t]),rb) for t in range(1,7)),'0.000',bg=ST['Script'] if o<=5 else None)
    def share(o,hv,v): return "'Load Sharing'!$%s$%d:$%s$%d"%((CL(LB[o]+3*hv+'R A SV'.split().index(v)),a0)*1+(CL(LB[o]+3*hv+'R A SV'.split().index(v)),a1))
    def crb(v): c=CL(3+'R A SV'.split().index(v)); return "'Load Sharing'!$%s$%d:$%s$%d"%(c,a0,c,a1)
    red="'Load Sharing'!$B$%d:$B$%d"%(a0,a1)
    # ------------------------------------------------ Sections (x-independent)
    OC='DEFGHIJ'; ON=['Option %d'%i for i in range(1,6)]+['My trial','Selected']
    se=sheet('Sections','Section, materials, loads and cables of each option',[56,9,34]+[13]*7,fz='D4'); head(se,3,('Quantity','Unit','Basis')+tuple(ON)); K={}; r=4
    class Row: pass
    def srow(key,label,unit,ref,fn,fmt='0.000',blue=False):
        nonlocal r
        put(se,r,1,label,al='left'); put(se,r,2,unit); put(se,r,3,ref,al='left'); K[key]=r
        for i,c in enumerate(OC):
            v=fn(i,c) if callable(fn) else '='+T(fn,c); put(se,r,4+i,v,fmt,col='0000FF' if blue and i<6 else None,bg='FFF2CC' if blue and i==5 else None)
        r+=1
    import re
    def T(f,c): return re.sub(r'\{(\w+)\}',lambda m: '%s%d'%(c,K[m[1]]) if m[1] in K else (_ for _ in ()).throw(KeyError(m[1])),f)
    def ssec(t):
        nonlocal r
        r+=1; sect(se,r,t); r+=1
    sect(se,r,'Dimensions and cables (My trial: change the yellow cells)'); r+=1
    for k,lb,u,g in (('D','Precast girder depth','m',None),('bt','Top flange width','m',None),('bb','Bottom bulb width','m',None),('tb','Bottom bulb thickness','m',None),('bw','Web thickness','m',None),('tf','Top flange thickness','m',None),('fck','Girder concrete grade','MPa',None),('n1','Cables stressed at stage 1','nos',1),('n2','Cables stressed after deck casting','nos',1),('ns','Strands in each cable','nos',1)):
        def fn(i,c,k=k,g=g):
            if i==6: return '=CHOOSE(in_sel,%s)'%','.join('%s%d'%(q,r) for q in 'DEFGHI')
            q=res[i] if i<5 and res[i]['ok'] else best; v=(q['cab'] if g else q['s'])[k]
            return res[i]['D'] if k=='D' and i<5 else v
        srow(k,lb,u,'Script' if k!='fck' else 'Script, from the grades tried',fn,'0' if g or k=='fck' else '0.000',True)
    srow('hb','Bottom haunch height','m','about 45 degrees','MAX(0.15,ROUNDUP(ROUND(({bb}-{bw})/2/0.05,6),0)*0.05)')
    srow('L','Effective span','m','',lambda i,c:'='+L); srow('ratio','Span / depth','','Set range on Input','IF(in_basis=1,{L},in_Lee)/{D}','0.00')
    ssec('Girder section properties: trapezoids from the soffit upwards'); srow('bwe','Web thickness in the end block','m','smaller of bulb and flange','MIN({bb},{bt})')
    for p,bw,t in (('m','{bw}','midspan section'),('e','{bwe}','end block')):
        parts=[('{bb}','{bb}','{tb}','bulb'),('{bb}',bw,'{hb}','bottom haunch'),(bw,bw,'({D}-{tb}-{hb}-%g-{tf})'%HTF,'web'),(bw,'{bt}','%g'%HTF,'top haunch'),('{bt}','{bt}','{tf}','top flange')]; y0='0'
        for i,(b1,b2,h,nm) in enumerate(parts):
            srow('a%s%d'%(p,i),'%s: area of %s'%(t,nm),'m2','','(%s+%s)/2*%s'%(b1,b2,h),'0.0000'); srow('y%s%d'%(p,i),'%s: centroid of %s above soffit'%(t,nm),'m','','%s+%s*(%s+2*%s)/(3*(%s+%s))'%(y0,h,b1,b2,b1,b2),'0.0000')
            srow('i%s%d'%(p,i),'%s: own inertia of %s'%(t,nm),'m4','','%s^3*(%s^2+4*%s*%s+%s^2)/(36*(%s+%s))'%(h,b1,b1,b2,b2,b1,b2),'0.000000'); y0+='+'+h
        srow('A'+p,t+': area A','m2','','+'.join('{a%s%d}'%(p,i) for i in range(5)),'0.0000'); srow('yb'+p,t+': centroid above soffit','m','','('+'+'.join('{a%s%d}*{y%s%d}'%(p,i,p,i) for i in range(5))+')/{A%s}'%p,'0.0000')
        srow('I'+p,t+': inertia I','m4','','+'.join('{i%s%d}+{a%s%d}*({y%s%d}-{yb%s})^2'%(p,i,p,i,p,i,p) for i in range(5)),'0.00000')
    srow('per','Exposed perimeter, midspan section','m','','{bb}+{bt}+2*({tb}+{tf}+SQRT({hb}^2+(({bb}-{bw})/2)^2)+SQRT(%g^2+(({bt}-{bw})/2)^2)+{D}-{tb}-{hb}-%g-{tf})'%(HTF,HTF))
    ssec('Materials'); sn=lambda x:x
    Es=itp('in_fcks',GR,[27,29,30,31,32,33,34,35,36,37]); ec=lambda x: itp(x,GR,[27,29,30,31,32,33,34,35,36,37])+'*1000'; fct=lambda x: itp(x,GR,[1.6,1.9,2.2,2.5,2.8,3.0,3.3,3.5,3.7,4.0])
    srow('E','E of girder at 28 days','MPa','IRC:112 Table 6.5',ec('{fck}'),'0'); srow('Es','E of slab','MPa','IRC:112 Table 6.5',lambda i,c:'='+Es+'*1000','0'); srow('m','Modular ratio slab / girder','','', '{Es}/{E}')
    for j in (1,2,3): srow('f%d'%j,'Girder strength at %s'%('stage 1 stressing','deck casting','stage 2 stressing')[j-1],'MPa','IRC:112 cl. 6.4.2.2','IF(in_t%d>=28,{fck},({fck}+10)*EXP(in_S*(1-SQRT(28/in_t%d)))-10)'%(j,j),'0.0')
    srow('E1','E at stage 1 stressing','MPa','Table 6.5 at that strength',ec('{f1}'),'0')
    for j,x in ((1,'{f1}'),(2,'{f2}'),(28,'{fck}')): srow('ft%d'%j,'Mean tensile strength fctm %s'%{1:'at stage 1',2:'at deck casting',28:'at 28 days'}[j],'MPa','IRC:112 Table 6.5',fct(x),'0.00')
    srow('h0','Notional size 2A/u','mm','','2*{Am}/{per}*1000','0')
    def creep(f,h,t): fc='(%s+10)'%f; return '(1+(1-in_RH/100)/(0.1*%s^(1/3))*IF(%s>45,(43.75/%s)^0.7,1))*IF(%s>45,(43.75/%s)^0.2,1)*18.78/SQRT(%s)/(0.1+%s^0.2)'%(h,fc,fc,fc,fc,fc,t)
    for j in (1,2,3): srow('ph%d'%j,'Creep coefficient, loaded at time %d'%j,'','IRC:112 Annexure A2.5',creep('{fck}','{h0}','in_t%d'%j))
    for nm,v in (('c25',(620,535,300)),('c50',(480,420,240)),('c75',(380,330,190))): srow(nm,'Drying shrinkage base value, M%s'%nm[1:],'1e-6','IRC:112 Table 6.8 at the humidity','0+'+itp('in_RH',[20,50,80],list(v)),'0')
    shr=lambda f,h: '('+itp(f,[30,35,45,50,60,65],[35,45,65,75,95,105])+'+'+itp(h,[100,200,300,500],[1,.85,.75,.7])+'*'+itp(f,[25,50,75],['{c25}','{c50}','{c75}'])+')*0.000001'
    srow('ecs','Girder total shrinkage strain','','IRC:112 Tables 6.6 to 6.8',shr('{fck}','{h0}'),'0.0E+00')
    srow('S','Girder spacing','m','','in_B/in_n+0*{D}'); srow('be','Effective deck width','m','IRC:112 cl. 7.6.1.2','MIN({S},{bw}+2*MIN(0.2*({S}-{bw})/2+0.1*{L},0.2*{L},({S}-{bw})/2))')
    ssec('Composite section, slab transformed to girder concrete')
    for p,t in (('m','midspan'),('e','end block')):
        srow('Ac'+p,t+': area','m2','','{A%s}+{be}*in_ts*{m}'%p,'0.0000'); srow('yc'+p,t+': centroid above soffit','m','','({A%s}*{yb%s}+{be}*in_ts*{m}*({D}+in_ts/2))/{Ac%s}'%(p,p,p),'0.0000')
        srow('Ic'+p,t+': inertia','m4','','{I%s}+{A%s}*({yc%s}-{yb%s})^2+{be}*{m}*in_ts^3/12+{be}*in_ts*{m}*({D}+in_ts/2-{yc%s})^2'%(p,p,p,p,p),'0.00000')
    ssec('Permanent loads on one girder'); srow('trib','Deck width carried','m','','MAX({S},{S}/2+(in_B-(in_n-1)*{S})/2)'); srow('wsw','Girder self weight','kN/m','IRC:6 cl. 203','{Am}*in_gc','0.00'); srow('wsl','Deck slab','kN/m','','in_ts*{trib}*in_gc','0.00')
    def cbf(i,c): return "=IF(in_dist=1,MAX('Load Sharing'!%s%d,2/in_n),2/in_n)*0.295625*in_gc"%(CL(LB[i+1]),rb)
    srow('wcb','Crash barriers, both sides','kN/m','IRC:5-2015 Fig. 2 area 0.2956 m2 x weight',cbf,'0.00'); srow('wwc','Wearing coat','kN/m','','in_twc*in_gwc*{trib}','0.00'); srow('We','End block extra weight','kN/m','','({Ae}-{Am})*in_gc','0.00')
    srow('Mx','Midspan moment from the end block extra weight','kNm','','{We}*(in_Ls*(in_Ls/2-in_proj)+in_Lt/2*(in_Ls-in_proj+in_Lt/3))','0.0'); srow('Pd','Midspan diaphragm','kN','','in_tdia*({D}-0.2)*({S}-{bw})*in_gc','0.0')
    ssec('Cable positions'); srow('nc','Number of cables','nos','','{n1}+{n2}','0')
    for k_,l_,a_ in (('dph','Sheath outer diameter','phi'),('dsa','Anchor spacing','sa'),('dea','Anchor centre to side face','ea'),('dez','Anchor centre to soffit or top','ez')): srow(k_,l_,'m','Input; other value above 12 strands','IF({ns}<=12,in_%s,in_%s2)'%(a_,a_))
    wd=lambda y: itp(y,['0','{tb}','({tb}+{hb})','({D}-{tf}-%g)'%HTF,'({D}-{tf})','{D}'],['{bb}','{bb}','{bw}','{bw}','{bt}','{bt}'])
    NR=8
    for j in range(NR):
        yj='(in_cov+{dph}/2+%d*{dph})'%(2*j)
        srow('k%d'%j,'Midspan row %d: cables that fit'%(j+1),'nos','clear gap = sheath diameter','IF(OR({0}>0.6*{{D}},MIN({1},{2})<2*in_cov+{{dph}}-0.000000001),0,INT((MIN({1},{2})-2*in_cov-{{dph}})/(2*{{dph}})+0.000000001)+1)'.format(yj,wd('MAX(%s-{dph}/2,0)'%yj),wd('(%s+{dph}/2)'%yj)),'0')
        srow('q%d'%j,'Midspan rows 1 to %d: cables placed'%(j+1),'nos','','MIN({nc},%s+{k%d})'%('{q%d}'%(j-1) if j else '0',j),'0')
    y=lambda j:'(in_cov+{dph}/2+%d*{dph})'%(2*j); s1='+'.join('%s*(MIN({n1},{q%d})-%s)'%(y(j),j,'MIN({n1},{q%d})'%(j-1) if j else '0') for j in range(NR)); sa='+'.join('%s*({q%d}-%s)'%(y(j),j,'{q%d}'%(j-1) if j else '0') for j in range(NR))
    srow('ym1','Stage 1 cables: height at midspan','m','','('+s1+')/{n1}','0.0000'); srow('ym2','Stage 2 cables: height at midspan','m','','IF({n2}=0,0,(%s-{ym1}*{n1})/{n2})'%sa,'0.0000')
    srow('np','Anchor levels with two anchors side by side','nos','only when the depth is used up','MAX(0,{nc}-INT(({D}-2*{dez})/{dsa}+0.000000001)-1)','0'); srow('rw','Anchor levels','nos','','{nc}-{np}','0'); srow('sp','Vertical anchor spacing','m','','IF({rw}>1,MIN(({D}-2*{dez})/({rw}-1),0.45),0)')
    srow('y0','Lowest anchor above soffit','m','group centred on the end block centroid where possible','IF({np}>0,{dez},MIN(MAX({ybe},{dez}+{sp}*({rw}-1)/2),{D}-{dez}-{sp}*({rw}-1)/2)-{sp}*({rw}-1)/2)','0.0000')
    tt=lambda k:'IF(%s<=2*{np},INT(%s/2)*(INT(%s/2)-1)+(%s-2*INT(%s/2))*INT(%s/2),{np}*({np}-1)+(%s-2*{np})*(%s-1)/2)'%((k,)*8)
    srow('ye1','Stage 1 cables: height at the end','m','','{y0}+{sp}*%s/{n1}'%tt('{n1}'),'0.0000'); srow('ye2','Stage 2 cables: height at the end','m','','IF({n2}=0,0,{y0}+{sp}*(%s-%s)/{n2})'%(tt('{nc}'),tt('{n1}')),'0.0000')
    ssec('Cable force constants'); srow('Ap','Area of one cable','m2','','{ns}*in_a1*0.000001','0.000000'); srow('Pj','Jacking force, one cable','kN','','in_jack*in_fpk*{Ap}*1000','0.0'); srow('lc','Half length of cable','m','','({L}+2*in_proj)/2')
    for j in (1,2):
        srow('df%d'%j,'Stage %d: friction exponent per m2 (curvature)'%j,'','IRC:112 cl. 7.9.3.2','in_mu*2*({ye%d}-{ym%d})/{lc}^2'%(j,j),'0.000000'); srow('sl%d'%j,'Stage %d: mean friction slope'%j,'kN/m','','{Pj}*(1-EXP(-({df%d}+in_kw)*{lc}))/{lc}'%j)
        srow('ls%d'%j,'Stage %d: length affected by draw-in'%j,'m','IRC:112 cl. 7.9.3','SQRT(in_slip*in_Ep*1000*{Ap}/{sl%d})'%j,'0.00'); srow('dd%d'%j,'Stage %d: further drop at midspan'%j,'kN','only if draw-in reaches midspan','IF({ls%d}>{lc},(in_slip*in_Ep*1000*{Ap}-{sl%d}*{lc}^2)/{lc},0)'%(j,j),'0.0')
    srow('pm','Largest force after draw-in, one cable','kN','larger of the two stages','MAX({Pj}-{sl1}*MIN({ls1},{lc})-{dd1},IF({n2}=0,0,{Pj}-{sl2}*MIN({ls2},{lc})-{dd2}))','0.0')
    ssec('Slab / girder differential shrinkage'); srow('hs','Slab notional size','mm','drying from both faces',lambda i,c:'=1000*in_ts','0'); srow('ess','Slab shrinkage strain','','IRC:112 Tables 6.6 to 6.8',shr('in_fcks','{hs}'),'0.0E+00')
    srow('ed','Differential strain','','girder shrinkage after deck casting deducted','MAX({ess}-{ecs}*(1-(in_t2-3)/((in_t2-3)+0.04*{h0}^1.5)),0)*in_dson','0.0E+00'); srow('psi','Slab creep coefficient','','IRC:112 Annexure A2.5',creep('in_fcks','{hs}','28'))
    srow('Fd','Force in slab, reduced for creep','kN','IRC:112 cl. 7.7.2.1','{ed}*{Es}*1000*{be}*in_ts*(1-EXP(-{psi}))/{psi}','0.0'); srow('dsb','Stress at soffit (compression +)','MPa','','({Fd}/{Acm}-{Fd}*({D}+in_ts/2-{ycm})*{ycm}/{Icm})/1000'); srow('dst','Stress at girder top (compression +)','MPa','','({Fd}/{Acm}+{Fd}*({D}+in_ts/2-{ycm})*({D}-{ycm})/{Icm})/1000')
    # ------------------------------------------------ Cable clearance
    cc=sheet('Cable Clearance','Clear gap between sheaths along the girder (IRC:112-2020 cl. 15.3.1)',[8]*9+[7]*27,fz='J6'); SK=lambda k,i:"Sections!%s$%d"%(OC[i],K[k]); NCM=10
    note(cc,2,'z = height above soffit, y = sideways from the web centre, m. Needed clear gap: one sheath diameter over the middle half of the girder, and the smaller of one diameter and 50 mm where the cables rise into the web and spread to the anchors (cl. 15.3.1.1(3)). The last line of each option is the smallest gap less the needed gap: 0 or more is OK.',36,2)
    head(cc,5,('Cable','Row','Place','In row','y mid','z mid','Level','z end','y end')+tuple('%s%d'%(q,k+1) for k in range(9) for q in 'zy')+tuple('gap %d'%(k+1) for k in range(9))); GAP={}
    for i in range(7):
        r0=6+i*14; put(cc,r0,1,ON[i],b=True,bg='D9E1F2'); cc.merge_cells(start_row=r0,end_row=r0,start_column=1,end_column=7); put(cc,r0,8,'u =',b=True); r1=r0+1; S=lambda k,i=i: SK(k,i); lc=S('lc'); uB='(%s-in_Ls-in_Lt)/%s'%(lc,lc)
        for k,u in enumerate(('0','0.25','0.5','0.7*'+uB,'0.8*'+uB,'0.9*'+uB,uB,'(%s-in_Ls)/%s'%(lc,lc),'1')): put(cc,r0,10+2*k,'='+u,'0.000')
        w_=lambda y:itp(y,['0',S('tb'),'(%s+%s)'%(S('tb'),S('hb')),'(%s-%s-%g)'%(S('D'),S('tf'),HTF),'(%s-%s)'%(S('D'),S('tf')),S('D')],[S('bb'),S('bb'),S('bw'),S('bw'),S('bt'),S('bt')])
        for c in range(NCM):
            q=r1+c; on='$A%d<=%s'%(q,S('nc')); put(cc,q,1,c+1); f=S('dph'); put(cc,q,2,'='+'+'.join('($A%d>%s)'%(q,S('q%d'%j)) for j in range(NR))+'+1','0'); row_='Sections!%s$%d:%s$%d'
            qs=['0']+[S('q%d'%j) for j in range(NR)]; put(cc,q,3,'=A%d-CHOOSE(MIN(B%d,%d),%s)'%(q,q,NR,','.join(qs[:NR])),'0'); put(cc,q,4,'=CHOOSE(MIN(B%d,%d),%s)-CHOOSE(MIN(B%d,%d),%s)'%(q,NR,','.join(qs[1:]),q,NR,','.join(qs[:NR])),'0')
            put(cc,q,5,'=IF(%s,(D%d-1-2*INT((C%d-1)/2))*%s*IF(MOD(C%d,2)=0,1,-1),0)'%(on,q,q,f,q),'0.000'); put(cc,q,6,'=IF(%s,in_cov+%s/2+2*%s*(B%d-1),0)'%(on,f,f,q),'0.000')
            put(cc,q,7,'=IF(A{0}<=2*{1},INT((A{0}-1)/2),A{0}-1-{1})'.format(q,S('np')),'0'); put(cc,q,8,'=IF(%s,%s+%s*G%d,0)'%(on,S('y0'),S('sp'),q),'0.000'); put(cc,q,9,'=IF(A{0}<=2*{1},{2}/2*IF(MOD(A{0},2)=0,1,-1),0)'.format(q,S('np'),S('dsa')),'0.000')
            for k in range(9):
                zc,yc=CL(10+2*k),CL(11+2*k); z='%s%d'%(zc,q); put(cc,q,10+2*k,'=F%d+(H%d-F%d)*%s$%d^2'%(q,q,q,zc,r0),'0.000')
                if k<7: put(cc,q,11+2*k,'=SIGN(E{0})*MIN(ABS(E{0}),MAX(0,MIN({1},{2})/2-in_cov-{3}/2))'.format(q,w_('MAX(%s-%s/2,0)'%(z,f)),w_('(%s+%s/2)'%(z,f)),f),'0.000')
                else: put(cc,q,11+2*k,'=%s%d+(I%d-%s%d)*%s'%(CL(23),q,q,CL(23),q,'in_Lt/(in_Ls+in_Lt)' if k==7 else '1'),'0.000')
                need='2*%s'%f if k<3 else '(%s+MIN(%s,0.05))'%(f,f); pr=['SQRT(({0}{1}-{0}{2})^2+({3}{1}-{3}{2})^2)'.format(zc,q,p,yc) for p in range(max(r1,q-5),q)]
                put(cc,q,28+k,'=IF(%s,MIN(%s)-%s,9)'%(on,','.join(pr),need) if pr else '=9','0.000')
        put(cc,r1+NCM,1,'Smallest',b=True,al='left'); GAP[i]="'Cable Clearance'!$AB$%d"%(r1+NCM); put(cc,r1+NCM,28,'=MIN(AB%d:AJ%d)'%(r1,r1+NCM-1),'0.0000',b=True)
    # ------------------------------------------------ Temperature
    te=sheet('Temperature','Temperature gradient stresses, 60 strips (IRC:6-2017 Fig. 16a, cl. 215.3)',[10]+[10]*28,fz='B12'); R0=12; R1=R0+NSTR-1; TG={}
    sct=lambda k,i: "Sections!%s$%d"%(OC[i],K[k])
    def g1(H,d): return itp(d,['0','MIN(0.3*%s,0.15)'%H,'(MIN(0.3*%s,0.15)+MAX(MIN(0.3*%s,0.25),0.1))'%(H,H),'(%s-MIN(0.3*%s,0.15))'%(H,H),H],[17.8,4,0,0,2.1])
    def g2(H,d): a='MIN(0.2*%s,0.25)'%H; b='MIN(0.25*%s,0.25)'%H; return itp(d,['0',a,'(%s+%s)'%(a,b),'(%s-%s-%s)'%(H,a,b),'(%s-%s)'%(H,a),H],[-10.6,-.7,0,0,-.8,-6.6])
    put(te,11,1,'Strip',b=True,bg='D9E1F2')
    for i in range(7):
        c=[CL(2+4*i+j) for j in range(4)]; te.merge_cells('%s3:%s3'%(c[0],c[3])); put(te,3,2+4*i,ON[i],b=True,col='FFFFFF',bg=NAVY); H=c[0]+'$4'; rg=lambda q:'%s$%d:%s$%d'%(q,R0,q,R1)
        put(te,4,2+4*i,'=%s+in_ts'%sct('D',i),'0.000'); put(te,4,3+4*i,'depth H, m',al='left'); put(te,5,2+4*i,'=SUM(%s)*%s/%d'%(rg(c[1]),H,NSTR),'0.0000'); put(te,5,3+4*i,'area m2',al='left')
        put(te,6,2+4*i,'=SUMPRODUCT(%s,%s)/SUM(%s)'%(rg(c[1]),rg(c[0]),rg(c[1])),'0.0000'); put(te,6,3+4*i,'centroid m',al='left')
        put(te,7,2+4*i,'=SUMPRODUCT(%s,%s,%s)*%s/%d-%s5*%s6^2'%(rg(c[1]),rg(c[0]),rg(c[0]),H,NSTR,c[0],c[0]),'0.00000'); put(te,7,3+4*i,'inertia m4',al='left')
        for h,(q,nm) in enumerate(((c[2],'rise'),(c[3],'reverse'))):
            put(te,8,2+4*i+2+h,'T '+nm,b=True); put(te,9,4+4*i+h,'=SUMPRODUCT(%s,%s)*%s/%d'%(rg(c[1]),rg(q),H,NSTR),'0.000'); put(te,10,4+4*i+h,'=SUMPRODUCT(%s,%s,%s)*%s/%d-%s9*%s6'%(rg(c[1]),rg(q),rg(c[0]),H,NSTR,q,c[0]),'0.000')
        put(te,9,2+4*i,'sum b.T.dz',al='left'); put(te,10,2+4*i,'sum b.T.y.dz',al='left')
        for j,q in enumerate(('y m','b m','T rise','T reverse')): put(te,11,2+4*i+j,q,b=True,bg='D9E1F2')
        for s in range(NSTR):
            rr=R0+s; put(te,rr,1,s+1); d='((%d-0.5)*%s/%d)'%(s+1,H,NSTR); put(te,rr,2+4*i,'=%s-%s'%(H,d),'0.000')
            D_=[sct(k,i) for k in ('tb','hb','D','tf','bb','bw','bt','be','m')]; tb,hb,D,tf,bb,bw,bt,be,mm=D_
            put(te,rr,3+4*i,'=IF(%s<in_ts,%s*%s,%s)'%(d,be,mm,itp('%s%d'%(c[0],rr),['0',tb,'(%s+%s)'%(tb,hb),'(%s-%s-%g)'%(D,tf,HTF),'(%s-%s)'%(D,tf),D],[bb,bb,bw,bw,bt,bt])),'0.000')
            put(te,rr,4+4*i,'='+g1(H,d),'0.00'); put(te,rr,5+4*i,'='+g2(H,d),'0.00')
    ssec('Temperature gradient, self-equilibrating stress (compression +)')
    for h,nm in ((0,'rise'),(1,'reverse')):
        for z,(lb,yy) in {'b':('soffit','0'),'t':('girder top','{D}'),'s':('slab top','({D}+in_ts)')}.items():
            def fn(i,c,h=h,yy=yy,z=z):
                q=CL(4+4*i+h); b=CL(2+4*i); t='Temperature!'; yv=T(yy,c); H=t+b+'4'
                g=(g1 if h==0 else g2)(H,'(%s-%s)'%(H,yv)); return '=in_tgon*%s*0.000012*(%s-(%s%s9/%s%s5+%s%s10*(%s-%s%s6)/%s%s7))%s'%(T('{E}',c),g,t,q,t,b,t,q,yv,t,b,t,b,'*'+T('{m}',c) if z=='s' else '')
            srow('t%d%s'%(h,z),'Gradient %s: stress at %s'%(nm,lb),'MPa','Temperature sheet',fn,'0.00')
    ssec('Ultimate strengths'); srow('fcd','Girder design strength','MPa','IRC:112 cl. 6.4.2.8','0.67*{fck}/1.5','0.00'); srow('fcs','Slab design strength','MPa','','0.67*in_fcks/1.5+0*{D}','0.00'); srow('fpd','Strand design stress','MPa','IRC:112 cl. 6.3.5','0.87*in_fpk/1.15+0*{D}','0.0')
    srow('TT','Total cable force at ULS','kN','','{nc}*{Ap}*{fpd}*1000','0'); srow('Cs','Slab compression capacity','kN','','{fcs}*{be}*in_ts*1000','0'); srow('Cf','Top flange compression capacity','kN','','{fcd}*{bt}*{tf}*1000','0')
    # ------------------------------------------------ calculation sheets
    def calc(name,title,cols,subt):
        """cols: list of (heading, option index 0..6, station index 0..5)"""
        ws=sheet(name,title,[58,9,34]+[13]*len(cols),fz='D5'); note(ws,2,subt,3+len(cols),2); head(ws,4,('Quantity','Unit','Basis')+tuple(c[0] for c in cols)); R={}; ro=5; chk=[]
        def TT(f,j):
            i=cols[j][1]; c=CL(4+j)
            def sub(m):
                k=m[1]
                if k in R: return '%s%d'%(c,R[k])
                if k in K: return "Sections!%s$%d"%(OC[i],K[k])
                raise KeyError(k)
            return re.sub(r'\{(\w+)\}',sub,f)
        def row(key,lb,u,ref,f,fmt='0.0',b=False):
            nonlocal ro
            put(ws,ro,1,lb,al='left',b=b); put(ws,ro,2,u); put(ws,ro,3,ref,al='left')
            for j in range(len(cols)): put(ws,ro,4+j,'='+(f(j) if callable(f) else TT(f,j)),fmt,b=b)
            R[key]=ro; ro+=1
        def sec(t):
            nonlocal ro
            if ro>5: ro+=1
            sect(ws,ro,t); ro+=1
        def check(key,lb,ref,val,lim,sense,fmt='0.00',only=None):
            """sense '<' value <= limit, '>' value >= limit"""
            nonlocal ro
            v=val if '{' in val else '{%s}'%val; q=ro
            for t,f,fm in ((lb,v,fmt),('     limit',lim,fmt)): row(key+('v' if t==lb else 'l'),t,'MPa' if fmt=='0.00' else '',ref if t==lb else '',f,fm)
            row(key,'     result','','',('IF(%s,IF({%sv}%s{%sl}%s,"OK","NOT OK"),"n/a")'%(only or 'TRUE',key,'<=' if sense=='<' else '>=',key,'+0.000000001' if sense=='<' else '-0.000000001')),'0',True); chk.append(R[key])
        sec('Section at this position'); row('x','Distance from bearing','m','',lambda j:"'Live Load'!%s$4"%ST6[cols[j][2]],'0.000'); e='{x}=0'
        for k,lb,u,fm in (('A','Girder area','m2','0.0000'),('yb','Girder centroid','m','0.0000'),('I','Girder inertia','m4','0.00000'),('Ac','Composite area','m2','0.0000'),('yc','Composite centroid','m','0.0000'),('Ic','Composite inertia','m4','0.00000')): K.pop(k,None); row(k,lb,u,'end block at the bearing','IF(%s,{%se},{%sm})'%(e,k,k),fm)
        row('bx','Web thickness','m','','IF(%s,{bwe},{bw})'%e,'0.000')
        sec('Moments of permanent loads'); row('Msw','Girder self weight','kNm','','{wsw}*{x}*({L}-{x})/2+IF(%s,0,{Mx})'%e); row('Msl','Deck slab and midspan diaphragm','kNm','','{wsl}*{x}*({L}-{x})/2+{Pd}*MIN({x},{L}-{x})/2'); row('Mcb','Crash barriers','kNm','','{wcb}*{x}*({L}-{x})/2'); row('Mwc','Wearing coat','kNm','','{wwc}*{x}*({L}-{x})/2')
        sec('Cable forces before long-term losses'); row('xs','Distance from girder end','m','','{x}+in_proj','0.000'); row('uc','Position from midspan / half length','','','({xs}-{lc})/{lc}','0.000')
        for j in (1,2):
            z='IF({n2}=0,0,%s)' if j==2 else '%s'
            row('y%d'%j,'Stage %d: height of cable group'%j,'m','parabola',z%('{ym%d}+({ye%d}-{ym%d})*{uc}^2'%(j,j,j)),'0.0000'); row('s%d'%j,'Stage %d: slope'%j,'rad','',z%('2*({ye%d}-{ym%d})/{lc}*ABS({uc})'%(j,j)),'0.0000')
            row('F%d'%j,'Stage %d: force in one cable after friction and draw-in'%j,'kN','IRC:112 cl. 7.9.3',z%('{Pj}*EXP(-({df%d}+in_kw)*{xs})-IF({ls%d}>{lc},2*{sl%d}*({lc}-{xs})+{dd%d},2*{sl%d}*MAX({ls%d}-{xs},0))'%((j,)*6)))
        row('P1a','Stage 1: group force before elastic loss','kN','','{F1}*{n1}'); row('e1','Stage 1: eccentricity','m','','{yb}-{y1}','0.0000'); row('sc1','Concrete stress at stage 1 cables','MPa','','({P1a}/{A}+{P1a}*{e1}^2/{I}-{Msw}*{e1}/{I})/1000','0.00')
        row('P1i','Stage 1: force after elastic shortening','kN','IRC:112 cl. 7.9.3','{P1a}-({n1}-1)/(2*{n1})*in_Ep*1000/{E1}*{sc1}*{Ap}*1000*{n1}',b=True)
        sec('Stage 1 stressing (compression +)'); row('tb1','Soffit','MPa','','({P1i}/{A}+({P1i}*{e1}-{Msw})*{yb}/{I})/1000','0.00'); row('tt1','Girder top','MPa','','({P1i}/{A}-({P1i}*{e1}-{Msw})*({D}-{yb})/{I})/1000','0.00')
        check('c1','Largest compression','IRC:112 Annexure A6-3.3','MAX({tb1},{tt1})','0.48*{f1}','<'); check('c2','Smallest stress','IRC:112 Annexure A6-3.3','MIN({tb1},{tt1})','-{ft1}','>')
        sec('Deck cast on the girder'); row('db','Soffit','MPa','','{tb1}-{Msl}*{yb}/{I}/1000','0.00'); row('dt','Girder top','MPa','','{tt1}+{Msl}*({D}-{yb})/{I}/1000','0.00'); check('c3','Largest compression','IRC:112 Annexure A6-3.3','MAX({db},{dt})','0.48*{f2}','<'); check('c4','Smallest stress','IRC:112 Annexure A6-3.3','MIN({db},{dt})','-{ft2}','>')
        sec('Stage 2 stressing on the composite section'); row('P2a','Stage 2: group force before elastic loss','kN','','{F2}*{n2}'); row('e2','Stage 2: eccentricity','m','','IF({n2}=0,0,{yc}-{y2})','0.0000')
        row('P2i','Stage 2: force after elastic shortening','kN','','IF({n2}=0,0,{P2a}-({n2}-1)/2*in_Ep*1000/{E}*({P2a}/{Ac}+{P2a}*{e2}^2/{Ic})*{Ap})'); row('P1b','Stage 1: force after stage 2 stressing','kN','','{P1i}-in_Ep*1000/{E}*({P2i}/{Ac}+{P2i}*{e2}*({yc}-{y1})/{Ic})*{Ap}*{n1}')
        check('c5','Soffit compression','IRC:112 Annexure A6-3.3','({P1b}/{A}+({P1b}*{e1}-{Msw}-{Msl})*{yb}/{I}+{P2i}/{Ac}+{P2i}*{e2}*{yc}/{Ic})/1000','0.48*{f3}','<',only='{n2}>0')
        sec('Long-term losses'); 
        row('kc','Transfer stress / fcm at that age','','IRC:112 cl. 6.4.2.7','MAX({tb1},{tt1})/({f1}+10)','0.000'); row('nl','Non-linear creep multiplier','','1 up to 0.36 fcm','IF({kc}>0.36,EXP(1.5*({kc}-0.36)),1)','0.000')
        def scr(y): return '({nl}*{ph1}*({P1b}/{A}+({P1b}*{e1}-{Msw})*({yb}-%s)/{I})-{ph2}*{Msl}*({yb}-%s)/{I}-{ph3}*({Mcb}+{Mwc})*({yc}-%s)/{Ic}+{ph3}*({P2i}/{Ac}+{P2i}*({yc}-{y2})*({yc}-%s)/{Ic}))/1000'%((y,)*4)
        rel=lambda P_,n_: '3*in_rel/100*%s*%s/(%s*{Ap}*1000)'%(itp('(%s/(%s*{Ap}*1000*in_fpk))'%(P_,n_),[.5,.6,.7,.8],[0,.5,1,1.8]),P_,n_)
        row('cr1','Stage 1: creep loss','MPa','IRC:112 cl. 7.9.4','MAX(in_Ep*1000/{E}*%s,0)'%scr('{y1}')); row('sh1','Stage 1: shrinkage loss','MPa','','{ecs}*in_Ep*1000'); row('re1','Stage 1: relaxation loss','MPa','IRC:112 Table 6.2, 3 x 1000 h value',rel('{P1b}','{n1}'))
        row('P1f','Stage 1: final force','kN','','{P1b}-({cr1}+{sh1}+{re1})*{n1}*{Ap}*1000',b=True)
        row('l2','Stage 2: total long-term loss','MPa','','IF({n2}=0,0,MAX(in_Ep*1000/{E}*%s*{ph3}/{ph1},0)+{ecs}*(1-(in_t3-3)/((in_t3-3)+0.04*{h0}^1.5))*in_Ep*1000+%s)'%(scr('{y2}'),rel('{P2i}','MAX({n2},1)'))); row('P2f','Stage 2: final force','kN','','{P2i}-{l2}*{n2}*{Ap}*1000',b=True)
        row('pb','Final prestress at soffit','MPa','','({P1f}/{A}+{P1f}*{e1}*{yb}/{I}+{P2f}/{Ac}+{P2f}*{e2}*{yc}/{Ic})/1000','0.00'); row('pt','Final prestress at girder top','MPa','','({P1f}/{A}-{P1f}*{e1}*({D}-{yb})/{I}+{P2f}/{Ac}-{P2f}*{e2}*({D}-{yc})/{Ic})/1000','0.00'); row('ps','Stage 2 prestress at slab top','MPa','','({P2f}/{Ac}-{P2f}*{e2}*({D}+in_ts-{yc})/{Ic})*{m}/1000','0.00')
        sec('Deck casting, ultimate bending of the bare girder (strand at its final force, safe side)'); row('Aq','Concrete area in compression at fcd','m2','not less than top flange and haunch','MAX({P1f}/(0.67*{f2}/1.5*1000),{bt}*{tf}+({bt}+{bx})/2*%g)'%HTF,'0.0000'); row('Ar','Area left below it','m2','','MAX({A}-{Aq},0)','0.0000')
        row('kb','Bulb haunch slope','','','MAX(({bb}-{bx})/{hb},0.000001)','0.000'); row('th','Height of that area inside the haunch','m','','({bb}-SQRT(MAX({bb}^2-2*{kb}*MIN(MAX({Ar}-{bb}*{tb},0),({bb}+{bx})/2*{hb}),0)))/{kb}','0.0000'); row('wh','Height inside the web','m','','MAX({Ar}-{bb}*{tb}-({bb}+{bx})/2*{hb},0)/{bx}','0.0000')
        row('Qr','First moment of that area about the soffit','m3','','{bb}*(MIN({Ar},{bb}*{tb})/{bb})^2/2+{tb}*({bb}*{th}-{kb}*{th}^2/2)+{bb}*{th}^2/2-{kb}*{th}^3/3+{bx}*{wh}*({tb}+{hb}+{wh}/2)','0.00000')
        check('c19','Design moment 1.35 (girder + slab)','IRC:112 Annexure A6-3.2, cl. 8.2.1','1.35*({Msw}+{Msl})','IF({Aq}<{A},{P1f}*(({A}*{yb}-{Qr})/({A}-{Ar})-{y1}),0)','<','0',only='{x}>0')
        sec('Live load on the worst girder')
        def liv(hv,sv):
            def f(j):
                o,st=cols[j][1]+1,cols[j][2]; g=lambda v: share(o,hv,v)
                A_=lambda v:LLr(st,v,hv)
                if sv: G='MAX(%s)'%g('SV'); C='MAX(%s)'%crb('SV'); return 'in_SV*%s*IF(in_dist=1,%s,%s)'%(A_('SV'),G,C if hv==0 else 'MAX(%s,%s)'%(G,C))
                s='SUMPRODUCT(MAX(%s*(%s*%s+%s*%s)))'; G=s%(red,g('R'),A_('R'),g('A'),A_('A')); mx=lambda v:'((%s>=%s)*%s+(%s<%s)*%s)'%(g(v),crb(v),g(v),g(v),crb(v),crb(v))
                C=s%(red,crb('R'),A_('R'),crb('A'),A_('A')) if hv==0 else s%(red,mx('R'),A_('R'),mx('A'),A_('A')); return 'IF(in_dist=1,%s,%s)'%(G,C)
            return f
        row('ML','Moment, Class A / 70R','kNm','IRC:6 cl. 204, 205, 208',liv(0,0)); row('MS','Moment, Special Vehicle','kNm','IRC:6 cl. 204.5',liv(0,1)); row('VL','Shear, Class A / 70R','kN','',liv(1,0)); row('VS','Shear, Special Vehicle','kN','',liv(1,1))
        sec('Service stresses, final (compression +; prestress 0.9 / 1.1; wearing coat 1.2)'); row('nb','Soffit: permanent loads and differential shrinkage','MPa','','-({Msw}+{Msl})*{yb}/{I}/1000-({Mcb}+1.2*{Mwc})*{yc}/{Ic}/1000+IF(%s,0,{dsb})'%e,'0.00'); row('nt','Girder top: permanent loads and differential shrinkage','MPa','','({Msw}+{Msl})*({D}-{yb})/{I}/1000+({Mcb}+1.2*{Mwc})*({D}-{yc})/{Ic}/1000+IF(%s,0,{dst})'%e,'0.00')
        row('Lb','Soffit tension from ML','MPa','','{ML}*{yc}/{Ic}/1000','0.00'); row('Sb','Soffit tension from SV','MPa','','{MS}*{yc}/{Ic}/1000','0.00'); row('tn','Soffit: worst gradient tension','MPa','','MIN({t0b},{t1b},0)','0.00'); row('tx','Girder top: worst gradient compression','MPa','','MAX({t0t},{t1t},0)','0.00')
        check('c6','Frequent combination, soffit','IRC:112 Table 12.1; IRC:6 Table B.3','MIN(0.9*{pb}+{nb}-MAX(0.75*{Lb}-0.5*{tn},0.2*{Lb}-0.6*{tn}),0.9*{pb}+{nb}-0.75*{Sb}+IF({MS}>0,0,99))','IF(in_strict=1,0,-{ft28})','>'); check('c7','Quasi-permanent combination, soffit','IRC:112 Table 12.1','0.9*{pb}+{nb}+0.5*{tn}','0*{pb}','>')
        row('tt','Smallest girder top stress','MPa','','MIN(1.1*{pt},0.9*{pt})+{nt}+0.6*MIN({t0t},{t1t},0)','0.00'); check('c8','Rare combination, smallest stress','IRC:112 cl. 12.1 uncracked','MIN(0.9*{pb}+{nb}-MAX({Lb}-0.6*{tn},0.75*{Lb}-{tn}),0.9*{pb}+{nb}-{Sb}+IF({MS}>0,0,99),{tt})','-{ft28}','>')
        check('c9','Rare combination, largest girder compression','IRC:112 cl. 12.2.1','MAX(1.1*{pb}+{nb}+MAX({t0b},{t1b},0)*0.6,MAX(1.1*{pt},0.9*{pt})+{nt}+MAX({ML}*({D}-{yc})/{Ic}/1000+0.6*{tx},{MS}*({D}-{yc})/{Ic}/1000))','0.48*{fck}','<')
        check('c10','Rare combination, slab top compression','IRC:112 cl. 12.2.1','({Mcb}+1.2*{Mwc}+MAX({ML},{MS}))*({D}+in_ts-{yc})/{Ic}*{m}/1000+0.6*MAX({t0s},{t1s},0)+MAX({ps},0)*1.1','0.48*in_fcks','<'); check('c11','Quasi-permanent, largest compression (linear creep)','IRC:112 cl. 12.2.1','MAX(1.1*{pb}+{nb},MAX(1.1*{pt},0.9*{pt})+{nt}+0.5*{tx})','0.36*{fck}','<')
        sec('Ultimate bending'); row('ya','Height of all cables','m','','({n1}*{y1}+{n2}*{y2})/{nc}','0.0000'); row('dp','Effective depth','m','','{D}+in_ts-{ya}','0.0000'); row('a','Depth of compression block','m','IRC:112 Annexure A2.9','IF({TT}<={Cs},{TT}/({fcs}*{be}*1000),IF({TT}<={Cs}+{Cf},in_ts+({TT}-{Cs})/({fcd}*{bt}*1000),in_ts+{tf}+({TT}-{Cs}-{Cf})/({fcd}*{bx}*1000)))','0.0000')
        row('MRd','Moment capacity M_Rd','kNm','IRC:112 cl. 8.2.1','IF({TT}<={Cs},{TT}*({dp}-{a}/2),IF({TT}<={Cs}+{Cf},{Cs}*({dp}-in_ts/2)+({TT}-{Cs})*({dp}-in_ts-({a}-in_ts)/2),{Cs}*({dp}-in_ts/2)+{Cf}*({dp}-in_ts-{tf}/2)+({TT}-{Cs}-{Cf})*({dp}-in_ts-{tf}-({a}-in_ts-{tf})/2)))','0'); row('zl','Lever arm','m','','{MRd}/{TT}','0.000')
        check('c12','Design moment M_Ed','1.35 DL + 1.75 WC + 1.5 LL (or 1.15 SV)','1.35*({Msw}+{Msl}+{Mcb})+1.75*{Mwc}+MAX(1.5*{ML},1.15*{MS})','{MRd}','<','0'); check('c13','Strand strain at ULS','IRC:112 cl. 8.2.1: strand yields','0.0035*({dp}-{a}/0.8)/({a}/0.8)+({P1f}+{P2f})/({nc}*{Ap})/1000/(in_Ep*1000)','{fpd}/(in_Ep*1000)','>','0.00000',only='{x}>0')
        sec('Ultimate shear'); row('Vg','Girder, slab, diaphragm: characteristic shear','kN','','({wsw}+{wsl})*({L}/2-{x})+IF({x}<%s,{We}*(in_Ls+in_Lt/2),0)+{Pd}/2'%xB); row('VEd','Design shear V_Ed','kN','','1.35*({Vg}+{wcb}*({L}/2-{x}))+1.75*{wwc}*({L}/2-{x})+MAX(1.5*{VL},1.15*{VS})'); row('Vp','Vertical part of final prestress','kN','','{P1f}*SIN(ATAN({s1}))+{P2f}*SIN(ATAN({s2}))'); row('Vn','Net shear','kN','','MAX({VEd}-{Vp},0)')
        row('ub','ULS stress at soffit, elastic','MPa','','{pb}-(1.35*({Msw}+{Msl})*{yb}/{I}+(1.35*{Mcb}+1.75*{Mwc}+MAX(1.5*{ML},1.15*{MS}))*{yc}/{Ic})/1000','0.00'); row('ut','ULS stress at girder top, elastic','MPa','','{pt}+(1.35*({Msw}+{Msl})*({D}-{yb})/{I}+(1.35*{Mcb}+1.75*{Mwc}+MAX(1.5*{ML},1.15*{MS}))*({D}-{yc})/{Ic})/1000','0.00')
        row('hw','Clear web height','m','','{D}-{tb}-{hb}-%g-{tf}'%HTF,'0.000'); row('Fb','Force in the bulb','kN','','({ub}+({ut}-{ub})*({tb}+{hb})/2/{D})*({bb}*{tb}+({bb}+{bx})/2*{hb})*1000'); row('Fw','Force in the web','kN','','MAX({ub}+({ut}-{ub})*({tb}+{hb}+{hw}/2)/{D},0)*{bx}*{hw}*1000')
        row('z','Shear lever arm','m','IRC:112 cl. 10.3.3.2','IF(AND({ub}>=0,{Fb}>=1.25*{Vn}-{Fw}/3),0.9*({D}+in_ts),MIN({zl},0.9*({D}+in_ts)))','0.000'); row('bn','Web width less half the sheaths','m','IRC:112 cl. 10.3.3.3(5)','{bx}-IF({dph}>{bx}/8,0.5*{dph}*IF(AND(%s,{np}>0),2,1),0)'%e,'0.000')
        check('c14','Net shear against web crushing (45 degrees)','IRC:112 cl. 10.3.3.2','{Vn}','{bn}*{z}*0.6*(1-{fck}/310)*{fcd}/2*1000','<','0.0'); row('cot','Strut angle, cot','','1 to 2.5','IF({Vn}<=0,2.5,MIN(2.5,MAX(1,1/TAN(0.5*ASIN(MIN(MAX({Vn}/{c14l},0.0000001),1))))))','0.00')
        check('c15','Stirrup area needed, mm2/m','cl. 10.3.3.2; minimum 10.3.3.5','MAX({Vn}/({z}*MIN(in_fyk,in_fyw)/1.15*1000*{cot})*1000000,0.072*SQRT({fck})/MIN(in_fyk,in_fyw)*{bx}*1000000)','4021+0*{x}','<','0')
        check('c16','Slab / girder joint shear stress','IRC:112 cl. 10.3.4','{VEd}/({z}*{bt})/1000','0.5*0.6*(1-in_fcks/310)*{fcs}','<'); check('c17','Joint steel needed, mm2/m','IRC:112 cl. 10.3.4; minimum 0.15 %','MAX({c16v}/(in_mui*MIN(in_fyk,in_fyw)/1.15),0.0015)*{bt}*1000000','8042+0*{x}','<','0')
        row('MZ','Chord force from bending M_Ed / z','kN','','{c12v}/{zl}','0')
        mm=(lambda j: 'MAX($D$%d:$%s$%d)'%(R['MZ'],CL(3+len(cols)),R['MZ'])) if name=='Along Span' else (lambda j: '%s%d'%(CL(4+j),R['MZ'])) if name=='Midspan' else (lambda j: "MAX(Midspan!%s%d,%s%d)"%(CL(4+j),R['MZ'],CL(4+j),R['MZ']))
        row('Mm','Largest chord force along the girder','kN','',mm,'0'); check('c18','Tension chord with shear shift','IRC:112 cl. 10.3.3.3(6)','MIN({MZ}+0.5*{Vn}*{cot},{Mm})','{TT}','<','0',only='{x}>0')
        ro+=1; put(ws,ro,1,'ALL CHECKS AT THIS POSITION',b=True,al='left'); put(ws,ro,2,''); put(ws,ro,3,'')
        for j in range(len(cols)): c=CL(4+j); put(ws,ro,4+j,'=IF(COUNTIF(%s5:%s%d,"NOT OK")=0,"OK","NOT OK")'%(c,c,ro-1),b=True)
        R['all']=ro; col(ws,'D5:%s%d'%(CL(3+len(cols)),ro)); return R
    def col(ws,rg):
        ws.conditional_formatting.add(rg,CellIsRule(operator='equal',formula=['"NOT OK"'],font=Font(color='9C0006',bold=True),fill=PatternFill(bgColor='FFC7CE'))); ws.conditional_formatting.add(rg,CellIsRule(operator='equal',formula=['"OK"'],font=Font(color='006100',bold=True),fill=PatternFill(bgColor='C6EFCE'))); ws.conditional_formatting.add(rg,CellIsRule(operator='equal',formula=['"RE-RUN SCRIPT"'],font=Font(color='9C0006',bold=True),fill=PatternFill(bgColor='FFC7CE')))
    opt=[(ON[i],i,None) for i in range(6)]
    for k in ('A','yb','I','Ac','yc','Ic','e1','e2'): assert k not in K,k
    RM=calc('Midspan','Checks at midspan',[(a,i,5) for a,i,_ in opt],'All six options side by side. Rows run from loads to stresses, bending and shear; each check shows value, limit and result.')
    RS=calc('Support','Checks at the bearing',[(a,i,0) for a,i,_ in opt],'Same calculation at the bearing, with the thick end block.'); RT=calc('Web Taper','Checks at the inner end of the web taper',[(a,i,1) for a,i,_ in opt],'Same calculation where the web becomes thin: normally the governing section for stirrups.')
    RA=calc('Along Span','Selected option at six positions',[('Bearing','6','0')]*0+[(t,6,s) for s,t in enumerate(('Bearing','Taper end','1/4 way','1/2 way','3/4 way','Midspan'))],'Shows the option chosen on Input (in_sel). Positions 3 to 5 are equal steps between the taper end and midspan.')
    # ------------------------------------------------ whole-girder checks on Sections
    ssec('Whole-girder checks')
    mid=lambda i,k: 'Midspan!%s%d'%(CL(4+i),RM[k]) if i<6 else "'Along Span'!I%d"%RA[k]
    OK=[]
    def two(key,lb,u,ref,f,lim,sense='<',fmt='0.00'):
        srow(key,lb,u,ref,f,fmt); srow(key+'l','     limit',u,'',lim,fmt); srow(key+'r','     result','','','IF({%s}%s{%sl}%s,"OK","NOT OK")'%(key,'<=' if sense=='<' else '>=',key,'+0.000001' if sense=='<' else '-0.000001'),'0'); OK.append(key+'r')
    two('w1','Span / depth, upper end','','Set on Input','{ratio}','in_rmax+0*{D}'); two('w2','Span / depth, lower end','','Set on Input','{ratio}','in_rmin+0*{D}','>')
    two('w3','Live load deflection, frequent','mm','IRC:112 cl. 12.4.1, L/800',lambda i,c:'=5/48*0.75*MAX(%s,%s)*'%(mid(i,'ML'),mid(i,'MS'))+T('{L}^2/({E}*1000*{Icm})*1000',c),'{L}*1000/800','<','0.0')
    two('w4','Erection: depth / flange width','','IRC:112 cl. 11.4.2','{D}/{bt}','3.5+0*{D}'); two('w5','Erection: span / flange width','','IRC:112 Eq. 11.16','{L}/{bt}','70/({D}/{bt})^(1/3)','<','0.0'); two('w6','Web thickness for sheath and cover','m','IRC:112 cl. 15.3.1.2','{bw}','{dph}+2*in_cov','>','0.000')
    two('w7','Strand stress after draw-in','MPa','IRC:112 cl. 7.9.2(3)','{pm}/{Ap}/1000','MIN(0.75,0.85*0.87)*in_fpk+0*{D}','<','0'); two('w10','Jacking stress','MPa','IRC:112 cl. 7.9.2(1): 0.9 x 0.1 % proof stress','in_jack*in_fpk+0*{D}','0.9*0.87*in_fpk+0*{D}','<','0'); two('w8','Midspan: cables that found a place','nos','','{q%d}'%(NR-1),'{nc}','>','0'); two('w9','End: vertical anchor spacing','m','supplier','IF({rw}>1,{sp},{dsa})','{dsa}','>','0.000')
    two('w11','End: width for the anchors','m','supplier','{bwe}','IF(2*{np}>{nc},99,IF({np}>0,{dsa}+2*{dea},2*{dea}))','>','0.000'); two('w12','Clear gap between sheaths, less the needed gap','m','IRC:112 cl. 15.3.1, Cable Clearance sheet',lambda i,c:'='+GAP[i],'IF({nc}>10,99,0)','>','0.0000')
    srow('camb','Upward camber at stage 1 stressing','mm','elastic, before creep',lambda i,c:'='+T('((%s*(({ybm}-{ye1})*{L}^2/8+({ye1}-{ym1})*5/48*{L}^2))-5/48*%s*{L}^2)/({E1}*1000*{Im})*1000'%(mid(i,'P1i'),mid(i,'Msw')),c),'0.0')
    srow('wall','ALL WHOLE-GIRDER CHECKS','','','IF(AND(%s),"OK","NOT OK")'%','.join('{%s}="OK"'%k for k in OK),'0')
    ssec('Quantities and comparative cost, one girder (rates are assumptions)'); srow('vol','Concrete','m3','','{Am}*({L}+2*in_proj)+2*({Ae}-{Am})*(in_Ls+in_Lt/2)','0.00'); srow('wst','Strand','t','0.6 m extra at each end','{nc}*{ns}*in_a1*0.000001*7850*({L}+2*in_proj+1.2)/1000'); srow('cost','Comparative cost','Rs','','{vol}*(in_rc+in_rg*({fck}-45)/5)+{wst}*in_rp+{vol}*in_qs/1000*in_rs+IF({n2}>0,in_r2,0)','#,##0')
    col(se,'D4:J%d'%r)
    # ------------------------------------------------ Other spans
    ot=sheet('Other Spans','Optimized sections for other spans',[9,8,9,8,8,8,8,8,8,8,8,10,10,10,13,13],fz='A6')
    note(ot,2,'Values from the script (not live). Deck width %.1f m and all other inputs as on Input. Each line is the cheapest section that passed every check, best of five depths between span/%g and span/%g. Rates are assumptions, so use the cost only to compare lines. SV = Special Vehicle checked.'%(P['B'],P['rmin'],P['rmax']),16,3)
    head(ot,5,('Span m','Girders','SV','Depth m','Span / depth','Top flange m','Bulb m','Bulb thick m','Web m','Flange thick m','Grade','Cables stage 1 + 2','Strands per cable','Concrete m3 / girder','Strand t / girder','Cost, all girders Rs')); ot.row_dimensions[5].height=46; rr=6
    low={}
    for p,b,_ in others:
        if b: low[(p['Lee'],p['SV'])]=min(low.get((p['Lee'],p['SV']),9e99),b['cost']*p['n'])
    for p,b,ds in others:
        v=[p['Lee'],p['n'],'yes' if p['SV'] else 'no']
        if b: s,c=b['s'],b['cab']; v+=[b['D'],b['ratio'],s['bt'],s['bb'],s['tb'],s['bw'],s['tf'],'M%d'%s['fck'],'%d + %d'%(c['n1'],c['n2']),c['ns'],b['vol'],b['wst'],b['cost']*p['n']]; cheap=b['cost']*p['n']<=low[(p['Lee'],p['SV'])]+1
        else: cheap=False; v+=['no section passed','','','','','','','','','','','','']
        for i,x in enumerate(v): put(ot,rr,i+1,x,['0','0',None,'0.00','0.0','0.000','0.000','0.000','0.000','0.000',None,None,'0','0.0','0.00','#,##0'][i],b=cheap,bg='E2EFDA' if cheap else None)
        if not b: ot.merge_cells(start_row=rr,end_row=rr,start_column=4,end_column=16)
        rr+=1
    note(ot,rr+1,'Green, bold = cheapest girder count for that span and loading.',16)
    # ------------------------------------------------ Code reference
    cr=sheet('Code Reference','Where each rule comes from',[34,30,70,56],fz='A4'); head(cr,3,('Item','Clause','Rule used here','Explanatory handbook')); 
    for i,q in enumerate(CODES,4):
        for j,x in enumerate(q): put(cr,i,j+1,x,al='left')
        cr.row_dimensions[i].height=15.5*max(1,-(-len(q[2])//66),-(-len(q[3])//52),-(-len(q[1])//28))
    # ------------------------------------------------ Summary
    note(sm,2,'Span %g m, deck %g m, %d girders. Depth is held between span/%g and span/%g (effective span / precast girder depth). All options below are live; the script searched the sections.'%(P['Lee'],P['B'],P['n'],P['rmin'],P['rmax']),8,2)
    head(sm,4,('',)+tuple(ON[:6])); rr=5
    S_=lambda k: (lambda i:'=Sections!%s%d'%(OC[i],K[k]))
    lines=[('Span / depth',S_('ratio'),'0.0'),('Girder depth, m',S_('D'),'0.00'),('Top flange width, m',S_('bt'),'0.000'),('Bottom bulb width x thickness, m',lambda i:'=TEXT(Sections!%s%d,"0.000")&" x "&TEXT(Sections!%s%d,"0.000")'%(OC[i],K['bb'],OC[i],K['tb']),None),('Web thickness, m',S_('bw'),'0.000'),('Top flange thickness, m',S_('tf'),'0.000'),('Concrete grade',lambda i:'="M"&Sections!%s%d'%(OC[i],K['fck']),None),
      ('Cables: stage 1 + stage 2',lambda i:'=Sections!%s%d&" + "&Sections!%s%d'%(OC[i],K['n1'],OC[i],K['n2']),None),('Strands in each cable',S_('ns'),'0'),
      ('Frequent soffit stress at midspan, MPa (0 or more)',lambda i:'=Midspan!%s%d'%(CL(4+i),RM['c6v']),'0.00'),('Bending: M_Ed / M_Rd',lambda i:'=Midspan!{0}{1}/Midspan!{0}{2}'.format(CL(4+i),RM['c12v'],RM['c12l']),'0.00'),('Web crushing at taper: V / V_max',lambda i:"='Web Taper'!{0}{1}/'Web Taper'!{0}{2}".format(CL(4+i),RT['c14v'],RT['c14l']),'0.00'),('Stirrups at taper, mm2/m',lambda i:"='Web Taper'!%s%d"%(CL(4+i),RT['c15v']),'0'),('Live load deflection, mm',S_('w3'),'0.0'),
      ('Concrete per girder, m3',S_('vol'),'0.0'),('Strand per girder, t',S_('wst'),'0.00'),('Comparative cost per girder, Rs',S_('cost'),'#,##0'),
      ('Checks at midspan',lambda i:'=Midspan!%s%d'%(CL(4+i),RM['all']),None),('Checks at web taper',lambda i:"='Web Taper'!%s%d"%(CL(4+i),RT['all']),None),('Checks at bearing',lambda i:'=Support!%s%d'%(CL(4+i),RS['all']),None),('Whole-girder checks',S_('wall'),None)]
    pos={}
    for t,f,fm in lines:
        put(sm,rr,1,t,al='left')
        for i in range(6): put(sm,rr,2+i,f(i),fm,bg='FFF2CC' if i==5 else None)
        pos[t]=rr; rr+=1
    put(sm,rr,1,'RESULT',b=True,al='left')
    for i in range(6): c=CL(2+i); put(sm,rr,2+i,'=IF(COUNTIF(%s%d:%s%d,"OK")=4,"OK","NOT OK")'%(c,rr-4,c,rr-1),b=True)
    RR=rr; rr+=2; cs=pos['Comparative cost per girder, Rs']
    put(sm,rr,1,'Cheapest option that passes',b=True,al='left'); put(sm,rr,2,'=IFERROR(INDEX(B4:F4,MATCH(1,INDEX((B{1}:F{1}="OK")*(B{0}:F{0}=SUMPRODUCT(MIN(B{0}:F{0}+(B{1}:F{1}<>"OK")*1E+99))),0),0)),"none")'.format(cs,RR),b=True); rr+=1
    put(sm,rr,1,'Selected option, all six positions',b=True,al='left'); put(sm,rr,2,"=IF(COUNTIF('Along Span'!D%d:I%d,\"OK\")=6,\"OK\",\"NOT OK\")"%(RA['all'],RA['all']),b=True); rr+=1
    put(sm,rr,1,'Load sharing belongs to the present inputs',b=True,al='left'); put(sm,rr,2,"='Load Sharing'!B4",b=True); rr+=2
    col(sm,'B5:G%d'%rr); bad=[ON[i] for i in range(5) if not res[i]['ok']]
    if bad: note(sm,rr,'%s: the script found no passing section at this depth; the column shows the best option\'s section at that depth, for comparison.'%', '.join(bad),8,2); rr+=1
    sect(sm,rr,'Confirm before use'); rr+=1
    for t in ('Preliminary design. Not covered: end block bursting, deck slab, diaphragms, bearings, torsion, seismic and wind on the girder, construction live load, congestion factor (IRC:6 cl. 204.4), handling and lifting stability. A full model (MIDAS) must confirm the chosen section.',
              'Assumed, confirm with site or supplier: anchor sizes and spacing, sheath diameter, 6 mm draw-in, ages at stressing, humidity, all rates (yellow status on Input).',
              'Depth is taken as the precast girder without the slab, and span as bearing to bearing. Set in_basis = 2 on Input to use the joint-to-joint span.',
              'Shear steel is limited to fyk 500 MPa even with Fe550 bars (IRC:112-2020 cl. 10.3.3.2).'): note(sm,rr,'-  '+t,8,2); rr+=1
    ch=LineChart(); ch.title='Cost per girder against depth (Rs)'; ch.height=7.5; ch.width=17; ch.add_data(Reference(sm,min_col=1,max_col=6,min_row=cs,max_row=cs),from_rows=True,titles_from_data=True); ch.set_categories(Reference(sm,min_col=2,max_col=6,min_row=pos['Girder depth, m'],max_row=pos['Girder depth, m'])); ch.legend=None; ch.x_axis.title='Girder depth, m'; ch.x_axis.delete=False; ch.y_axis.delete=False; ch.y_axis.number_format='#,##0'; ch.y_axis.scaling.min=round(min(q['cost'] for q in good)*.95,-4); ch.series[0].marker.symbol='circle'; ch.series[0].graphicalProperties.line.solidFill=NAVY; sm.add_chart(ch,'A%d'%(rr+1))
    wb._sheets=[wb[n] for n in ('Summary','Input','Sections','Midspan','Web Taper','Support','Along Span','Cable Clearance','Live Load','Load Sharing','Temperature','Other Spans','Code Reference')]
    wb.save(path); return dict(K=K,RM=RM,RS=RS,RT=RT,RA=RA)
NM={'Lee':'Span, joint to joint','off':'Bearing to joint','proj':'Girder beyond bearing','B':'Deck width','kb':'Crash barrier width','n':'Number of girders','ts':'Deck slab thickness','rmin':'Smallest span / depth','rmax':'Largest span / depth','basis':'Span used for the ratio','dist':'Load sharing method','SV':'Special Vehicle','esv':'Special Vehicle offset','strict':'No tension, frequent combination','tgon':'Temperature gradient','dson':'Differential shrinkage','mui':'Joint roughness coefficient','sel':'Option on Along Span','base':'Load sharing used for My trial','spans':'Other spans','counts':'Girder counts','fyw':'Shear steel fyk cap'}
