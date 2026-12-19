# ComfyUI 出图不炸显存 · 配套包

> 8G 显存跑 1024×1024 出图 + 页面提速 5.8 倍，全套实测配置与补丁。
> 系列第三集配套仓库 · 第一集 [local-ai-smart-router](https://github.com/cx08080088/local-ai-smart-router) · 第二集 [local-llm-tuning](https://github.com/cx08080088/local-llm-tuning)

## 为什么需要这个

ComfyUI 社区教程基本都按 24G+ 显存写的。落到 8G/12G 消费卡，卡在三件事：

1. **量化档选错** → 权重塞不下，激活直接 OOM
2. **配套选错** → 扩散模型 / 文本编码器 / VAE 不同家族，维度对不上直接 `RuntimeError`
3. **页面加载慢** → 接口 JSON 2.75MB 裸传 + CDN 不缓存，打开一次 20 秒

这三件事全部有解，而且不用换卡。

## 实测数据（8G 显存 · RTX 4060）

| 组合 | 步数 | 出图耗时 | 说明 |
|---|---|---|---|
| **Z-Image Turbo** | 8 | **35~55 s / 张 @1024²** | 快速试稿主力 |
| Qwen-Image 2.1 | 25 | 137 s / 张 @1024² | 精修 + 图生图 |
| Wan2.2-I2V-A14B | 4 | 315 s / 片 @640²×81帧 | 图生视频（双段 MoE） |

页面提速（服务端改动，零外部依赖）：

| 项 | 改前 | 改后 |
|---|---|---|
| `object_info` 响应体 | 2.75 MB | **311 KB**（gzip） |
| 接口耗时 | 0.42 s | **0.234 s** |
| 公网首屏 | ~20 s | **3.47 s** |
| CDN 命中 | BYPASS | **HIT** |

量化档判定：

| 档位 | 文件 | 8G 卡 |
|---|---|---|
| Q3_K_XL | 3.4 GB | ✅ 稳妥档 |
| Q4_K_M | 3.9 GB | ✅ 能跑 |
| Q8_0 | 7.1 GB | ❌ 放不下激活 |

> 官方起步 12-16 GB。8G 跑 1024 不是"勉强能跑"，配合量化 + 文本编码器卸载到内存，落到与官方同一档。

## 快速开始

1. 读 [docs/配套速查表.md](docs/配套速查表.md) —— 三套组合的模型/编码器/VAE/采样参数一表抄走
2. 读 [docs/页面提速.md](docs/页面提速.md) —— 4 条服务端改动，含 systemd 参数与缓存中间件补丁
3. 用 [workflows/](workflows/) 里的工作流 JSON 直接导入，节点连线不用再摸索
4. （可选）打自动纠偏补丁：[patches/](patches/) —— 选错编码器/VAE 也能跑通

## 铁律一句话

**扩散模型、文本编码器、VAE 必须同一家。**

维度对照（报错时看这两个数）：

| 编码器 | 隐藏维度 | 家族 |
|---|---|---|
| `qwen3vl_8b_*` | 4096 | Qwen-Image |
| `qwen_3_4b_*` | 2560 | Z-Image |
| `umt5_xxl_*` | 4096（文本长度维度不同） | Wan2.2 |

典型报错与解读：

```
RuntimeError: given normalized_shape=[2560], expected input with shape [..., 2560],
              but got input of size[1, 90, 4096]
```

模型要 2560（Z-Image），你喂了 4096（Qwen3-VL-8B）→ `CLIPLoader` 选错文件。

## 节点连线速记

- **Z-Image**：`UNETLoader → ModelSamplingAuraFlow(shift=3, sampling=flow) → KSampler`，正负提示词两个 `CLIPTextEncode`（负向可留空）
- **Qwen-Image 图生图**：`TextEncodeQwenImage21` 参考图槽位键名是 **`images.image_1`**（dotted），其第 3 路输出（参考图尺寸 latent）接 KSampler 可防尺寸偏移
- **Wan2.2 MoE**：HighNoise 跑前半（`return_with_leftover_noise=enable`）→ LowNoise 跑后半（`add_noise=disable`）
- **显存不够**：`z_image_turbo_bf16` 用软链接指向 int8 权重；`qwen_3_4b` 指向 fp8 权重，模板不用改

## 目录

```
docs/配套速查表.md    三套组合 + 维度对照 + 软链接约定
docs/页面提速.md      根因拆解 + 4 条服务端改动 + Cloudflare 缓存规则
workflows/            可直接导入的工作流 JSON
patches/              自动纠偏补丁说明（选错也能跑通）
```

## 注意事项

- ComfyUI **升级会覆盖**缓存中间件与自动纠偏补丁，升级后需重新打（patches 内含恢复步骤）
- 权重体积大，仓库只放配置与补丁，模型文件请自行下载（GGUF / safetensors 按上表选档）
- 出图模型的**许可证**请先确认：部分模型限非商用

## 系列导航

| 集 | 主题 | 仓库 |
|---|---|---|
| EP1 | 老显卡给大模型当前台（分流提速 3.6×） | [local-ai-smart-router](https://github.com/cx08080088/local-ai-smart-router) |
| EP2 | 主力机调优实录（35→71 tok/s） | [local-llm-tuning](https://github.com/cx08080088/local-llm-tuning) |
| **EP3** | **ComfyUI 出图不炸显存（8G 卡）（本仓库）** | 本仓库 |
| EP4 | 自建聊天 APP | [freechat-selfhosted](https://github.com/cx08080088/freechat-selfhosted) |
| EP5 | 给老婆做的减脂 APP · 一套代码跑 5 端 | [chili-fatloss-app](https://github.com/cx08080088/chili-fatloss-app) |
| EP6 | 自托管文件盘，替代网盘 | [self-hosted-file-manager](https://github.com/cx08080088/self-hosted-file-manager) |
| EP7 | 律所数字化 · 线索到立案全流程 | [legal-assistant-stack](https://github.com/cx08080088/legal-assistant-stack) |
| EP8 | 闲鱼运营 · 自己当老板 | [xianyu-ops-lab](https://github.com/cx08080088/xianyu-ops-lab) |
| EP9 | 自己搭建私域直播平台 | [private-live-stack](https://github.com/cx08080088/private-live-stack) |
| EP10 | 灵貂网络 · 赋能企业 | [lynferret-enterprise](https://github.com/cx08080088/lynferret-enterprise) |

## License

[MIT](LICENSE) — 配置与补丁随便用，有用的话回来说一声就很高兴。
