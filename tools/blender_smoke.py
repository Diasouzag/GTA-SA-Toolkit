"""Run inside Blender with --python. Does not save preferences or assets."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addon-module", required=True,
                        help="Installed DragonFF module identifier")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    import bpy

    if not bpy.app.background:
        raise RuntimeError("Expected Blender background mode")
    if getattr(bpy.app, "online_access", False):
        raise RuntimeError("Expected Blender offline mode")
    user_root = Path(os.environ["BLENDER_USER_RESOURCES"]).resolve()
    config = Path(bpy.utils.user_resource("CONFIG")).resolve()
    if not config.is_relative_to(user_root):
        raise RuntimeError(f"Unexpected Blender config location: {config}")
    result = bpy.ops.preferences.addon_enable(module=args.addon_module)
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not enable {args.addon_module}: {result}")

    operators = {
        "dff_import": bpy.ops.import_scene.dff,
        "txd_import": bpy.ops.import_scene.dff,
        "dff_export": bpy.ops.export_dff.scene,
        "txd_export": bpy.ops.scene.dragonff_txd_export,
    }
    for operator in operators.values():
        operator.get_rna_type()  # Raises if the operator is unregistered.

    project = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project))
    from dff_inspector import inspect_dff_stream
    from txd_inspector import inspect_txd_stream
    from pedestrian_validator import validate_reports
    from tests.test_dff_rigging import fixture, frames, mesh, skin
    from tests.test_txd_inspector import dictionary, native

    dff = inspect_dff_stream(BytesIO(fixture(skin() + mesh(), frames())))
    txd = inspect_txd_stream(BytesIO(dictionary(native("body"))))
    validation = validate_reports(dff, txd)
    if not validation.structurally_valid or not validation.complete:
        raise RuntimeError("Synthetic validator integration failed")
    print(json.dumps({"blender": bpy.app.version_string, "background": bpy.app.background,
                      "python": sys.version.split()[0], "config": str(config),
                      "offline": not getattr(bpy.app, "online_access", False),
                      "addon": args.addon_module, "operators": list(operators),
                      "synthetic_validation": "passed"}))


if __name__ == "__main__":
    main()
