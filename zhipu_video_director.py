"""
AI Video Director Skill
========================
基于智谱 CogVideoX API 的多机位图生视频导演工具。
解决单镜头叙事不足、产品变形、超时阻塞三大痛点。

核心工作流:
    1. 并发提交 3 个分镜任务（全员带同一首帧）
    2. 异步非阻塞，立即返回 task_id
    3. 按需单次查询，统一交付结果

适用平台:
    OpenClaw / Kimi / Dify / 任何支持 Python 代码执行的 Agent 环境

作者: Kimi Claw × 冯雯
版本: 1.0.0
"""

import json
import base64
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import requests
except ImportError:
    raise ImportError(
        "`requests` 库未安装。在沙盒环境中执行:\n"
        "  pip install requests --quiet\n"
        "或在系统提示中让 Agent 先安装依赖。"
    )


# ───────────────────────────────────────────────
# 常量
# ───────────────────────────────────────────────
ZHIPU_VIDEO_API = "https://open.bigmodel.cn/api/paas/v4/videos/generations"
ZHIPU_RESULT_API = "https://open.bigmodel.cn/api/paas/v4/async-result/{task_id}"
MODEL_NAME = "cogvideox-3"  # 智谱当前可用版本
DEFAULT_TIMEOUT = 60        # POST 提交超时
POLL_TIMEOUT = 30           # GET 查询超时


# ───────────────────────────────────────────────
# 内置 Prompt 模板（LLM 自动扩写用）
# ───────────────────────────────────────────────
SHOT_TEMPLATES = {
    1: {
        "shot_type": "establishing",
        "camera_move": "zoom_out",
        "instruction": (
            "Slow zoom out from extreme close-up of the product, "
            "camera gradually pulling back to reveal the surrounding "
            "work environment or conference room. Warm ambient lighting, "
            "shallow depth of field transitioning to wide focus. "
            "Cinematic establishing shot. 5 seconds, 4K quality."
        ),
    },
    2: {
        "shot_type": "macro_feature",
        "camera_move": "zoom_in",
        "instruction": (
            "Static macro close-up of the product surface, "
            "camera slowly pushing in with shallow depth of field. "
            "The product begins glowing with soft pulsing light, "
            "holographic data streams and glowing interface elements "
            "emerge and float above the surface. Cool ambient tech lighting. "
            "Premium product magic moment. 5 seconds, 4K quality."
        ),
    },
    3: {
        "shot_type": "reveal_result",
        "camera_move": "pan_right_or_tilt_up",
        "instruction": (
            "Slow pan right (or tilt up) from the product resting on a surface, "
            "camera gliding smoothly toward a laptop screen, smartphone, "
            "or human hands showing the final result. Warm ambient lighting, "
            "clean corporate tech aesthetic. 5 seconds, 4K quality."
        ),
    },
}


def _encode_image_to_data_uri(image_path: str) -> str:
    """
    将本地图片文件编码为 Data URI (base64)。

    Args:
        image_path: 本地图片的绝对路径或相对路径。

    Returns:
        data:image/png;base64,... 或 data:image/jpeg;base64,... 格式的字符串。

    Raises:
        FileNotFoundError: 图片文件不存在。
        ValueError: 图片格式不支持（非 png/jpeg/jpg）或超过 5MB。
    """
    import os

    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"图片文件不存在: {image_path}")

    ext = os.path.splitext(image_path)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise ValueError(f"不支持的图片格式: {ext}。仅支持 .png / .jpg / .jpeg")

    size_mb = os.path.getsize(image_path) / (1024 * 1024)
    if size_mb > 5:
        raise ValueError(f"图片过大: {size_mb:.2f}MB > 5MB 限制")

    mime = "image/png" if ext == ".png" else "image/jpeg"

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    return f"data:{mime};base64,{b64}"


def _generate_prompts(product_desc: str) -> List[str]:
    """
    根据产品描述自动生成 3 个分镜的英文 Prompt。

    内置 LLM 模板逻辑：将用户中文描述嵌入 3 种运镜模板中。

    Args:
        product_desc: 用户的产品中文描述，例如 "公务员佩戴的智能工牌"。

    Returns:
        包含 3 个英文 Prompt 的列表，顺序为:
        [镜头1 Zoom out, 镜头2 Macro Zoom in, 镜头3 Pan right]。
    """
    # 简单清洗：去除首尾空白，确保句子通顺
    desc = product_desc.strip()
    if not desc:
        desc = "the product"

    prompts = []
    for shot_id in (1, 2, 3):
        tpl = SHOT_TEMPLATES[shot_id]
        # 将产品描述嵌入模板
        # 策略：在模板前插入产品主体描述，后接运镜指令
        prompt = (
            f"{desc.capitalize()}. "
            f"{tpl['instruction']}"
        )
        prompts.append(prompt)

    return prompts


def submit_multi_shot_tasks(
    api_key: str,
    image_path: str,
    product_desc: str,
    max_workers: int = 3,
) -> Dict[str, any]:
    """
    动作一：批量提交 3 个分镜任务（绝不等待）。

    核心逻辑:
        1. 将本地图片转为 base64 Data URI
        2. 根据 product_desc 自动生成 3 个不同运镜的英文 Prompt
        3. 并发向智谱 API 提交 3 个 POST 请求（全员带同一 image_url）
        4. 拿到 task_id 后立即返回，不写 while 循环、不 sleep

    Args:
        api_key: 智谱开放平台 API Key (Bearer Token)。
        image_path: 本地产品图片路径（将被编码为 base64 Data URI）。
        product_desc: 产品中文描述，用于自动生成 Prompt。
        max_workers: 并发线程数，默认 3（与分镜数一致）。

    Returns:
        {
            "success": True/False,
            "task_ids": ["task_id_1", "task_id_2", "task_id_3"],
            "prompts": ["英文 prompt 1", "...2", "...3"],
            "image_data_uri": "data:image/...",
            "error": None 或 错误信息,
            "raw_responses": [{...}, {...}, {...}],  # 调试用
        }

    Raises:
        本函数内部捕获所有异常，不会抛出，通过返回字典的 error 字段传递。
    """
    result = {
        "success": False,
        "task_ids": [],
        "prompts": [],
        "image_data_uri": "",
        "error": None,
        "raw_responses": [],
    }

    try:
        # 1. 编码图片
        image_data_uri = _encode_image_to_data_uri(image_path)
        result["image_data_uri"] = image_data_uri
    except Exception as e:
        result["error"] = f"[图片编码失败] {type(e).__name__}: {e}"
        return result

    try:
        # 2. 生成 3 个 Prompt
        prompts = _generate_prompts(product_desc)
        result["prompts"] = prompts
    except Exception as e:
        result["error"] = f"[Prompt 生成失败] {type(e).__name__}: {e}"
        return result

    # 3. 构建请求参数
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    def _post_one(prompt: str) -> dict:
        """单条 POST 请求的包装（线程安全）。"""
        body = {
            "model": MODEL_NAME,
            "prompt": prompt,
            "image_url": image_data_uri,  # 全员带图！
        }
        try:
            resp = requests.post(
                ZHIPU_VIDEO_API,
                headers=headers,
                json=body,
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError as e:
            return {"__error": f"HTTP {e.response.status_code}: {e.response.text}"}
        except requests.exceptions.RequestException as e:
            return {"__error": f"RequestException: {e}"}
        except Exception as e:
            return {"__error": f"Unexpected: {type(e).__name__}: {e}"}

    # 4. 并发提交
    raw_responses = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_post_one, p): i for i, p in enumerate(prompts)}
            for future in as_completed(futures):
                idx = futures[future]
                data = future.result()
                raw_responses.append((idx, data))
    except Exception as e:
        result["error"] = f"[并发提交失败] {type(e).__name__}: {e}"
        return result

    # 按原始顺序排序
    raw_responses.sort(key=lambda x: x[0])
    result["raw_responses"] = [r[1] for r in raw_responses]

    # 5. 提取 task_id
    task_ids = []
    errors = []
    for idx, data in raw_responses:
        if "__error" in data:
            errors.append(f"分镜{idx+1}: {data['__error']}")
            task_ids.append(None)
        else:
            task_id = data.get("id") or data.get("task_id")
            if task_id:
                task_ids.append(task_id)
            else:
                errors.append(f"分镜{idx+1}: 响应中无 task_id，响应体: {json.dumps(data, ensure_ascii=False)}")
                task_ids.append(None)

    if errors:
        result["error"] = "[部分任务提交失败] " + "; ".join(errors)
        result["task_ids"] = task_ids
        return result

    result["success"] = True
    result["task_ids"] = task_ids
    return result


def check_video_status(
    api_key: str,
    task_ids: List[str],
) -> Dict[str, any]:
    """
    动作二：按需查询视频状态（只查询一次，绝对不循环）。

    遍历查询传入的 task_id 列表，每个只请求一次结果接口。

    Args:
        api_key: 智谱开放平台 API Key。
        task_ids: 由 submit_multi_shot_tasks 返回的 task_id 列表。

    Returns:
        {
            "success": True/False,
            "scenes": [
                {
                    "scene_id": 1,
                    "task_id": "...",
                    "status": "SUCCESS/PROCESSING/FAILED/ERROR",
                    "video_url": "https://..." or None,
                    "error": None 或 错误描述,
                },
                ...
            ],
            "all_done": True/False,   # 是否全部 SUCCESS
            "pending": [2, 3],        # 仍在渲染中的分镜编号（1-based）
        }

    Raises:
        内部捕获所有异常，通过返回字典传递。
    """
    result = {
        "success": False,
        "scenes": [],
        "all_done": False,
        "pending": [],
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
    }

    scenes = []
    all_done = True
    pending = []

    for idx, task_id in enumerate(task_ids, start=1):
        scene = {
            "scene_id": idx,
            "task_id": task_id,
            "status": "ERROR",
            "video_url": None,
            "error": None,
        }

        if not task_id:
            scene["status"] = "ERROR"
            scene["error"] = "task_id 为空（可能在提交阶段已失败）"
            scenes.append(scene)
            all_done = False
            continue

        try:
            url = ZHIPU_RESULT_API.format(task_id=task_id)
            resp = requests.get(url, headers=headers, timeout=POLL_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
        except requests.exceptions.RequestException as e:
            scene["status"] = "ERROR"
            scene["error"] = f"网络请求失败: {e}"
            scenes.append(scene)
            all_done = False
            continue
        except Exception as e:
            scene["status"] = "ERROR"
            scene["error"] = f"解析失败: {type(e).__name__}: {e}"
            scenes.append(scene)
            all_done = False
            continue

        status = data.get("task_status") or data.get("status")
        scene["status"] = status

        if status == "SUCCESS":
            try:
                video_result = data.get("video_result", [])
                if video_result and isinstance(video_result, list) and len(video_result) > 0:
                    scene["video_url"] = video_result[0].get("url")
                else:
                    # 兼容其他字段位置
                    scene["video_url"] = data.get("url")
                if not scene["video_url"]:
                    scene["status"] = "ERROR"
                    scene["error"] = "SUCCESS 但无法提取 video_url"
                    all_done = False
            except Exception as e:
                scene["status"] = "ERROR"
                scene["error"] = f"提取 URL 失败: {e}"
                all_done = False
        elif status == "PROCESSING":
            all_done = False
            pending.append(idx)
        elif status == "FAILED":
            scene["error"] = data.get("error") or data.get("message") or "未知失败原因"
            all_done = False
        else:
            scene["error"] = f"未知状态: {status}"
            all_done = False

        scenes.append(scene)

    result["scenes"] = scenes
    result["all_done"] = all_done
    result["pending"] = pending
    result["success"] = True  # 查询动作本身成功执行
    return result


def format_delivery_report(
    submit_result: Dict[str, any],
    check_result: Dict[str, any],
) -> str:
    """
    将提交结果和查询结果格式化为导演交付报告（Markdown 格式）。

    Args:
        submit_result: submit_multi_shot_tasks 的返回值。
        check_result: check_video_status 的返回值。

    Returns:
        Markdown 格式的交付报告字符串，可直接发送给用户。
    """
    lines = []
    lines.append("## 🎬 AI Video Director · 交付报告")
    lines.append("")

    if submit_result.get("error"):
        lines.append(f"⚠️ **提交阶段异常**: {submit_result['error']}")
        lines.append("")
        return "\n".join(lines)

    task_ids = submit_result.get("task_ids", [])
    prompts = submit_result.get("prompts", [])

    lines.append("### 📋 任务单号")
    for i, tid in enumerate(task_ids, start=1):
        lines.append(f"- 分镜{i}: `{tid or 'N/A'}`")
    lines.append("")

    lines.append("### 🎥 分镜 Prompt 记录")
    for i, p in enumerate(prompts, start=1):
        move = SHOT_TEMPLATES[i]["camera_move"].replace("_", " ").upper()
        lines.append(f"**分镜{i} ({move})**")
        lines.append(f"> {p}")
        lines.append("")

    lines.append("### 📹 渲染状态")
    scenes = check_result.get("scenes", [])
    for s in scenes:
        sid = s["scene_id"]
        status = s["status"]
        url = s.get("video_url")
        err = s.get("error")

        emoji = "✅" if status == "SUCCESS" else "⏳" if status == "PROCESSING" else "❌"
        lines.append(f"{emoji} **分镜{sid}** · 状态: `{status}`")
        if url:
            lines.append(f"   视频链接: [{url[:60]}...]({url})")
        if err:
            lines.append(f"   错误: {err}")
        lines.append("")

    if check_result.get("all_done"):
        lines.append("🎉 **所有分镜渲染完成，可统一交付！**")
    else:
        pending = check_result.get("pending", [])
        if pending:
            lines.append(f"⏳ 分镜 {pending} 仍在渲染中，请稍后再次查询。")

    return "\n".join(lines)


# ───────────────────────────────────────────────
# 命令行测试入口（可选）
# ───────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 4:
        print("用法: python zhipu_video_director.py <API_KEY> <图片路径> <产品描述>")
        print("示例: python zhipu_video_director.py xxx.yyy ./product.png '公务员智能工牌'")
        sys.exit(1)

    api_key = sys.argv[1]
    image_path = sys.argv[2]
    product_desc = sys.argv[3]

    print("=" * 60)
    print("【动作一】批量提交 3 个分镜任务...")
    submit = submit_multi_shot_tasks(api_key, image_path, product_desc)

    if submit["error"]:
        print(f"❌ 提交失败: {submit['error']}")
        sys.exit(1)

    print(f"✅ 提交成功！task_ids: {submit['task_ids']}")
    print("\n【提示】请等待 3 分钟后再次运行脚本进行查询。")
    print(f"  python zhipu_video_director.py {api_key} QUERY {json.dumps(submit['task_ids'])}")
