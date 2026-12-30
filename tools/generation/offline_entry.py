"""Local-only entry point for the reviewed TripoSR CLI."""
import ctypes as ct
import os, sys, runpy
from types import ModuleType
from pathlib import Path
import huggingface_hub
from PIL import Image
# CPU-only substitute for the pinned TripoSR isosurface module.
import mcubes
import torch

def marching_cubes(volume, level):
    vertices, triangles = mcubes.marching_cubes(volume.detach().cpu().numpy(), level)
    # PyMCubes returns array-axis coordinates. TripoSR reverses them downstream.
    return (
        torch.from_numpy(vertices[:, ::-1].copy()).to(dtype=torch.float32),
        torch.from_numpy(triangles.astype("int64")),
    )

def record_memory_peak():
    # Windows venv launches a separate interpreter from its redirector.
    class MemoryCounters(ct.Structure):
        _fields_ = [("size", ct.c_uint32), ("faults", ct.c_uint32),
                    ("peak", ct.c_size_t), ("other", ct.c_size_t * 7)]

    counters = MemoryCounters()
    counters.size = ct.sizeof(counters)
    get_process = ct.windll.kernel32.GetCurrentProcess
    get_process.restype = ct.c_void_p
    if ct.windll.psapi.GetProcessMemoryInfo(
        ct.c_void_p(get_process()), ct.byref(counters), counters.size
    ):
        Path("python-peak-working-set-bytes.txt").write_text(str(counters.peak), encoding="ascii")

def start_memory_guard():
    """Stop inference before it consumes the machine's RAM reserve."""
    import threading
    import time

    class Status(ct.Structure):
        _fields_ = [("length", ct.c_uint32), ("load", ct.c_uint32),
                    ("total", ct.c_uint64), ("available", ct.c_uint64),
                    ("other", ct.c_uint64 * 5)]

    reserve = int(os.environ["TRIPOSR_RAM_RESERVE"])
    status = Status()
    status.length = ct.sizeof(status)

    def monitor():
        while True:
            if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
                print("Memory guard could not query available physical RAM.", flush=True)
                os._exit(74)
            if status.available < reserve:
                print(f"Memory guard stopped inference: {status.available} bytes available, "
                      f"reserve {reserve} bytes.", flush=True)
                record_memory_peak()
                os._exit(75)
            time.sleep(0.2)

    threading.Thread(target=monitor, daemon=True).start()


def main():
    if "TRIPOSR_RAM_RESERVE" in os.environ:
        start_memory_guard()
    cpu_backend = ModuleType("torchmcubes")
    cpu_backend.marching_cubes = marching_cubes
    sys.modules["torchmcubes"] = cpu_backend
    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"

    script=Path(sys.argv[1])
    home=script.parent.parent
    def offline_config(repo_id,filename,**kwargs):
        if (repo_id,filename)!=("facebook/dino-vitb16","config.json"):
            raise RuntimeError("Unexpected remote resource")
        return str(home/"dino/config.json")
    huggingface_hub.hf_hub_download=offline_config
    if os.environ.get("TRIPOSR_MMAP_WEIGHTS") == "1":
        sys.path.insert(0, str(script.parent))
        from omegaconf import OmegaConf
        from tsr.system import TSR

        def from_local_pretrained(cls, pretrained_model_name_or_path, config_name, weight_name):
            weights = Path(pretrained_model_name_or_path).resolve()
            if weights != (home / "weights").resolve():
                raise RuntimeError("Unexpected checkpoint directory")
            config = OmegaConf.load(weights / config_name)
            OmegaConf.resolve(config)
            with torch.device("meta"):
                model = cls(config)
            state = torch.load(weights / weight_name, map_location="cpu",
                               mmap=True, weights_only=True)
            model.load_state_dict(state, strict=True, assign=True)
            tokenizer = model.image_tokenizer
            # The pinned tokenizer keeps these normalization buffers out of state_dict.
            tokenizer.image_mean = torch.tensor([.485, .456, .406]).reshape(1, 1, 3, 1, 1)
            tokenizer.image_std = torch.tensor([.229, .224, .225]).reshape(1, 1, 3, 1, 1)
            return model

        TSR.from_pretrained = classmethod(from_local_pretrained)
    with Image.open(sys.argv[2]) as pic:
        fg=pic.convert("RGBA")
        bg=Image.new("RGB",fg.size,(128,128,128))
        bg.paste(fg,mask=fg.getchannel("A"))
        bg.save("input.png")
    sys.argv=[str(script),str(Path("input.png").resolve()),*sys.argv[3:]]
    sys.path.insert(0,str(script.parent))
    try:
        runpy.run_path(str(script), run_name="__main__")
    finally:
        record_memory_peak()

if __name__ == '__main__':
    main()
