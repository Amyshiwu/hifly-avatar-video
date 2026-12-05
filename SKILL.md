---
name: hifly-avatar-video
description: 用用户的飞影数字人和 Fish Audio 克隆音，将文案或录音做成原背景、同步中文字幕、画面无水印的口播 MP4。用户要求用飞影、自己的数字人、十五视频素材或按现有成片效果出片时使用。
---

# 飞影数字人口播

## 默认成片

以用户确认的《静待落雪，静待春暖（无水印版）》为准。保留数字人原素材的背景、画幅和构图，使用原配音。画面元素仅增加底部居中的同步中文字幕，白字细黑边，按实际语句分行换字幕。对确认存在的画面水印作局部处理。默认采用纯口播，模板、标题卡、配图、贴纸、背景音乐和转场仅在用户明确要求时添加。

## 素材与制作

- 默认数字人是分组「十五」里的「十五-视频素材1」，`avatar` 为 `-Yoo_YIH6nc_ijN8n5gn1Q`。用 `list_avatars(kind=1)` 核对可用性。用户指定其他形象时优先遵循。无法明确匹配自有素材时请用户选定。
- 收到文案后，用用户的 Fish Audio 克隆音「年末祝福口播」按原稿生成配音。优先使用已连接的 Fish 工具，或在已登录的[音色页面](https://fish.audio/zh-CN/app/m/ec9e00709375459db2f7338a2bd86666/)点「使用语音」。用户提供成品录音时直接使用该录音。用户明确指定飞影音色时，先核对 `list_voices(kind=1)` 和数字人的 `voice`，再用 `create_video_by_tts` 生成纯口播，字幕仍按下方样式后期添加。
- 使用已授权的 `hifly` MCP。当前对话若未列出工具，用 `python3 scripts/hifly_mcp.py TOOL`，通过标准输入传入 JSON，脚本使用现有 Codex OAuth。提交前读取 `get_account_capabilities`。已有配音及有效的飞影 `file_id` 时直接复用。需上传时，将实际扩展名传给 `upload_material`，再向返回的 HTTPS `upload_url` PUT 文件原始字节，请求的 Content-Type 使用返回的 `content_type`。PUT 成功后才使用 `file_id`，上传请求无需 OAuth 凭证。
- 用 `create_video_by_audio` 传 `avatar` 和音频 `file_id` 生成原背景视频。明确要求模板包装时才考虑 `create_video_by_director`。获得 `task_id` 和 `task_type` 后，在当前对话每约 20 秒查询 `get_task_status`，最多跟进 1 小时。失败或超时说明原因或最后状态并保留任务 ID。遇到不明确的提交结果先核实状态，避免重复提交。
- 纯口播完成后，从状态返回的 `video_Url` 下载视频；未返回地址时，从同一账户的飞影作品管理下载对应作品。导演模式按返回的 `share_url` 交付。

## 字幕与交付

1. 按最终音轨的实际时间制作 UTF-8 SRT。优先用本地语音识别或对齐结果定时间，以用户原稿校正识别出的字词和标点。按停顿分短句，字幕通常一行，长句按语义断开。首尾抽查口播是否完整，避免字幕抢拍或晚退。
2. 用本技能中的 `python3 scripts/render_captioned_video.py INPUT.mp4 CAPTIONS.srt OUTPUT.mp4` 本地压入字幕。脚本按样片的白色黑体、细黑描边和底部位置渲染，沿用输入分辨率并复制音频流。若 720×1280 的画面确认有与样片一致的左上角水印，加 `--watermark 20,17,106,45`；位置、尺寸不同则根据取帧确定矩形。画面已干净时省略参数。
3. 抽查开头、中段和结尾的字幕及原水印区域，确认时长、画幅和音轨与渲染源匹配。将新 MP4 保存到桌面，用户指定位置时以本次要求为准。保留先前版本，提供新文件的绝对路径链接。

脚本默认使用本机黑体及缓存的 FFmpeg（`~/.cache/hifly-avatar-video/ffmpeg`），也可使用 PATH 里的 FFmpeg。换机器时可通过 `--ffmpeg` 指定支持 drawtext、delogo 和 libx264 的可执行文件，通过 `--font` 指定支持中文的黑体字体文件。
