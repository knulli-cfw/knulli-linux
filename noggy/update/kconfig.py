"""Works out which packages a board selects. usage: kc.py <board file>"""
import re,sys,glob
def load(path):
    s=re.sub(r'\\\n',' ',open(path).read()); out=[];cur=None;ifs=[]
    for l in s.split('\n'):
        l=l.split('#')[0].strip()
        if re.match(r'if\s',l): ifs.append(l[3:]); continue
        if l=='endif': ifs and ifs.pop(); continue
        m=re.match(r'(?:menu)?config (\w+)',l)
        if m: cur=m[1]; continue
        g=' && '.join('('+i+')' for i in ifs) or 'y'
        m=re.match(r'default y(?:\s+if\s+(.*))?$',l)
        if m and cur and (ifs or m[1]): out.append(('y',cur,g+' && ('+(m[1] or 'y')+')'))
        m=re.match(r'select (\w+)\s*(?:if\s+(.*))?$',l)
        if m and cur: out.append((cur,m[1],m[2] or 'y'))
    return out
def ev(e,S):
    t=re.sub(r'\b\w+\b',lambda m:'True' if m[0]=='y' or m[0] in S else 'False',e)
    return eval('('+t.replace('&&',' and ').replace('||',' or ').replace('!',' not ')+')')
def solve(board):
    t=open(board).read(); t+=open('configs/knulli-board.common').read()
    S=set(re.findall(r'^(BR2_\w+)=y',t,re.M))|{'y','BR2_ARCH_IS_64'}
    L=[]
    for p in glob.glob('package/**/Config.in',recursive=True): L+=load(p)
    while 1:
        n=len(S)
        for c,t,e in L:
            if c in S and t not in S and ev(e,S): S.add(t)
        if len(S)==n: return S-{'y'}
if __name__=='__main__': print('\n'.join(sorted(solve(sys.argv[1]))))
