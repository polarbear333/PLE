"""Own exactly one pinned pilot and sampler in a private console."""
import os,sys,time,threading,subprocess,ctypes,json,signal,socket
from pathlib import Path
work=Path(__file__).resolve().parent
sys.path.insert(0,str(work/'kit'))
import i7,pilot
base=Path(os.environ.get('PLE_BASALT_HOME','missing-installation')).resolve()
root=Path(os.environ.get('PLE_BASALT_RUN',Path.home()/'.ple-basalt')).resolve()
i7.BASE={**i7.BASE,'resident-budget-gib':8}
def start(n):
    if not __debug__ or not os.environ.get("PLE_BASALT_RUN"):
        raise RuntimeError("Use session.py in a fresh private run directory")

    s=subprocess.STARTUPINFO()
    s.dwFlags|=subprocess.STARTF_USESHOWWINDOW
    s.wShowWindow=0
    log=(root/f'launch{n}.log').open('xb')
    p=subprocess.Popen([sys.executable,'-B','-u',__file__,str(n),'own'],stdout=log,stderr=log,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NEW_CONSOLE,startupinfo=s)
    log.close()
    return p
def own(n):
    run=root/f'load{n}'
    i7.prepare(base,run)
    ref=json.loads(Path(os.environ['PLE_BASALT_REFERENCE']).read_text())
    cmd=pilot.validate(run,base,ref)
    assert i7.digest(run/'pilot.json')!=ref['profile']
    original=i7.profile(base);original['models'][0]['resident-budget-gib']=5
    import hashlib
    assert hashlib.sha256(json.dumps(original,separators=(',',':')).encode()).hexdigest()==ref['profile']
    assert (base/'api-key.txt').is_file()
    with socket.socket() as test:test.bind(('127.0.0.1',8080))
    k=ctypes.windll.kernel32
    assert k.GetConsoleCP() and k.SetThreadExecutionState(0x80000001)
    signal.signal(signal.SIGINT,lambda *a:None)
    threading.Thread(target=i7.sample,args=(run,5,0),daemon=True).start()
    print('Preflight',i7.utc(),i7.sensors())
    assert i7.digest(i7.files(base)[1])==ref['weights']
    assert i7.sensors()[-1]==1
    with (run/'server.out').open('xb') as out,(run/'server.err').open('xb') as err:
        p=subprocess.Popen(cmd,cwd=base,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        print('Pilot',i7.utc(),p.pid)
        (run/'owned.pid').write_text(str(p.pid))
        end=time.monotonic()+(5400 if n<10 else 8*3600)
        while p.poll() is None and time.monotonic()<end and not (run/'stop').exists():
            time.sleep(1)
        if p.poll() is None:
            print('Closing isolated console',k.GenerateConsoleCtrlEvent(0,0))
            try:p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                print('No graceful exit, closing owned pilot');p.terminate();p.wait()
        print('Exit',p.returncode,i7.utc())
    time.sleep(6)
    (run/'closed').touch()
if __name__=='__main__':
    n=int(sys.argv[1])
    if len(sys.argv)==3 and sys.argv[2]=="own" and __debug__ and os.environ.get("PLE_BASALT_RUN"):
        own(n)
    else:
        raise SystemExit("Launch with session.py")
