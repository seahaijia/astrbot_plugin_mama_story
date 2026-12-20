# 妈妈的故事 v1.3.1 修改清单

## 版本与标识
- `metadata.yaml`：版本升至 1.3.1，更新 desc。
- `main.py`：`PLUGIN_VERSION = "1.3.1"`。
- `page_api.py`：文档串与接口返回 `version: 1.3.1`。
- `pages/story/app.js`：默认版本号回退值改为 1.3.1。
- `README.md`：当前版本 1.3.1，新增 v1.3.1 更新说明。

## 成长反思（`growth/service.py`）
- `_reflection_prompt` 改为「她提我批」：默认应提出提案（`change=true`），取消「不要为了迎合任何人而修改」等保守约束，取消证据门槛；新增情绪反应、相处方式、边界松动、认知变化、习惯细节、偏好执念等均可提炼为新增/补充/修正，可小改也可大改；只有确实没有任何可写线索时才允许 `change=false`。提案是否采纳仍由主人审批。
- 新增 `_reflection_history_text`：通过 `StoryStore.read_history_since` 读取最近最多 100 条记录（约 50 轮），单条约 500 字、总长约 16000 字，失败时回退 `view.recent_turns`。
- 摘要 `stale=true` 时在提示词中标注「（摘要已过期，仅作背景；请以最近剧情回合为准）」。
- 移除 `new_content` 短于原文 50% 直接拒绝的拦截；`change` 兼容布尔值与 `"false"/"0"/"no"` 字符串。
- 系统提示词由「人设反思器」改为「人设成长提案器」。

## 随机故事路线（`main.py`）
- `_improv_block_for`：标题改为「本轮随机故事路线（由苏知晚主导推进）」，要求苏知晚主动采取具体行动并把伽伽卷进来，禁止只写环境动静或抛出「谁啊/怎么办/你说呢」等把事件抛回给玩家；支持同一条路线跨轮继续推进，自然收尾可一句带过。
- `_refresh_improv_outline`：生成提示词改为输出 60～110 字完整路线（发生什么 → 苏知晚当场做出什么主动行动 → 要把局面带向哪里），明确禁止「电话响了/有人来访」这类半截事件，不预设伽伽反应。

## 前缀缓存拆分
- 未改动 `context_assembler.py` 的 `STABLE_PREFIX_SECTIONS` / `DYNAMIC_TAIL_SECTIONS` / `split_story_context`，未改动 `_inject_stable_story_prefix` 与 `tail_parts` 注入顺序；随机故事路线仍通过动态尾巴注入。

## 职责边界
- 随机故事路线完全由本故事插件的「即兴剧情大纲」生成与动态尾巴注入承担，不依赖记忆插件的临场空间或事件池。
- 本包不改动 `astrbot_plugin_mama_memory`；记忆插件保持原版 1.3.2。
