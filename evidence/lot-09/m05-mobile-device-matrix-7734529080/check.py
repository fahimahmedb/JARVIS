import hashlib, importlib.util, importlib.metadata, json, os, sys
from pathlib import Path
print(f'PYTHON={sys.version.split()[0]} PID={os.getpid()}')
p=Path(importlib.util.find_spec('playwright').origin).parent/'driver/package/lib/server/deviceDescriptorsSource.json'
b=p.read_bytes(); a=json.loads(b); sha=hashlib.sha256(b).hexdigest()
assert importlib.metadata.version('playwright')=='1.57.0'
assert sha=='fb50035fba65f5470a2e4776e54043a27625e73831eb3bb9e758bb2887e348bd'
print(f'REGISTRY_PIN PASS bytes={len(b)} sha256={sha}')
# Frozen expected tuples from direct passive inventory, not browser measurements.
rows={
'iPhone SE': (None,(320,568),(568,320),2),
'iPhone 13': ((390,844),(390,664),(750,342),3),
'iPhone 14': ((390,844),(390,664),(750,340),3),
'iPhone 14 Pro': ((393,852),(393,660),(734,343),3),
'iPhone 14 Pro Max': ((430,932),(430,740),(814,380),3),
'iPhone 15': ((393,852),(393,659),(734,343),3),
'iPhone 15 Pro': ((393,852),(393,659),(734,343),3),
'iPhone 15 Pro Max': ((430,932),(430,739),(814,380),3),
}
def wh(obj): return (obj['width'],obj['height']) if obj is not None else None
for name,(screen,portrait,landscape,dpr) in rows.items():
 for suffix,vp in (('',portrait),(' landscape',landscape)):
  d=a[name+suffix]; assert wh(d.get('screen'))==screen and wh(d['viewport'])==vp
  assert (d['deviceScaleFactor'],d['isMobile'],d['hasTouch'],d['defaultBrowserType'])==(dpr,True,True,'webkit')
 print(f'{name}: screen={screen}; P={portrait}; L={landscape}; DPR={dpr}; fields 2/2 match')
assert all(n not in a for n in ('iPhone 16 Pro Max','iPhone 16 Pro Max landscape'))
print('PRESET_FIELDS 16/16; MISSING_EXACT_16_PRO_MAX 2/2 (absence in this registry only)')
# Apple published pixel dimensions, native scale arithmetic; not measured CSS viewport.
physical={'iPhone SE':(640,1136,2,320,568),'iPhone 13':(1170,2532,3,390,844),'iPhone 14':(1170,2532,3,390,844),'iPhone 14 Pro':(1179,2556,3,393,852),'iPhone 14 Pro Max':(1290,2796,3,430,932),'iPhone 16 Pro Max':(1320,2868,3,440,956)}
for model,(w,h,d,x,y) in physical.items(): assert (w,h)==(x*d,y*d) and (model not in rows or rows[model][0] in (None,(x,y)))
print('PHYSICAL_NATIVE_SCALE_ARITHMETIC 6/6')
checks=[('13/14 same screen but different landscape',rows['iPhone 13'][0]==rows['iPhone 14'][0] and rows['iPhone 13'][2]!=rows['iPhone 14'][2]),('14 Pro/15 same screen but different portrait',rows['iPhone 14 Pro'][0]==rows['iPhone 15'][0] and rows['iPhone 14 Pro'][1]!=rows['iPhone 15'][1]),('14 Pro Max/15 Pro Max same screen but different portrait',rows['iPhone 14 Pro Max'][0]==rows['iPhone 15 Pro Max'][0] and rows['iPhone 14 Pro Max'][1]!=rows['iPhone 15 Pro Max'][1]),('15/15 Pro identical descriptor data in both orientations',all(a['iPhone 15'+s]==a['iPhone 15 Pro'+s] for s in ('',' landscape'))),('landscape screen metadata not assumed rotated',all(wh(a[n+' landscape']['screen'])==rows[n][0] for n in rows if rows[n][0])),('SE screen field absent, not inferred from viewport',all('screen' not in a['iPhone SE'+s] for s in ('',' landscape'))),('UA strings distinguish 13/14, 14 Pro/15 and 14 Pro Max/15 Pro Max',all(a[x]['userAgent']!=a[y]['userAgent'] for x,y in [('iPhone 13','iPhone 14'),('iPhone 14 Pro','iPhone 15'),('iPhone 14 Pro Max','iPhone 15 Pro Max')]))]
for label,ok in checks: assert ok,label; print('PASS',label)
print('DISTINCTION_CHECKS 7/7; ENGINE_BUILD UNKNOWN; REAL_VIEWPORT NON_EXECUTED; NO_BROWSER_LAUNCHED')
print('PASS_SCOPE_M05_MATRIX_METADATA_ONLY')
