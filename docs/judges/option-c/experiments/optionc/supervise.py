"""Budget a known local test command and its process group (not a sandbox)."""
import json, os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

def resources():
    lines=Path('/proc/meminfo').read_text().splitlines()
    return int(next(l for l in lines if l.startswith('MemAvailable:')).split()[1])//1024

def group_rss(group):
    rss=count=0
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try: fields=(p/'stat').read_text().rsplit(')',1)[1].split()
        except (PermissionError,FileNotFoundError,ProcessLookupError): continue
        if int(fields[2])==group and fields[0] != 'Z':
            count+=1
            rss+=int(fields[21])*os.sysconf('SC_PAGE_SIZE')
    return count, rss

def main():
    limit, root, exe, *args = sys.argv[1:]
    start=time.monotonic(); cap=512*1024*1024
    lowest=resources(); disk=shutil.disk_usage(root).free
    peak=peak_count=0; reason=None; rc=None
    if lowest<1024 or disk<1024**3: reason='initial resource floor'
    else:
        with tempfile.TemporaryFile(dir=root) as out, tempfile.TemporaryFile(dir=root) as err:
            p=subprocess.Popen([exe,*args],stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
            try:
                while True:
                    rc=p.poll()
                    n,rss=group_rss(p.pid)
                    peak=max(peak,rss); peak_count=max(n,peak_count)
                    lowest=min(lowest,resources()); disk=min(disk,shutil.disk_usage(root).free)
                    if any(os.fstat(f.fileno()).st_size>2**20 for f in (out,err)): reason='output limit'
                    elif rss>cap or n>96: reason='process group budget'
                    elif lowest<1024 or disk<1024**3: reason='host resource floor'
                    elif time.monotonic()-start>=float(limit): reason='timeout'
                    elif rc is not None and n: reason='children remained after command exit'
                    if reason or rc is not None: break
                    time.sleep(.10)
            finally:
                if p.poll() is None or group_rss(p.pid)[0]:
                    try: os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                rc=p.wait(timeout=5)
            with_status=[]
            for f in (out,err):
                f.seek(0); with_status.append(f.read(2**20).decode('utf-8','replace').strip())
    if rc is None: with_status=['','']
    print(json.dumps({'exit':rc if not reason else None,'stdout':with_status[0],'stderr':with_status[1][:800],
          'error':reason,'budget':{'peakGroupRssMiB':round(peak/1024**2,2),'peakGroupProcesses':peak_count,
           'minimumAvailableMiB':lowest,'minimumFreeDiskMiB':disk//1024**2,'elapsedMs':int((time.monotonic()-start)*1000),
           'scope':'sampled Linux process group; not a sandbox or delegated cgroup'}}))
if __name__=='__main__': main()
