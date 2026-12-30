"""Offline Windows 3D generation adapters. Use a fresh run directory."""
import argparse, ctypes as ct, hashlib, json, os, subprocess, time
from pathlib import Path

BASE=Path(os.environ.get("GTA_SA_TOOLKIT_LAB", Path.cwd())).resolve()
TOOLS=BASE/"Tools"
HOME=TOOLS/"TripoSR"
WORK=BASE/"Output/ExperimentosAtivos"
CHECKPOINT="429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee"

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def invoke(cmd,env,folder,label,stats):
    # Sample the Windows peak working-set counter while the child is alive.
    start=time.perf_counter()
    entry=stats[label]={}
    try:
        with (folder/(label+".log")).open("xb") as log:
            with subprocess.Popen(cmd,env=env,cwd=folder,stdout=log,stderr=subprocess.STDOUT) as proc:
                class Memory(ct.Structure):
                    _fields_ = [("size", ct.c_uint32), ("faults", ct.c_uint32),
                                ("peak", ct.c_size_t), ("other", ct.c_size_t * 7)]

                counters = Memory()
                counters.size = ct.sizeof(counters)
                peak = 0
                while True:
                    if ct.windll.psapi.GetProcessMemoryInfo(
                        ct.c_void_p(int(proc._handle)), ct.byref(counters), counters.size
                    ):
                        peak = max(peak, counters.peak)
                    try:
                        entry["exit"] = proc.wait(timeout=0.25)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                if peak:
                    entry["peak_working_set_bytes"] = peak
                else:
                    entry["memory_error"] = "No successful live sample"
                if entry["exit"]: raise RuntimeError(label+" failed, see log")
    finally:
        entry["seconds"]=time.perf_counter()-start

def triposr(src,run,args,env,stats):
    if src.suffix.lower()!=".png" or src.read_bytes()[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("prepared PNG required")
    py=HOME/"env/Scripts/python.exe"
    script=HOME/"source/run.py"
    weights=HOME/"weights"
    needed=[py,script,weights/"config.yaml",weights/"model.ckpt",HOME/"dino/config.json"]
    missing=[str(p) for p in needed if not p.is_file()]
    if missing: raise FileNotFoundError("Missing: "+", ".join(missing))
    if sha(weights/"model.ckpt")!=CHECKPOINT: raise ValueError("checkpoint SHA-256 mismatch")
    env.update(HF_HOME=str(HOME/"cache"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1",CUDA_VISIBLE_DEVICES="",OMP_NUM_THREADS="4",
               TORCH_HOME=str(HOME/"torch"),PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    # The pinned CLI skips creating the image subdirectory with --no-remove-bg.
    (run / "0").mkdir()
    try:
        invoke([py,Path(__file__).with_name("offline_entry.py").resolve(),script,src,"--device","cpu","--no-remove-bg","--mc-resolution",str(args.resolution),
                "--chunk-size",str(args.chunk),"--pretrained-model-name-or-path",weights,
                "--output-dir",run,"--model-save-format",args.format],env,run,"generation",stats)
    finally:
        peak_file = run / "python-peak-working-set-bytes.txt"
        generation = stats.get("generation")
        if generation is not None:
            generation.pop("peak_working_set_bytes", None)
            if peak_file.is_file():
                generation["peak_working_set_bytes"] = int(peak_file.read_text(encoding="ascii"))
                generation["memory_scope"] = "Python inference process"
                generation.pop("memory_error", None)
            else:
                generation["memory_error"] = "Inference process did not report its peak working set"
    return run/"0"/("mesh."+args.format)

def control(src,*unused):
    if src.suffix.lower() not in {".glb",".obj"}: raise ValueError("GLB/OBJ required")
    return src

BACKENDS={"triposr":triposr,"control":control}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("backend",choices=BACKENDS)
    p.add_argument("input",type=Path)
    p.add_argument("run",type=Path)
    p.add_argument("--resolution",type=int,choices=[64,96,128,192,256],default=96)
    p.add_argument("--chunk",type=int,choices=[512,1024,2048,4096],default=1024)
    p.add_argument("--format",choices=["glb","obj"],default="glb")
    a=p.parse_args()
    run=a.run.resolve()
    if WORK.resolve() not in run.parents: p.error("Use Output/ExperimentosAtivos")
    run.mkdir(parents=True,exist_ok=False)
    stats=dict(parameters=vars(a),status="failed")
    env=os.environ.copy()
    for k in ("PYTHONHOME","PYTHONPATH"): env.pop(k,None)
    try:
        src=a.input.resolve(strict=True)
        stats["input_sha256"]=sha(src)
        mesh=BACKENDS[a.backend](src,run,a,env,stats)
        stats["mesh_sha256"]=sha(mesh)
        root=Path(os.environ.get("GTA_SA_TOOLKIT_BLENDER_ROOT", TOOLS/"Blender-4.5.17")).resolve()
        env.update(BLENDER_USER_RESOURCES=str(root/"user"),TEMP=str(root/"tmp"),TMP=str(root/"tmp"))
        invoke([Path(os.environ.get("GTA_SA_TOOLKIT_BLENDER_EXE", root/"blender-4.5.17-windows-x64/blender.exe")).resolve(),"--offline-mode","-b","--factory-startup",
                "--disable-autoexec","--python-exit-code","1","-P",Path(__file__).with_name("blender_io.py").resolve(),
                "--",mesh,run],env,run,"import",stats)
        stats["status"]="ok"
    except Exception as exc:
        stats["error"]=str(exc)
        raise
    finally:
        (run/"run.json").write_text(json.dumps(stats,default=str,indent=2))
if __name__=="__main__": main()
