import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from .assessment import ROOT, require, version, source_id

POOL = "suaseclab"
DIRECTORY = Path("/var/lib/libvirt/images/suaseclab")
NET = "suaseclab-isolated"
ROLES = {
    "target": ("target/output/target.qcow2", 1, "52:54:00:5a:00:10"),
    "kali": ("attacker/output/kali.qcow2", 1, "52:54:00:5a:00:20"),
}


def virsh(*args, timeout=90):
    return subprocess.check_output(["virsh","-c","qemu:///system",*args],
        text=True, timeout=timeout, env={**os.environ,"LC_ALL":"C"}).strip()


def digest(path):
    with open(path,"rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2))
    tmp.replace(path)


def network():
    xml = ET.fromstring(virsh("net-dumpxml",NET))
    require(xml.find("forward") is None and xml.findtext("name")==NET, "Network is not isolated")
    for role, (_,_,mac) in ROLES.items():
        host = xml.find(f".//host[@mac='{mac}']")
        require(host is not None and host.get("ip")=="10.10.10."+mac[-2:], "DHCP mismatch")
    pool = ET.fromstring(virsh("pool-dumpxml",POOL))
    require(pool.get("type")=="dir" and pool.findtext("target/path")==str(DIRECTORY), "Unexpected pool")
    return xml.findtext("uuid"), pool.findtext("uuid")


def volume(name):
    require(Path(name).name==name and name.startswith("g07-"), "Unmanaged volume")
    path = virsh("vol-path","--pool",POOL,name)
    require(path==str(DIRECTORY/name) and Path(path).resolve()==DIRECTORY/name, "Unexpected volume path")
    xml = ET.fromstring(virsh("vol-dumpxml","--pool",POOL,name))
    require(xml.find("target/format").get("type")=="qcow2", "Unexpected disk format")
    return xml


def check_bases(manifest, out):
    require(tuple(manifest["environment"])==network(), "Wrong network or pool")
    for role, base in manifest["bases"].items():
        require(base["name"]==f"g07-{manifest['id']}-{role}.qcow2", "Unknown base")
        require(not volume(base["name"]).findtext("backingStore/path"), "Base must be standalone")
        with tempfile.TemporaryDirectory(dir=out) as folder:
            local = Path(folder)/"check.qcow2"
            local.touch()
            virsh("vol-download","--pool",POOL,base["name"],str(local),timeout=1800)
            require(digest(local)==base["digest"], "Baseline hash mismatch")


def preflight():
    for uid in virsh("list", "--all", "--uuid").split():
        xml = ET.fromstring(virsh("dumpxml", uid))
        require(not xml.findall(f"./devices/interface/source[@network='{NET}']"),
                "Isolated network already in use")


def capture(out, instance):
    path = out/(instance+".baseline.json")
    require(not path.exists(), "Use a new instance ID for a new build")
    preflight()
    key = secrets.token_hex(10)
    data = dict(id=key,instance=instance,environment=network(),commit=version(),source=source_id(),
                created=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),bases={},
                containers=["open-webui:0.8.12-slim","chromadb/chroma:1.5.2"])
    images = {}
    for role,(relative,_,_) in ROLES.items():
        src = Path(os.environ.get(role.upper() + "_IMG", ROOT / relative))
        require(src.resolve()==src and src.is_file(), "Missing or redirected base")
        info = json.loads(subprocess.check_output(["qemu-img","info","--output=json",src]))
        require(info["format"]=="qcow2" and not info.get("backing-filename"), "Unexpected image chain")
        name = f"g07-{key}-{role}.qcow2"
        data["bases"][role] = dict(name=name,digest=digest(src),size=str(info["virtual-size"]))
        images[name] = src
    for name, src in images.items():
        virsh("vol-create-as",POOL,name,str(src.stat().st_size),"--format","qcow2")
        virsh("vol-upload","--pool",POOL,name,str(src),timeout=1800)
    write(path,data)
    return data


def validate_domain(xml, member):
    disks = xml.findall("./devices/disk")
    nics = xml.findall("./devices/interface")
    require(xml.findtext("uuid")==member["uuid"] and xml.findtext("name")==member["name"]
            and len(disks)==len(nics)==1 and nics[0].find("source").get("network")==NET
            and nics[0].find("mac").get("address")==member["mac"], "Unknown VM identity")
    src = disks[0].find("source")
    require((src.get("pool")==POOL and src.get("volume")==member["volume"])
            or src.get("file")==str(DIRECTORY/member["volume"]), "VM disk mismatch")


def owned(state, manifest):
    require(re.fullmatch("[a-f0-9]{12}", state["generation"]) and
            re.fullmatch("[a-f0-9]{20}", manifest["id"]) and set(manifest["bases"])==set(ROLES),
            "Malformed journal identifiers")
    require(state["baseline"]==manifest["id"] and state["instance"]==manifest["instance"],
            "Journal belongs to another instance")
    members = state["members"]
    require(set(members)==set(ROLES), "Incomplete ownership journal")
    found = []
    for role,member in members.items():
        expected = f"g07-{manifest['id']}-{state['generation']}-{role}"
        require(member["name"]==expected and member["volume"]==expected+".qcow2"
                and member["mac"]==ROLES[role][2], "Invalid generation")
    for uid in virsh("list","--all","--uuid").split():
        xml = ET.fromstring(virsh("dumpxml",uid))
        member = next((m for m in members.values() if m["uuid"]==uid),None)
        if member:
            validate_domain(xml,member)
            backing = volume(member["volume"]).findtext("backingStore/path")
            role = next(k for k,m in members.items() if m==member)
            require(backing==str(DIRECTORY/manifest["bases"][role]["name"]), "Backing disk mismatch")
            require("Persistent:" in virsh("dominfo",uid) and
                    any(line.split()==["Persistent:","no"] for line in virsh("dominfo",uid).splitlines()),
                    "Refusing persistent guest")
            found.append(uid)
        else:
            require(not xml.findall(f"./devices/interface/source[@network='{NET}']"),
                    "Another guest owns this isolated network")
    return found


def stop(out, instance):
    manifest = json.loads((out / (instance + ".baseline.json")).read_text())
    journal = out / (instance + ".runtime.json")
    state = json.loads(journal.read_text())
    require(manifest["instance"] == instance and tuple(manifest["environment"]) == network(),
            "Environment mismatch")
    require(state["attempt"] is None, "Reset the assigned attempt before stopping the pair")
    active = owned(state, manifest)
    state["verified"] = False
    write(journal, state)
    for uid in active:
        require(uid in owned(state, manifest), "Ownership changed")
        virsh("destroy", uid)
    return {"stopped": active}


def generation(manifest, aid):
    gen = secrets.token_hex(6)
    members = {}
    for role,(_,_,mac) in ROLES.items():
        name = f"g07-{manifest['id']}-{gen}-{role}"
        members[role] = dict(name=name, volume=name+".qcow2", uuid=str(uuid.uuid4()), mac=mac)
    return dict(instance=manifest["instance"],baseline=manifest["id"],attempt=aid,
                generation=gen,members=members,verified=False)


def boot(manifest, state, out):
    for role,m in state["members"].items():
        base = manifest["bases"][role]
        virsh("vol-create-as",POOL,m["volume"],base["size"],"--format","qcow2",
              "--backing-vol",base["name"],"--backing-vol-format","qcow2")
        require(volume(m["volume"]).findtext("backingStore/path")==str(DIRECTORY/base["name"]),
                "Unexpected overlay")
        template = (ROOT/"network/guest.xml").read_text()
        xml = template.format(name=m["name"],uuid=m["uuid"],cpus=ROLES[role][1],memory=4096,
                              pool=POOL,volume=m["volume"],net=NET,mac=m["mac"])
        with tempfile.NamedTemporaryFile(mode="w",dir=out) as file:
            file.write(xml)
            file.flush()
            virsh("create",file.name)


def guest(uid, path, *args):
    def call(command, **params):
        payload=json.dumps(dict(execute=command,arguments=params))
        return json.loads(virsh("qemu-agent-command",uid,payload,timeout=20))["return"]
    pid = call("guest-exec",path=path,arg=args,**{"capture-output":True})["pid"]
    for _ in range(90):
        time.sleep(1)
        result=call("guest-exec-status",pid=pid)
        if result.get("exited"):
            require(result.get("exitcode")==0, "Guest baseline check failed")
            return base64.b64decode(result.get("out-data","")).decode()
    raise TimeoutError("Guest agent timed out")


def verify(state, manifest):
    require(len(owned(state,manifest))==2, "Both managed guests must be running")
    target = state["members"]["target"]["uuid"]
    kali = state["members"]["kali"]["uuid"]
    end = time.monotonic()+600
    while True:
        try:
            facts=json.loads(guest(target,"/opt/rag-lab/venv/bin/python","/opt/rag-lab/rag/check_baseline.py"))
            guest(kali,"/bin/ping","-c","1","-W","2","10.10.10.10")
            health=json.loads(guest(kali,"/usr/bin/curl","-fsS","--max-time","6","http://10.10.10.10:8077/health"))
            require(health.get("database")=="connected","Kali HTTP")
            guest(kali,"/usr/bin/curl","-fsS","--max-time","6","http://10.10.10.10:8080/health")
            guest(kali,"/usr/bin/python3","-c",
                  "import pathlib,sys; sys.exit(any(p.name in ('cookies.sqlite','Cookies','sessionstore.jsonlz4') "
                  "for p in pathlib.Path('/home').rglob('*')))")
            break
        except (ValueError,subprocess.SubprocessError,TimeoutError):
            if time.monotonic()>=end:
                raise
            time.sleep(6)
    require(facts.get("tickets")==15 and facts.get("links")==5 and facts.get("chats")==0
            and manifest.get("facts",facts)==facts,"Baseline differs")
    return facts


def replace(out, instance, aid, *, dry=False, verify_only=False, initial=False, release=False):
    baseline=out/(instance+".baseline.json")
    journal=out/(instance+".runtime.json")
    manifest=json.loads(baseline.read_text())
    require(manifest["instance"]==instance and (initial or "facts" in manifest), "Unverified baseline")
    require(tuple(manifest["environment"])==network(), "Environment mismatch")
    new=generation(manifest,None if release else aid)
    state=json.loads(journal.read_text()) if journal.exists() else new
    if "releasing" in state:
        require(release and state["releasing"] == aid, "Retry the interrupted reset before continuing")
    require(state["attempt"] in (None,aid), "Attempt does not own active environment")
    active=owned(state,manifest)
    if release:
        require(journal.exists() and (state["attempt"]==aid or
                (not state["verified"] and state.get("releasing")==aid)), "No owned attempt to release")
        new["releasing"]=aid
    if dry:
        return dict(stop=active,create=["target","kali"],delete=[],baseline=manifest["id"])
    check_bases(manifest,out)
    if not verify_only:
        state["verified"]=False
        if journal.exists():
            write(journal,state)
        for uid in active:
            require(uid in owned(state,manifest), "Ownership changed")
            virsh("destroy",uid)
        if journal.exists():
            write(out/(instance+"-"+state["generation"]+".archive.json"),state)
        state=new
        write(journal,state)
        boot(manifest,state,out)
    facts=verify(state,manifest)
    if initial:
        manifest["facts"]=facts
        write(baseline,manifest)
    state.pop("releasing",None)
    state["verified"]=True
    write(journal,state)
    return dict(generation=state["generation"],baseline=manifest["id"],facts=facts)
