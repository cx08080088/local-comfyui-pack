# 自动纠偏补丁说明

打完后：**选错文本编码器 / VAE 也能跑通**，日志会打印纠正提示。

## 它做什么

| 错配 | 自动纠正 |
|---|---|
| 文本编码器选错（例：Z-Image 配了 `qwen3vl_8b`） | 按 CLIPLoader 的 `type` 自动换成该家族正确权重 |
| VAE 选错（例：Z-Image 配了 qwen_image 的 VAE） | 解码报 channels 错时按家族自动换正确 VAE 并重试 |

家族判定以 `CLIPLoader` 的 `type` 字段为准：

| `type` | 家族 |
|---|---|
| `lumina2` | z_image |
| `qwen_image` | qwen_image |
| `wan` | wan |

## 用法

```bash
# 1. 备份原始 nodes.py（首次）
cp /path/to/ComfyUI/nodes.py /path/to/ComfyUI/nodes.py.pristine

# 2. 打补丁
python3 patches/patch_auto_pair_v3.py
```

补丁会从 pristine 备份恢复后再打，**可重复执行**（幂等）。

## ⚠️ 三个必须知道的事

1. **ComfyUI 升级会覆盖补丁** → 升级后重跑一次脚本
2. 这是**保险丝，不是解药**：正解永远按配套速查表选对
3. 自动纠偏只处理"家族选错"，不处理量化档超显存、不处理采样参数错误

## 日志判读

打补丁后若选错，日志出现纠正提示行（指明原选择与实际替换成的权重），据此就能定位下拉框该选哪个。
