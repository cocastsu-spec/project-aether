from pathlib import Path
import json,sys
for each in sys.argv[1:]:
 p=Path(each); d=json.loads((p/'summary.json').read_text()); print(p,d['status'],d.get('elapsed_s'))
 if d['status']=='PENDING':continue
 if d['status']=='INVALID':
  print(d.get('error',''),d.get('cleanup_error',''));continue
 for role in ('click','type','drag'):
  print(role, {k:' %.3f/%.3f/%.3f (max %.3f, >30 %d)'%(d[role][k]['p50'],d[role][k]['p95'],d[role][k]['p99'],d[role][k]['max'],d[role][k]['over30']) for k in ('event','receipt','png_after_action')})
 print({k:(v.get('p95') if isinstance(v,dict) else v) for k,v in d['epochs'].items()}); print(d['client_exit_codes'],d['cleanup']['profiles'],d['cleanup']['ledger']['active_entries'])
