#!/usr/bin/env python3
"""Single entry point for independent Aether RC2 component gates. No public actions."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import hashlib, json, os, platform, re, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SYSTEM='/usr/bin/python3'

def read(file): return json.loads(file.read_text(encoding='utf-8'))
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def require(value,message):
    if not value: raise RuntimeError(message)
def now(): return datetime.now(timezone.utc).isoformat()
def save(file, data):
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')

def launch(out, sdk=False):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    report={'started_utc':now(),'state':'IN_PROGRESS','platform':platform.system(),'machine':platform.machine(),
            'commands':[],'observations':{},'scope':'Independent local module checks; not an integrated product acceptance trial.',
            'not_proven':['API guard recovery','API or UI admission by RC2 planner','interactive browsers or OS desktop',
                          'new live agent session','identity of an LLM from files','persistent recovery after guardian or machine loss',
                          'hard CPU, RAM, network or GPU enforcement']}
    def update(): save(out/'report.json',report)
    def execute(key,args,cwd=ROOT):
        record={'name':key,'start':now(),'cwd':str(cwd.relative_to(ROOT))}
        report['commands'].append(record);update()
        env={'LANG':'C.UTF-8','PATH':'/usr/bin:/bin','PYTHONDONTWRITEBYTECODE':'1'}
        with tempfile.TemporaryDirectory(dir=out,prefix='.scratch-') as priv:
            env.update(HOME=priv,XDG_CACHE_HOME=priv,XDG_RUNTIME_DIR=priv,TMPDIR=priv)
            r=subprocess.run(args,cwd=cwd,env=env,text=True,capture_output=True,timeout=100,stdin=subprocess.DEVNULL)
        record.update(exit=r.returncode,end=now())
        if r.returncode:
            print('FAILED: '+key, file=sys.stderr)
            print((r.stderr or r.stdout)[-900:],file=sys.stderr)
            raise RuntimeError(key + ' exit ' + str(r.returncode))
        print(key+': OK',flush=True)
        return r
    def tests(key,args,cwd=ROOT):
        p=execute(key,args,cwd)
        log=(p.stdout+p.stderr).strip()
        n=re.search(r'Ran ([1-9][0-9]*) tests?',log)
        require(n and log.endswith('OK') and 'skipped=' not in log,'Incomplete '+key)
        (out/(key+'.txt')).write_text(log+'\n',encoding='utf-8')
        return int(n.group(1))
    obs=report['observations']
    try:
        execute('input-integrity',[sys.executable,'-B','aether.py','check'])
        meta=read(ROOT/'SOURCES.json')
        for fn,sha in meta['files'].items():
            require(digest(ROOT/fn)==sha,'Source mismatch '+fn)
        report['source_id']=meta['source_id']
        obs['runtime_tests']=tests('runtime-tests',[SYSTEM,'-B','-m','unittest','discover','-s','runtime/tests','-v'])
        smoke=json.loads(execute('qt-smoke',[SYSTEM,'-B','aether.py','smoke']).stdout)
        save(out/'smoke.json',smoke)
        require(smoke['profiles_removed'] and smoke['isolation']=='offline','Unverified profile cleanup')
        # UI is regression-only, not an RC2 control path for the other modules.
        execute('ui-regression',[SYSTEM,'-B','aether.py','verify-ui',str(out/'ui')])
        ui,=(out/'ui').glob('run-*')
        ui.rename(out/'ui'/'walkthrough')
        uireport=read(out/'ui/walkthrough/report.json')
        require(uireport.get('assertions')=='passed' and uireport['remaining_boxes']==0,'UI regression')
        obs['ui_regression_steps']=len(uireport['checks'])
        execute('api-stdio',[SYSTEM,'-I','-B','rc2-agent-api/verify.py',str(out/'api')])
        api=read(out/'api/report.json')
        require(api['status']=='PASS_COOPERATIVE_QT_STDIO' and 'app_events_nested_inside_peer_drag' in api['checks']
                and api['checks'].count('EOF_cleanup')==2,'API checks incomplete')
        require({x['sha256'] for x in api['capture']}=={digest(out/'api'/x) for x in ('editor.png','slider.png')},'Wrong API frames')
        require(all(digest(ROOT/'rc2-agent-api'/n)==h for n,h in api['sha256'].items()),'API source changed')
        obs['api_assertions']=len(api['checks'])
        obs['mcp_sdk']='NOT_RUN'
        if sdk:
            result=json.loads(execute('mcp-python-sdk',[sys.executable,'-I','-B','rc2-agent-api/sdk_verify.py']).stdout)
            require(result['status']=='PASS_MCP_PYTHON_SDK_SMOKE_ONLY' and result['cleanup'],'MCP SDK failed')
            save(out/'sdk.json',result)
            obs['mcp_sdk']=result['mcp']
        recovery=ROOT/'rc2-recovery'
        obs['recovery_tests']=tests('recovery-tests',[SYSTEM,'-I','-B','test_recovery.py'],recovery)
        recovery_result=json.loads(execute('controller-restart',[SYSTEM,'-I','-B','verify.py'],recovery).stdout)
        save(out/'restart.json',recovery_result)
        require(recovery_result['status']=='PASS_CONTROL_RESTART_QT_ONLY' and recovery_result['guardian_exit']==0
                and recovery_result['stale_ticket_refused'] and recovery_result['first_client_exit']==42
                and recovery_result['started_client_pid']!=recovery_result['recovered_client_pid']
                and all(recovery_result['checks'].values()),'Missing controller restart proof')
        obs['restart']='original guard live, same worker, save observed once'
        fence=json.loads(execute('quarantine-regression',[SYSTEM,'-I','-B','fence_gate.py']).stdout)
        require(fence['status']=='PASS_OWNED_SYNTHETIC_JOURNAL_ONLY' and fence['recovery_sha256']==meta['files']['rc2-recovery/recovery.py'], 'Wrong quarantine candidate')
        obs['synthetic_fence']=fence['new_mutation']
        save(out/'fence.json',fence)
        execute('independent-journal-replay',[SYSTEM,'-I','-B','qa/recovery-review/revised/regression.py','--root',str(ROOT),'--out',str(out/'journal.json')])
        journal=read(out/'journal.json')
        require(journal['status']=='PASS' and journal['source_sha256']==fence['recovery_sha256'] and
                {trial['mode'] for trial in journal['trials'] if trial['status']=='PASS'}=={'dispatched','pending','idle'},'Wrong guard-reopen result')
        obs['independent_three_process_synthetic_cases']=len(journal['trials'])
        scheduler=ROOT/'rc2-scheduler'
        obs['planner_tests']=tests('planner-tests',[SYSTEM,'-B','-m','unittest','test_admission','-v'],scheduler)
        sim=json.loads(execute('planner-advisory',[SYSTEM,'-B','demo.py'],scheduler).stdout)
        save(out/'advisory.json',sim)
        require(sim['scenario']=='SIMULATED_LEDGER_ONLY','Unrecognized simulation')
        if 'released' in sim:
            require(not sim['released']['hard_quota'] and sim['released']['active_entries']==0
                    and not any(sim['released']['charged'].values()),'Ledger not empty')
            obs['planner_demo']='SIMULATED_RELEASE'
        elif sim.get('denied'):
            obs['planner_demo']='SIMULATED_DENIAL'
        else:
            raise RuntimeError('No advisory conclusion')
        dog=ROOT/'qa/dogfood'
        delivered=read(dog/'runs/dogfood-01/verification.json')
        campaign=read(dog/'runs/dogfood-01/campaign.json')
        require(all(digest(ROOT/relative)==h for relative,h in campaign['source'].items()),'Different dogfood source')
        evidence=execute('prior-campaign-replay',[sys.executable,'-I','-B','check_evidence.py'],dog)
        require('Evidence replay matched the captured result.' in evidence.stdout,'Historic replay error')
        obs['historical_replay']={'id':delivered['run'],'scope':'Archived cooperative Qt only, no new agent run.',
              'common_interval_ms':delivered['common_interval_ms'],'frames':sum(delivered['frame_counts'].values())}
        execute('output-integrity',[sys.executable,'-B','aether.py','check'])
        report['state']='COMPONENT_GATES_PASSED'
    except Exception as exc:
        report['state']='BLOCKED_OR_FAILED'
        report['issue']=type(exc).__name__+': '+str(exc)
        raise
    finally:
        report['finished_utc']=now()
        update()
    print(json.dumps(obs,ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path,help='New private result directory; must not exist')
    parser.add_argument('--sdk',action='store_true',help='Additionally use the installed mcp Python SDK')
    args=parser.parse_args()
    if sys.flags.optimize or platform.system()!='Linux' or sys.version_info<(3,11) or os.geteuid()==0:
        parser.error('Run unprivileged on Linux with Python 3.11+, without -O')
    os.umask(0o077)
    launch(args.output.absolute(),args.sdk)
