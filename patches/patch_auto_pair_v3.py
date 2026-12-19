#!/usr/bin/env python3
"""ComfyUI 核心补丁（合并版）：模型家族错配自动纠正

覆盖两类常见错配（78 服务器实测）：
  1) 文本编码器错配：Z-Image（需 2560 维 = qwen_3_4b）配了 Qwen3-VL-8B（4096 维）
     → RuntimeError: Given normalized_shape=[2560] ... but got input of size[1, 90, 4096]
  2) VAE 错配：Z-Image（16 通道 latent，需 ae.safetensors）配了 qwen_image VAE（需 64 通道）
     → RuntimeError: expected input[1, 16, 1, 128, 128] to have 64 channels, but got 16 channels

方案：
  · 家族判定：以 CLIPLoader 的 type 字段为唯一事实来源
    lumina2 → z_image，qwen_image → qwen_image，wan → wan
  · 文本编码器：按家族自动替换成正确权重（qwen_3_4b_* / qwen3vl_* / umt5_*）
  · VAE：解码报 channels 错误时，按家族自动换用正确 VAE 并重试
    z_image → ae.safetensors；qwen_image → qwen_image_2.1_vae_bf16.safetensors；wan → wan_2.1_vae.safetensors

备份：nodes.py.bak-autopair-v3（ComfyUI 升级会覆盖本补丁，需重打）
用法：先恢复 pristine（nodes.py.bak-autopair）再执行本脚本
"""
import shutil
import sys
from pathlib import Path

P = Path("/mnt/modeldisk/ComfyUI/nodes.py")
PRISTINE = Path("/mnt/modeldisk/ComfyUI/nodes.py.bak-autopair")
BAK = Path("/mnt/modeldisk/ComfyUI/nodes.py.bak-autopair-v3")

HELPER = '''
# ------------------------------------------------------------------
# [auto-pair-guard] 模型家族错配自动纠正
#   家族以 CLIPLoader 的 type 为准：lumina2→z_image / qwen_image→qwen_image / wan→wan
#   文本编码器：按家族自动换成正确权重
#   VAE：解码报 channels 错时，按家族自动换正确 VAE 并重试
# ------------------------------------------------------------------
_AUTO_PAIR_FAMILY = {"family": None}

_AUTO_PAIR_TEXENCODER = {
    "z_image": (("qwen_3_4b",), ["qwen_3_4b_fp8_mixed.safetensors", "qwen_3_4b.safetensors"]),
    "qwen_image": (("qwen3vl",), ["qwen3vl_8b_int8_convrot.safetensors"]),
    "wan": (("umt5",), ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]),
}

_AUTO_PAIR_VAE = {
    "z_image": "ae.safetensors",
    "qwen_image": "qwen_image_2.1_vae_bf16.safetensors",
    "wan": "wan_2.1_vae.safetensors",
}

_TYPE_TO_FAMILY = {"lumina2": "z_image", "qwen_image": "qwen_image", "wan": "wan"}


def _auto_pair_fix_clip(clip_name, clip_type):
    try:
        family = _TYPE_TO_FAMILY.get(clip_type)
        if family:
            _AUTO_PAIR_FAMILY["family"] = family
        rule = _AUTO_PAIR_TEXENCODER.get(family or clip_type)
        if not rule:
            return clip_name
        keywords, preferred = rule
        low = str(clip_name or "").lower()
        if any(k in low for k in keywords):
            return clip_name
        try:
            pool = folder_paths.get_filename_list("text_encoders")
        except Exception:
            pool = []
        chosen = None
        for cand in preferred:
            for f in pool:
                if f == cand or f.lower() == cand.lower():
                    chosen = f
                    break
            if chosen:
                break
        if chosen is None:
            for f in pool:
                if any(k in f.lower() for k in keywords):
                    chosen = f
                    break
        if chosen:
            print(f"[auto-pair-guard] ⚠ 文本编码器与模型家族不匹配：'{clip_name}' 不适用于 type='{clip_type}'，已自动切换为 '{chosen}'")
            return chosen
        print(f"[auto-pair-guard] ⚠ 文本编码器 '{clip_name}' 与 type='{clip_type}' 不匹配，且未找到 {keywords} 家族权重，请手动检查！")
        return clip_name
    except Exception as e:
        print(f"[auto-pair-guard] 文本编码器纠正逻辑异常（已忽略）：{e}")
        return clip_name


def _auto_pair_decode(vae, latent):
    try:
        return vae.decode(latent)
    except RuntimeError as e:
        msg = str(e)
        if "channel" not in msg.lower():
            raise
        family = _AUTO_PAIR_FAMILY.get("family")
        want = _AUTO_PAIR_VAE.get(family)
        cur = getattr(vae, "auto_pair_name", "")
        if not want or want == cur:
            print(f"[auto-pair-guard] ⚠ VAE 与 latent 家族不匹配（当前 VAE: {cur or '未知'}，家族: {family or '未知'}）：{msg}")
            raise
        try:
            alt = VAELoader().load_vae(want)[0]
        except Exception as e2:
            print(f"[auto-pair-guard] ⚠ 自动切换 VAE 失败（{want}）：{e2}")
            raise
        print(f"[auto-pair-guard] ✅ VAE 与 latent 家族不匹配：'{cur}' → 自动改用 '{want}'（家族 {family}）")
        return alt.decode(latent)


'''

OLD_DECODE = """        images = vae.decode(latent)
        if len(images.shape) == 5: #Combine batches"""

NEW_DECODE = """        images = _auto_pair_decode(vae, latent)
        if len(images.shape) == 5: #Combine batches"""

OLD_LOAD = """        vae = comfy.sd.VAE(sd=sd, metadata=metadata)
        vae.throw_exception_if_invalid()"""

NEW_LOAD = """        vae = comfy.sd.VAE(sd=sd, metadata=metadata)
        try:
            vae.auto_pair_name = vae_name
        except Exception:
            pass
        vae.throw_exception_if_invalid()"""

OLD_CLIP = """    def load_clip(self, clip_name, type="stable_diffusion", device="default"):
        clip_type = getattr(comfy.sd.CLIPType, type.upper(), comfy.sd.CLIPType.STABLE_DIFFUSION)
"""

NEW_CLIP = """    def load_clip(self, clip_name, type="stable_diffusion", device="default"):
        clip_name = _auto_pair_fix_clip(clip_name, type)
        clip_type = getattr(comfy.sd.CLIPType, type.upper(), comfy.sd.CLIPType.STABLE_DIFFUSION)
"""


def main():
    if not PRISTINE.exists():
        print("PRISTINE_BACKUP_MISSING:", PRISTINE)
        sys.exit(1)

    src = PRISTINE.read_text(encoding="utf-8")
    problems = []
    for name, pat in [("DECODE", OLD_DECODE), ("LOAD", OLD_LOAD), ("CLIP", OLD_CLIP)]:
        if pat not in src:
            problems.append(name)
    if "class VAEDecode:" not in src or "class CLIPLoader:" not in src:
        problems.append("MARKER")
    if problems:
        print("PATTERN_NOT_FOUND:", ",".join(problems))
        sys.exit(1)

    if not BAK.exists():
        shutil.copy2(P, BAK)

    src = src.replace(OLD_DECODE, NEW_DECODE, 1)
    src = src.replace(OLD_LOAD, NEW_LOAD, 1)
    src = src.replace(OLD_CLIP, NEW_CLIP, 1)
    src = src.replace("class VAEDecode:", HELPER + "class VAEDecode:", 1)
    P.write_text(src, encoding="utf-8")
    print("PATCHED(v3, consolidated), backup:", BAK)


if __name__ == "__main__":
    main()
