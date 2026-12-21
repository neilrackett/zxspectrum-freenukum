import re,sys
f=[]
for l in open(sys.argv[1]):
    m=re.match(r'(_\w+)\s*= \$([0-9A-F]+) ; addr, (public|local), , (\w+), (\w+)',l)
    if m and m.group(5).startswith(('code_comp','rodata_comp','bss_comp')): f.append((int(m.group(2),16),m.group(1),m.group(4),m.group(5)))
f=sorted(set(f)); 
r=[(b[0]-a[0],)+a[1:] for a,b in zip(f,f[1:])]
for x in sorted(r,reverse=True)[:45]: print(*x)
from collections import Counter
c=Counter()
for x in r: c[x[2],x[3]]+=x[0]
print(c)
