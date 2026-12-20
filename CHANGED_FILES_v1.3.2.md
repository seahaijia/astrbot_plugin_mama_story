# 妈妈的故事 v1.3.2 修改清单

## 版本与标识
- `metadata.yaml`：版本升至 1.3.2，更新 desc。
- `main.py`：`PLUGIN_VERSION = "1.3.2"`。
- `page_api.py`：文档串与接口返回 `version: 1.3.2`。
- `pages/story/app.js`：默认版本号回退值改为 1.3.2。
- `README.md`：当前版本 1.3.2，新增 v1.3.2 更新说明、配置表 `visual_bridge_enabled` 行、5.2 配图测试指令表。
- `_conf_schema.json`：新增 `visual_bridge_enabled`（`type: bool`，`default: false`）。

## 新增视觉桥接客户端（`visual_client.py`）
- `VISUAL_PLUGIN_NAME = "astrbot_plugin_mama_multimedia"`，`VISUAL_API_VERSION = "1.1"`，`ALLOWED_CHARACTERS = ("gaga", "suzhiwan", "duo")`。
- 通过 `context.get_registered_star("astrbot_plugin_mama_multimedia")` 惰性发现 `star_cls.visual_api`；检查插件 `activated`、配置 `enabled`、接口版本 `VISUAL_API_VERSION == "1.1"`（兼容类属性 / 实例属性 / 模块级常量 / 元数据 1.1.x）及 `search_assets` / `generate_from_assets` 可调用。
- `available() -> bool`：插件未加载、未启用、版本不兼容、图库未就绪或任意异常时返回 `False`，绝不阻断正常对话。
- `search_assets(keyword="", category="", tags=None, limit=6)`：调用 `visual_api.search_assets(...)`，不可用或失败返回 `[]`。
- `request_visual(prompt, characters, image_ids=None, request_id=None)`：校验 `characters` 仅允许 `gaga` / `suzhiwan` / `duo`（否则返回 `INVALID_CHARACTERS`，不调用底层）；调用 `visual_api.generate_from_assets(prompt, image_ids=..., characters=..., request_id=...)`；不可用返回 `MULTIMEDIA_UNAVAILABLE`；异常折叠为 `VISUAL_BRIDGE_ERROR`；非字典结果折叠为 `INVALID_RESULT`；其余成功 / `DOUBAO_UNAVAILABLE` / `COOLDOWN` / `MISSING_ASSETS` 等结果字典原样返回，不改写 `error_code` / `error`。
- 不导入多媒体、豆包绘图插件内部模块，不读写其数据库或私有属性。

## 可控配图入口（`main.py`）
- `initialize()` 创建 `self._visual = VisualClient(self.context)`；`terminate()` 释放引用；`get_status()` 增加 `visual_bridge_enabled` 与 `visual_bridge_available`。
- 新增 `visual_bridge_enabled` 总开关读取（`_visual_bridge_enabled()`，默认 `False`）。
- 新增管理员/测试命令 `/妈妈故事 配图测试 <伽伽|苏知晚|双人> <剧情描述>`：`伽伽→gaga`、`苏知晚→suzhiwan`、`双人→duo`（显式映射，不猜测）；走 `_handle_visual_test_command` → `VisualClient.request_visual`；仅验证链路，不写故事状态、不写长期记忆；关闭总开关时直接提示未开启、不发起请求；结果原样展示 `success / request_id / error_code / error / missing_assets` 等字段。
- 预留 `maybe_request_scene_visual(prompt, characters, *, image_ids=None, trigger="scene", request_id=None)`：仅在总开关开启、`visual_api` 可用且不在 30 分钟冷却（`_VISUAL_COOLDOWN_SECONDS = 1800`）时发起请求；未开启、未加载、冷却中（本地冷却或底层 `COOLDOWN`）静默记日志并返回 `None`；不抛异常、不写故事状态。该钩子为预留入口，未接入自动回合流程。
- `_help()` 增加视觉桥接与配图测试说明。

## 随机剧情闭环规则（`context_assembler.py` 静态前缀块）
- 在 `RulesProvider.collect` 的 `故事规则` 文本末尾追加：凡由苏知晚主动抛出的随机事件/突发状况（陌生来电、短信、敲门、偶遇等），必须在当前或下一轮直接交代对方身份、来意与关键内容，推进到伽伽只需回应的具体节点；严禁留白甩给用户续写，严禁在同一动作/问句上复读。
- `故事规则` 仍属于 `STABLE_PREFIX_SECTIONS = ("Rules", "StableLore", "Summary")`，随 `<!-- MAMA_STORY_PREFIX_BEGIN -->` 稳定前缀块写入 `system_prompt`；`DYNAMIC_TAIL_SECTIONS` 与 `split_story_context` 拆分结构未改动。

## 单元测试（`tests/test_visual_client.py`）
- 覆盖 5 类核心场景：正常调用与参数透传（含模块级版本常量形态）、插件缺失/停用/版本不兼容/未就绪安全降级、API 错误 `error_code` / `error` 原样透传与异常折叠、`COOLDOWN` 原样透传、`characters` 参数校验；另含静态前缀块闭环规则与拆分结构断言。
- 运行方式：在插件目录执行 `python -m unittest discover -s tests -v`（15 项全部通过）。

## 边界
- 未改动 `astrbot_plugin_mama_memory`、`astrbot_plugin_mama_multimedia`、`astrbot_plugin_doubao_painter` 三个插件。
- 未新增第二套事件引擎；未改动稳定前缀 / 动态尾巴拆分结构。
