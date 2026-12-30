"""Known chunk identifiers and containers for the PC stream layouts."""

CHUNK_NAMES = {
    1: "Struct", 2: "String", 3: "Extension", 6: "Texture",
    7: "Material", 8: "Material List", 14: "Frame List", 15: "Geometry",
    16: "Clump", 20: "Atomic", 21: "Texture Native",
    22: "Texture Dictionary", 24: "Image", 26: "Geometry List",
    27: "Animation Anim", 31: "Right to Render", 35: "PI Texture Dictionary",
    43: "UV Animation Dictionary", 261: "Morph PLG", 264: "Animation PLG",
    270: "Bone PLG", 278: "Skin PLG", 286: "HAnim PLG",
    287: "User Data PLG", 288: "Material Effects PLG", 290: "Delta Morph PLG",
    309: "UV Animation PLG", 1294: "Bin Mesh PLG", 1296: "Native Data PLG",
    39056126: "Frame Name PLG",
}

# These payloads contain sequences of chunk headers in the supported layouts.
# Structs, strings and plugin payloads remain opaque even if their bytes resemble headers.
CONTAINERS = frozenset({3, 6, 7, 8, 14, 15, 16, 20, 21, 22, 26, 43})
