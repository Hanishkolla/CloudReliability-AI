"""Optional Windows-only event-log investigation, aggregated fields only.

Read System events at critical/error/warning level; no event message, machine
name, user SID, paths, serials or data payloads are exported. No elevation.
"""
import json
import platform
import shutil
import subprocess

def event_query(hours:int=24,limit:int=300):
    if type(hours) is not int or type(limit) is not int or not 1<=hours<=168 or not 1<=limit<=1000:
        raise ValueError("hours 1..168; limit 1..1000")
    if platform.system()!="Windows":
        return {"available":False,"reason":"Windows Event Log requires Windows","groups":[]}
    exe=shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if not exe:
        return {"available":False,"reason":"PowerShell executable not found","groups":[]}
    # Only validated integers are interpolated. Provider and event ID are selected;
    # message text and identifying properties never leave PowerShell.
    command=f"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
try {{
  $events=@(Get-WinEvent -FilterHashtable @{{LogName='System';Level=1,2,3;StartTime=(Get-Date).AddHours(-{hours})}} -MaxEvents {limit})
}} catch {{
  if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {{ $events=@() }} else {{ throw }}
}}
$groups=@($events | Group-Object ProviderName,Id,Level | ForEach-Object {{
  [pscustomobject]@{{provider=[string]$_.Group[0].ProviderName;event_id=[int]$_.Group[0].Id;level=[int]$_.Group[0].Level;count=[int]$_.Count}}
}})
[pscustomobject]@{{sampled=$events.Count;groups=$groups}} | ConvertTo-Json -Depth 4 -Compress
"""
    try:
        result=subprocess.run([exe,"-NoProfile","-NonInteractive","-Command",command],
                              capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30,check=True)
        payload=json.loads(result.stdout)
        if not isinstance(payload,dict) or not isinstance(payload.get("groups"),list):
            raise ValueError("unexpected event output shape")
        groups=[]
        for row in payload["groups"]:
            if not isinstance(row,dict):
                raise ValueError("invalid event group")
            count=int(row["count"]);level=int(row["level"]);event_id=int(row["event_id"])
            if count<1 or level not in (1,2,3) or event_id<0:
                raise ValueError("invalid event data")
            groups.append({"provider":str(row["provider"])[:160],"event_id":event_id,"level":level,"count":count})
        sampled=int(payload["sampled"])
        if sampled>limit or sampled<0 or sum(g["count"] for g in groups)!=sampled:
            raise ValueError("inconsistent event counts")
        return {"available":True,"window_hours":hours,"sampled":sampled,"limit":limit,
                "limit_reached":sampled>=limit,"groups":sorted(groups,key=lambda g:-g["count"]),
                "note":"Severity counts identify investigation leads, not proof of hardware problems."}
    except (subprocess.SubprocessError,OSError,ValueError,KeyError,TypeError):
        return {"available":False,"reason":"Windows event query unavailable, denied, timed out or invalid","groups":[]}
