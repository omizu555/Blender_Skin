"""Skin C: 年齢と肌の色から、写実的な人の肌の材質を作る拡張機能。

biophys.py と params.py は bpy を使わないので、Blender の外のテストからも import できる。
"""
bl_info = {
    "name": "Skin C",
    "author": "o_mizu x Claude Code",
    "version": (0, 1, 0),
    "blender": (5, 2, 0),
    "location": "View3D > Sidebar > Skin C",
    "description": "年齢(子どもから高齢)と肌の色(色白から色黒)から、写実的な肌の材質を手続きで作る",
    "doc_url": "https://github.com/omizu555/Blender_Skin",
    "tracker_url": "https://github.com/omizu555/Blender_Skin/issues",
    "category": "Material",
}

try:
    import bpy  # noqa: F401
except ModuleNotFoundError:  # Blender の外(色の計算と規則のテスト)
    bpy = None

if bpy is not None:
    from .ui import register, unregister  # noqa: F401
