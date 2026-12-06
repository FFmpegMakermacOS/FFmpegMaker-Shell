# A child can ignore a failed write and still exit successfully.
# Watch the sandbox events as well as exit codes so that failure cannot go unnoticed.

"""Monitor sandboxed descendants. Compiler orchestration remains POSIX sh."""
import json
import ctypes, os, pathlib, signal, subprocess, sys, time, re, uuid
ROOT=pathlib.Path('/Volumes/tempdisk')
VIOLATION=97

class BSDInfo(ctypes.Structure):
    _fields_=[(n,ctypes.c_uint32) for n in ('pid','ppid','pgid','status')]+[('comm',ctypes.c_char*16)]+[(n,ctypes.c_uint32) for n in ('flags','uid','gid','ruid','rgid','svuid','svgid','reserved')]
libproc=ctypes.CDLL('/usr/lib/libproc.dylib',use_errno=True)
libproc.proc_listpids.argtypes=[ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_int]
libproc.proc_listpids.restype=ctypes.c_int
libproc.proc_pidinfo.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_uint64,ctypes.c_void_p,ctypes.c_int]
libproc.proc_pidinfo.restype=ctypes.c_int

def states():
    size=libproc.proc_listpids(1,0,None,0)
    if size<=0:raise RuntimeError('Process monitoring unavailable')
    buf=(ctypes.c_int*((size+16384)//4))()
    count=libproc.proc_listpids(1,0,buf,ctypes.sizeof(buf))
    if count<=0 or count>=ctypes.sizeof(buf):raise RuntimeError('Incomplete process snapshot')
    rows=[]
    for pid in buf[:count//4]:
        if pid<=0:continue
        info=BSDInfo()
        received=libproc.proc_pidinfo(pid,13,0,ctypes.byref(info),ctypes.sizeof(info))
        if received==ctypes.sizeof(info) and info.uid==os.getuid():
            rows.append((pid,info.pgid,'T' if info.status==4 else ('Z' if info.status==5 else 'R')))
    if not any(pid==os.getpid() for pid,group,state in rows):raise RuntimeError('Process monitoring not permitted')
    return rows

# Kernel SIGKILL enforces the boundary. The sandboxed stream also catches a
# failed grandchild whose parent deliberately reports success. A missing stream,
# heartbeat, dropped event, or failed end-to-end probe aborts the entire group.
class Monitor:
    def __init__(self):
        import selectors
        self.selector=selectors.DefaultSelector()
        self.buffer=b''; self.ready=False; self.last=time.monotonic()
        self.expected={}; self.seen=set(); self.probes=[]
        token=(ROOT/'policy-token').read_text().strip()
        self.observer=subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'observer.py'),token],stdout=subprocess.PIPE,cwd=ROOT,start_new_session=True)
        self.selector.register(self.observer.stdout,selectors.EVENT_READ)
        deadline=time.monotonic()+8
        try:
            while not self.ready:
                self.pump()
                if time.monotonic()>deadline:raise RuntimeError('Denial observer did not start')
        except BaseException:
            self.close()
            raise
    def pump(self):
        if self.observer.poll() is not None:raise RuntimeError('Denial observer exited; build stopped')
        if os.waitpid(WATCHDOG,os.WNOHANG)[0]:raise RuntimeError('Safety watchdog exited')
        for key,event in self.selector.select(0.05):
            data=os.read(key.fd,65536)
            if not data:raise RuntimeError('Denial observer disconnected')
            self.buffer+=data
            if len(self.buffer)>1048576:raise RuntimeError('Denial observer overflow')
            while b'\n' in self.buffer:
                line,self.buffer=self.buffer.split(b'\n',1)
                item=json.loads(line)
                if 'error' in item:raise RuntimeError('Denial observer failure: '+str(item))
                if 'denial' in item:
                    msg=item['denial']
                    match=re.search(r'Sandbox: .*?\((\d+)\) deny\(\d+\) file-write[^ ]* (.+?)(?:\n|$)',msg)
                    if not match:raise RuntimeError('Unrecognized sandbox denial: '+msg)
                    pid=int(match[1]); target=match[2]
                    if self.expected.get(target)==pid:
                        if pathlib.Path(target).exists():raise RuntimeError('Outside-write protection failed')
                        self.seen.add(target)
                    else:raise RuntimeError('Forbidden write blocked; entire build stopped: '+msg)
                elif 'heartbeat' in item or item.get('ready'):
                    self.last=time.monotonic();self.ready=True
                else:raise RuntimeError('Unexpected observer message')
        if time.monotonic()-self.last>5:raise RuntimeError('Denial observer heartbeat lost')
    def probe(self):
        # The parent hides the child status. Only a genuine kernel denial event
        # from the recorded grandchild PID can make this test pass.
        target='/private/tmp/ffmpeg-maker-forbidden-'+uuid.uuid4().hex
        record=ROOT/'build'/('probe-'+uuid.uuid4().hex+'.pid')
        child_code="""import ctypes,os,sys
lib=ctypes.CDLL('/usr/lib/libsandbox.dylib')
f=lib.sandbox_check
query=1|ctypes.c_int.in_dll(lib,'SANDBOX_CHECK_NO_REPORT').value
f.restype=ctypes.c_int;f.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int]
if f(os.getpid(),b'file-write-create',query,sys.argv[1].encode())!=1:sys.exit(71)
with open(sys.argv[2],'w') as f:f.write(str(os.getpid()))
# Preserve the recorded PID, but do not kill a bundled Python application.
os.execv('/usr/bin/touch',['touch',sys.argv[1]])
sys.exit(72)
"""
        # Wait for the PID file before pumping events, to classify this one
        # deliberate denial precisely without exempting any build PID.
        parent='import subprocess,sys;subprocess.run([sys.executable,"-I","-B","-c",sys.argv[1],sys.argv[2],sys.argv[3]]);sys.exit(0)'
        p=subprocess.Popen([sys.executable,'-I','-B','-c',parent,child_code,target,str(record)],cwd=ROOT,start_new_session=True)
        self.probes.append(p)
        deadline=time.monotonic()+8
        try:
            while not record.exists() or not record.read_text():
                if p.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Denial probe did not reach protected write')
                time.sleep(0.01)
            self.expected[target]=int(record.read_text())
            while target not in self.seen or p.poll() is None:
                self.pump()
                if time.monotonic()>deadline:raise RuntimeError('Denial event not delivered; compilation refused')
            if p.returncode!=0:raise RuntimeError('Ignored-grandchild probe did not finish normally')
            record.unlink()
        finally:
            kill_group(p)
            self.probes.remove(p)
        return target
    def close(self):
        for p in self.probes:kill_group(p)
        kill_group(self.observer)
        self.selector.close()

def kill_group(child):
    try:os.killpg(child.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    except PermissionError:
        # Darwin may return EPERM for an already dead, unreaped process group.
        if any(group==child.pid and state!='Z' for pid,group,state in states()):raise
    child.wait()

def supervise(monitor,argv):
    child=subprocess.Popen(argv,cwd=ROOT,start_new_session=True,close_fds=True)
    next_probe=time.monotonic()+15
    try:
        while True:
            monitor.pump()
            if time.monotonic()>=next_probe:
                monitor.probe();next_probe=time.monotonic()+15
            status=child.poll()
            if status is not None:
                if any(group==child.pid and pid!=child.pid and state!='Z' for pid,group,state in states()):
                    raise RuntimeError('Background build processes remain; refusing success')
                # A final real event verifies delivery after the last build
                # command. Never declare success based on exit status alone.
                monitor.probe()
                return status if status>=0 else 128-status
    finally:kill_group(child)

# The watchdog stays separate so it can stop the build if this supervisor disappears.
def start_watchdog():
    parent=os.getpid()
    watchdog=os.fork()
    if watchdog:return watchdog
    os.setsid()
    groups=set()
    try:
        while True:
            snapshot=states()
            groups.intersection_update(group for pid,group,state in snapshot if state!='Z')
            info=BSDInfo()
            size=libproc.proc_pidinfo(parent,13,0,ctypes.byref(info),ctypes.sizeof(info))
            # Track only process groups rooted at children of our supervisor.
            for pid,group,state in snapshot:
                child_info=BSDInfo()
                if pid!=os.getpid() and libproc.proc_pidinfo(pid,13,0,ctypes.byref(child_info),ctypes.sizeof(child_info))==ctypes.sizeof(child_info):
                    if child_info.ppid==parent and group==pid:groups.add(group)
            if size!=ctypes.sizeof(info) or info.status in (4,5):
                for group in groups:
                    try:os.killpg(group,signal.SIGKILL)
                    except ProcessLookupError:pass
                if size==ctypes.sizeof(info) and info.status==4:
                    try:os.kill(parent,signal.SIGKILL)
                    except ProcessLookupError:pass
                os._exit(VIOLATION)
            time.sleep(0.1)
    except BaseException:
        # A failed watchdog must not leave the build running unmonitored.
        for group in groups:
            try:os.killpg(group,signal.SIGKILL)
            except ProcessLookupError:pass
        try:os.kill(parent,signal.SIGKILL)
        except ProcessLookupError:pass
        os._exit(VIOLATION)

def interrupted(signum,frame):raise KeyboardInterrupt
signal.signal(signal.SIGTERM,interrupted)
signal.signal(signal.SIGHUP,interrupted)

def main():
    monitor=Monitor()
    try:
        monitor.probe()
        control='cat > "$1" <<EOF\nRAM-only shell input\nEOF\n[ -s "$1" ]'
        if supervise(monitor,['/bin/dash','-c',control,'control',str(ROOT/'build/sandbox-control.txt')])!=0:
            raise RuntimeError('RAM-only shell control failed')
        report={'controlPassed':True,'descendantDenialDetected':True,'outsideFileCreated':False,'enforcement':'SIGKILL and sandboxed tagged-event observer','periodicProbeSeconds':15}
        (ROOT/'results/sandbox-self-test.json').write_text(json.dumps(report,indent=2))
        print('Strict RAM-only sandbox and ignored-grandchild denial detection verified.',flush=True)
        if sys.argv[1:]==['--self-test']:return 0
        return supervise(monitor,['/bin/dash',str(ROOT/'runner.sh')]+sys.argv[1:])
    finally:monitor.close()

if __name__=='__main__':
    WATCHDOG=start_watchdog()
    try:sys.exit(main())
    except KeyboardInterrupt:
        print('Build cancelled; RAM disk retained.',file=sys.stderr);sys.exit(130)
    except Exception as e:
        print('ERROR: '+str(e)+'. No further downloads or compilation will run; RAM disk retained.',file=sys.stderr);sys.exit(1)
    finally:
        try:os.kill(WATCHDOG,signal.SIGKILL)
        except ProcessLookupError:pass
        try:os.waitpid(WATCHDOG,0)
        except ChildProcessError:pass
