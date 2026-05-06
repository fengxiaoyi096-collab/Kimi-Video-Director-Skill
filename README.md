# 🎬 AI Video Director Skill

> **智谱 CogVideoX 多机位图生视频导演工具** —— 为 AI Agent 打造的电影级电商视频生成工作流。

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![API](https://img.shields.io/badge/API-智谱_CogVideoX-orange)
![Agent](https://img.shields.io/badge/Agent-OpenClaw%2FKimi%2FDify-purple)

---

## 💡 解决的核心痛点

### 痛点一：单镜头叙事不足
传统 AI 视频生成只能输出 **5~6 秒** 的单个镜头，无法讲述一个完整的产品故事。

> ❌ *"帮我生成一个智能工牌的视频"* → 得到一个 5 秒旋转展示，**没有情节**。

### 痛点二：多次请求产品变形
分别生成 3 个镜头再拼接？每次文生视频都会把产品形状、颜色、质感画得**完全不一样**。

> ❌ *镜头1是白色圆角* → *镜头2变成黑色方角* → *镜头3又成了银色椭圆*。根本无法剪辑。

### 痛点三：在线沙盒运行超时
Agent 平台（如 Kimi、Dify）的代码执行环境有 **120 秒超时限制**，传统的 `while True: time.sleep(10)` 轮询会直接被平台 kill。

> ❌ *"脚本运行中..."* → *平台提示超时，任务中断，视频石沉大海*。

---

## ✨ 核心工作流

我们提出 **"并发异步请求 + 同源首帧运镜法"** 三大原则：

### 原则 1：全员带图（产品绝对一致性）
3 个分镜请求**全部使用同一个 `image_url`**（你上传的产品图作为首帧）。

- 分镜 1：图生视频（Zoom out 交代环境）
- 分镜 2：图生视频（Macro zoom in 展示特效）
- 分镜 3：图生视频（Pan right 转移视线看结果）

**同一产品图 → 3 种不同运镜 → 产品外观零差异。**

### 原则 2：运镜分离法（叙事靠镜头语言）
因为 3 个视频的第一帧完全相同，我们通过**镜头运动**来讲故事：

| 分镜 | 运镜指令 | 叙事功能 |
|------|---------|---------|
| 镜头 1 | **Zoom out** 缓慢后拉 | 交代环境：从产品特写拉出会议室全景 |
| 镜头 2 | **Macro zoom in** 微距推进 | 展示功能：产品发光、全息投影、数据流转 |
| 镜头 3 | **Pan right / Tilt up** 平移上移 | 揭示结果：视线转移到屏幕/手机/人物手部 |

### 原则 3：异步非阻塞（突破沙盒超时）
将工作流拆分为**两个独立动作**，彻底消灭轮询循环：

```
用户说 "生成视频"
  ├─▶ 动作一：并发提交 3 个任务 → 返回 3 个 task_id → 立即结束
  └─▶ 用户等待 3 分钟后说 "查询状态"
        └─▶ 动作二：单次查询 3 个 task_id → 返回视频链接 → 立即结束
```

**零循环、零 sleep、零阻塞。**

---

## 🚀 安装与配置

### 环境要求

- Python 3.10+
- `requests` 库（标准沙盒通常已预装）

```bash
pip install requests
```

### Agent 平台配置

#### OpenClaw / Kimi

1. 将 `zhipu_video_director.py` 保存到 Agent 可访问的目录
2. 在 **Memory** 或 **Tools** 中记录你的智谱 API Key
3. 配置触发词：当用户说「生成视频」时，调用 `submit_multi_shot_tasks`
4. 配置触发词：当用户说「查询视频状态」时，调用 `check_video_status`

```python
from zhipu_video_director import submit_multi_shot_tasks, check_video_status

# 动作一：提交
result = submit_multi_shot_tasks(
    api_key="你的智谱Key",
    image_path="/path/to/product.png",
    product_desc="公务员佩戴的智能工牌",
)
# 返回 task_ids，立即回复用户

# 动作二：查询（用户 3 分钟后触发）
check = check_video_status(
    api_key="你的智谱Key",
    task_ids=result["task_ids"],
)
# 返回视频链接
```

#### Dify / 其他平台

- 将 `submit_multi_shot_tasks` 和 `check_video_status` 分别封装为 **两个独立 Code 节点**
- 节点 1（提交）：输出 `task_ids` 到会话变量
- 节点 2（查询）：读取会话变量中的 `task_ids`，输出视频链接

---

## 📖 使用示例

### 场景：为智能工牌生成 3 分镜宣传视频

**Step 1 — 用户发送产品图 + 描述**

> 👤 用户：[上传图片 smart_badge.png]
> 👤 用户："帮我生成一个宣传视频，产品是公务员佩戴的智能工牌，开会后自动整理纪要发给领导"

**Step 2 — Agent 执行动作一（提交）**

```python
submit = submit_multi_shot_tasks(
    api_key="85cc...",
    image_path="/tmp/smart_badge.png",
    product_desc="公务员佩戴的智能工牌，开会后自动整理纪要发给领导",
)
```

**Step 3 — Agent 立即回复用户**

> 🤖 Agent：
> 🎬 导演，您的 3 个分镜任务已提交成功！
> 请保留以下任务单号：
> - 分镜1（Zoom out 交代环境）：`20260506110358343a0f3498ba4dbe`
> - 分镜2（Macro zoom in 展示特效）：`20260506110358a8a826103ce94f9a`
> - 分镜3（Pan right 转移视线）：`20260506110358cac56b5a89314025`
> 请在 3 分钟后对我说「查询视频状态」。

**Step 4 — 3 分钟后，用户说查询**

> 👤 用户："查询视频状态"

**Step 5 — Agent 执行动作二（查询）**

```python
check = check_video_status(
    api_key="85cc...",
    task_ids=["20260506110358343a0f3498ba4dbe", "...", "..."],
)
```

**Step 6 — Agent 统一交付**

> 🤖 Agent：
> ✅ 所有分镜已渲染完成！
> 📹 分镜1 · 交代环境（Zoom out）：https://.../scene1.mp4
> 📹 分镜2 · 功能特效（Macro Zoom in）：https://.../scene2.mp4
> 📹 分镜3 · 转移视线（Pan right）：https://.../scene3.mp4

---

## 🛡️ 健壮性设计

| 防护点 | 实现方式 |
|--------|---------|
| **网络异常** | 每个请求独立 Try-Except，单点失败不影响其他分镜 |
| **图片校验** | 格式检查（png/jpg/jpeg）、大小限制（≤5MB）、文件存在性检查 |
| **响应兼容** | 自动处理 `id` / `task_id`、`task_status` / `status` 等多种字段名 |
| **URL 提取容错** | 优先 `video_result[0].url`，兼容 `url`、`data.url` 等变体 |
| **并发安全** | ThreadPoolExecutor 隔离线程，无共享状态竞争 |

---

## 📁 项目结构

```
ai-video-director/
├── zhipu_video_director.py    # 核心 Skill 代码（纯原生 Python）
├── README.md                   # 本文件
└── examples/
    └── smart_badge_demo.py     # 完整调用示例（可选）
```

---

## ⚙️ API 配置参考

### 智谱开放平台

1. 注册 [https://open.bigmodel.cn](https://open.bigmodel.cn)
2. 申请 `cogvideox-3` 模型权限
3. 获取 API Key（格式：`xxxx.yyyy`）
4. 注意：视频默认带水印，签署免责声明后可去水印

### 费用参考

- 单次调用约 ¥0.5~2（根据分辨率和时长）
- 3 分镜完整故事 ≈ ¥1.5~6

---

## 🤝 贡献指南

欢迎提交 Issue 和 PR！

**优先改进方向：**
- [ ] 支持 4K / 1080p 分辨率参数传入
- [ ] 支持更多运镜模板（Dolly in, Crane up, Orbit 等）
- [ ] 支持首尾帧生视频（CogVideoX-3 新能力）
- [ ] 自动视频拼接（FFmpeg 合并 3 个分镜为完整短片）
- [ ] 支持其他视频模型（Vidu, Pika, Runway 等）

---

## 📝 License

MIT License — 自由使用，开源共享。

---

## 🙏 致谢

本 Skill 由 **Kimi Claw** 与 **冯雯** 在真实业务场景中共同打磨而成。
特别感谢智谱 AI 提供的 CogVideoX 视频生成能力。

> *"同一产品图，三种运镜法，讲一个完整故事。"*
