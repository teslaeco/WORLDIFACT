"""Prepare and restore the same lease using the owner's RunPod web console and Oracle."""
import argparse
import json
import os
from pathlib import Path
import shlex
import time

from oracle import ARCHIVE, DURATIONS, IDENTITY, POD, change_lease, public_key, report, require_archive, reserve, restore


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_subparsers(dest='action',required=True)
    prepare=actions.add_parser('prepare',help='Reserve budget on Oracle before clicking Start in the RunPod console')
    prepare.add_argument('--minutes',type=int,choices=DURATIONS,default=180)
    complete=actions.add_parser('restore',help='Start a private transfer to the enrolled pod')
    complete.add_argument('--request',required=True)
    complete.add_argument('--host',required=True)
    complete.add_argument('--port',required=True,type=int)
    complete.add_argument('--host-key',required=True)
    for sub in (prepare,complete):
        sub.add_argument('--project',choices=('coast','microphone'),default='coast')
    actions.add_parser('status')
    args=parser.parse_args()
    os.umask(0o077)
    folder=ARCHIVE/'runtime-leases-10usd'
    if args.action=='status':
        print(json.dumps(report(folder)))
    elif args.action=='prepare':
        require_archive(args.project)
        key=public_key(IDENTITY.with_suffix('.pub').read_text())
        shell=(Path(__file__).parent/'arm.sh').read_text()
        now=int(time.time())
        request=str(time.time_ns())
        deadline=reserve(folder,request,args.minutes,now)
        change_lease(folder,request,'claim')
        print(f'Lease {request} · ends {time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(deadline))}')
        print(f'Open RunPod My Pods, select {POD}, verify one A40 at up to $0.80/h and disk 240 GB, then Start.')
        print('In the web terminal of that exact pod, run this public enrollment and shutdown command:')
        print(shlex.join(['bash','-c',shell,'worldifact',POD,str(deadline),key]))
        print(f'On Oracle run console_restore.py restore --request {request} --project {args.project} '
              '--host HOST --port PORT --host-key "PUBLIC HOST KEY"')
    else:
        restore(folder,args)


if __name__=='__main__':
    main()
