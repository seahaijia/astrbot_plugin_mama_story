"""visual_client.py 单元测试。

覆盖：正常调用透传、插件缺失/停用/版本不兼容、API 错误原样透传、
豆包冷却 COOLDOWN 原样透传、characters 参数校验，以及静态前缀块随机剧情闭环规则。
"""

from __future__ import annotations

import asyncio
import logging
import sys
import types
import unittest
from pathlib import Path


def setUpModule() -> None:
    # 异常路径测试会按设计打印 warning/exception traceback，测试期间静音以保持结果清晰。
    logging.disable(logging.CRITICAL)


def tearDownModule() -> None:
    logging.disable(logging.NOTSET)

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT.parent))

from astrbot_plugin_mama_story import visual_client  # noqa: E402
from astrbot_plugin_mama_story.visual_client import VisualClient  # noqa: E402


class FakeVisualAPI:
    """模拟妈妈多媒体的 VisualAPI 公共接口。"""

    VISUAL_API_VERSION = "1.1"

    def __init__(
        self,
        *,
        ready: bool = True,
        search_result=None,
        generate_result=None,
        generate_error: Exception | None = None,
        search_error: Exception | None = None,
    ) -> None:
        self.ready = ready
        self.search_result = [] if search_result is None else search_result
        self.generate_result = generate_result
        self.generate_error = generate_error
        self.search_error = search_error
        self.calls: list[tuple[str, dict]] = []

    def available(self) -> bool:
        return self.ready

    async def search_assets(self, keyword="", category="", tags=None, limit=10):
        self.calls.append(
            (
                "search_assets",
                {"keyword": keyword, "category": category, "tags": tags, "limit": limit},
            )
        )
        if self.search_error is not None:
            raise self.search_error
        return self.search_result

    async def generate_from_assets(
        self, prompt, image_ids=None, *, characters=None, request_id=None
    ):
        self.calls.append(
            (
                "generate_from_assets",
                {
                    "prompt": prompt,
                    "image_ids": image_ids,
                    "characters": characters,
                    "request_id": request_id,
                },
            )
        )
        if self.generate_error is not None:
            raise self.generate_error
        return self.generate_result


class FakeStar:
    def __init__(self, api) -> None:
        self.visual_api = api


class FakeMeta:
    def __init__(
        self,
        api,
        *,
        version: str = "1.1.0",
        activated: bool = True,
        enabled: bool | str = True,
    ) -> None:
        self.version = version
        self.activated = activated
        self.config = {"enabled": enabled}
        self.star_cls = FakeStar(api) if api is not None else None


class FakeContext:
    def __init__(self, meta, *, raises: Exception | None = None) -> None:
        self.meta = meta
        self.raises = raises
        self.looked_up: list[str] = []

    def get_registered_star(self, name: str):
        self.looked_up.append(name)
        if self.raises is not None:
            raise self.raises
        return self.meta


class VisualClientNormalCallTest(unittest.TestCase):
    """场景 1：正常调用。"""

    def test_request_visual_success_passthrough_and_search_assets(self):
        payload = {
            "api_version": "1.1",
            "success": True,
            "request_id": "req-ok-1",
            "image_path": "/tmp/out.png",
            "image_paths": ["/tmp/out.png"],
            "error_code": None,
            "error": None,
        }
        api = FakeVisualAPI(
            search_result=[{"image_id": "img_001", "description": "雨天窗边"}],
            generate_result=payload,
        )
        ctx = FakeContext(FakeMeta(api))
        client = VisualClient(ctx)

        self.assertTrue(client.available())
        self.assertEqual(ctx.looked_up, ["astrbot_plugin_mama_multimedia"])

        assets = asyncio.run(
            client.search_assets(keyword="雨天", category="场景", tags={"mood": ["安静"]}, limit=3)
        )
        self.assertEqual(assets, [{"image_id": "img_001", "description": "雨天窗边"}])
        self.assertEqual(
            api.calls[0],
            (
                "search_assets",
                {
                    "keyword": "雨天",
                    "category": "场景",
                    "tags": {"mood": ["安静"]},
                    "limit": 3,
                },
            ),
        )

        result = asyncio.run(
            client.request_visual(
                prompt="雨夜教室，苏知晚侧身看向窗外",
                characters="suzhiwan",
                image_ids=None,
                request_id="req-ok-1",
            )
        )
        # 成功结果原样返回（同一对象，不增删字段）
        self.assertIs(result, payload)
        self.assertTrue(result["success"])
        self.assertEqual(result["request_id"], "req-ok-1")
        self.assertEqual(result["image_paths"], ["/tmp/out.png"])
        self.assertEqual(
            api.calls[1],
            (
                "generate_from_assets",
                {
                    "prompt": "雨夜教室，苏知晚侧身看向窗外",
                    "image_ids": None,
                    "characters": "suzhiwan",
                    "request_id": "req-ok-1",
                },
            ),
        )

    def test_real_api_shape_with_module_level_version_constant(self):
        """真实 VisualAPI 的版本常量在模块级而非类属性上，也应判定兼容。"""
        module = types.ModuleType("_fake_visual_api_module")
        module.VISUAL_API_VERSION = "1.1"

        class ModuleConstAPI(FakeVisualAPI):
            pass

        ModuleConstAPI.__module__ = module.__name__
        ModuleConstAPI.VISUAL_API_VERSION = None  # 模拟类上无版本常量
        sys.modules[module.__name__] = module
        try:
            api = ModuleConstAPI(
                generate_result={"api_version": "1.1", "success": True, "request_id": "r"}
            )
            client = VisualClient(FakeContext(FakeMeta(api)))
            self.assertTrue(client.available())
            result = asyncio.run(
                client.request_visual(prompt="test", characters="gaga", request_id="r")
            )
            self.assertTrue(result["success"])
        finally:
            sys.modules.pop(module.__name__, None)


class VisualClientUnavailableTest(unittest.TestCase):
    """场景 2：插件缺失 / 停用 / 版本不兼容时安全降级。"""

    def test_plugin_missing_degrades_safely(self):
        client = VisualClient(FakeContext(None))
        self.assertFalse(client.available())
        self.assertEqual(asyncio.run(client.search_assets(keyword="x")), [])
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="req-miss")
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "MULTIMEDIA_UNAVAILABLE")
        self.assertIn("未加载", result["error"])
        self.assertEqual(result["request_id"], "req-miss")
        self.assertEqual(result["api_version"], "1.1")

    def test_lookup_exception_degrades_safely(self):
        client = VisualClient(FakeContext(None, raises=RuntimeError("registry down")))
        self.assertFalse(client.available())
        self.assertEqual(asyncio.run(client.search_assets()), [])
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="duo")
        )
        self.assertEqual(result["error_code"], "MULTIMEDIA_UNAVAILABLE")

    def test_disabled_or_incompatible_or_not_ready_degrades(self):
        class VersionlessAPI(FakeVisualAPI):
            pass

        VersionlessAPI.__module__ = "nonexistent_module_for_version_mismatch"
        VersionlessAPI.VISUAL_API_VERSION = None

        cases = [
            ("plugin config enabled=false", FakeMeta(FakeVisualAPI(), enabled=False)),
            ("plugin config enabled='0'", FakeMeta(FakeVisualAPI(), enabled="0")),
            ("star not activated", FakeMeta(FakeVisualAPI(), activated=False)),
            ("version 1.0 incompatible", FakeMeta(VersionlessAPI(), version="1.0.0")),
            ("api not ready", FakeMeta(FakeVisualAPI(ready=False))),
            ("star_cls missing visual_api", FakeMeta(None)),
        ]
        for label, meta in cases:
            with self.subTest(label=label):
                client = VisualClient(FakeContext(meta))
                self.assertFalse(client.available())
                self.assertEqual(asyncio.run(client.search_assets()), [])
                result = asyncio.run(
                    client.request_visual(prompt="场景", characters="gaga")
                )
                self.assertFalse(result["success"])
                self.assertEqual(result["error_code"], "MULTIMEDIA_UNAVAILABLE")
                if meta.star_cls is not None and meta.star_cls.visual_api is not None:
                    self.assertEqual(meta.star_cls.visual_api.calls, [])

    def test_api_class_without_version_attribute_but_meta_version_1_1(self):
        class NoVersionAPI(FakeVisualAPI):
            pass

        NoVersionAPI.__module__ = "nonexistent_module_for_version_fallback"
        NoVersionAPI.VISUAL_API_VERSION = None
        api = NoVersionAPI(
            generate_result={"api_version": "1.1", "success": True, "request_id": "r2"}
        )
        client = VisualClient(FakeContext(FakeMeta(api, version="1.1.0")))
        self.assertTrue(client.available())
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="r2")
        )
        self.assertTrue(result["success"])

    def test_search_assets_failure_returns_empty_and_exception_not_raised(self):
        api = FakeVisualAPI(search_error=RuntimeError("db locked"))
        client = VisualClient(FakeContext(FakeMeta(api)))
        self.assertTrue(client.available())
        self.assertEqual(asyncio.run(client.search_assets(keyword="x")), [])


class VisualClientApiErrorTest(unittest.TestCase):
    """场景 3：API 错误原样透传 / 异常折叠为错误信封。"""

    def test_api_error_error_code_and_error_passed_through_verbatim(self):
        error_payload = {
            "api_version": "1.1",
            "success": False,
            "request_id": "req-err-1",
            "error_code": "DOUBAO_UNAVAILABLE",
            "error": "无法从 AstrBot 获取豆包绘图插件。",
        }
        api = FakeVisualAPI(generate_result=error_payload)
        client = VisualClient(FakeContext(FakeMeta(api)))
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="req-err-1")
        )
        self.assertIs(result, error_payload)
        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "DOUBAO_UNAVAILABLE")
        self.assertEqual(result["error"], "无法从 AstrBot 获取豆包绘图插件。")
        self.assertEqual(result["request_id"], "req-err-1")

    def test_missing_assets_extra_fields_preserved(self):
        error_payload = {
            "api_version": "1.1",
            "success": False,
            "request_id": "req-missing",
            "error_code": "MISSING_ASSETS",
            "error": "以下图库素材不存在或不可用：img_x",
            "missing_assets": ["img_x"],
        }
        api = FakeVisualAPI(generate_result=error_payload)
        client = VisualClient(FakeContext(FakeMeta(api)))
        result = asyncio.run(
            client.request_visual(
                prompt="场景",
                characters="duo",
                image_ids=["img_x"],
                request_id="req-missing",
            )
        )
        self.assertIs(result, error_payload)
        self.assertEqual(result["missing_assets"], ["img_x"])

    def test_bridge_catches_api_exception(self):
        api = FakeVisualAPI(generate_error=RuntimeError("boom"))
        client = VisualClient(FakeContext(FakeMeta(api)))
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="req-boom")
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "VISUAL_BRIDGE_ERROR")
        self.assertIn("RuntimeError", result["error"])
        self.assertEqual(result["request_id"], "req-boom")

    def test_non_dict_result_becomes_invalid_result(self):
        api = FakeVisualAPI(generate_result="not-a-dict")
        client = VisualClient(FakeContext(FakeMeta(api)))
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="req-bad")
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "INVALID_RESULT")


class VisualClientCooldownTest(unittest.TestCase):
    """场景 4：豆包全局冷却返回 COOLDOWN 时原样透传。"""

    def test_cooldown_passed_through_verbatim(self):
        cooldown_payload = {
            "api_version": "1.1",
            "success": False,
            "request_id": "req-cd-1",
            "error_code": "COOLDOWN",
            "error": "豆包绘图处于冷却中，请约 30 分钟后再试。",
        }
        api = FakeVisualAPI(generate_result=cooldown_payload)
        client = VisualClient(FakeContext(FakeMeta(api)))
        result = asyncio.run(
            client.request_visual(prompt="场景", characters="gaga", request_id="req-cd-1")
        )
        self.assertIs(result, cooldown_payload)
        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "COOLDOWN")
        self.assertEqual(result["error"], "豆包绘图处于冷却中，请约 30 分钟后再试。")
        # 冷却也应真实走过 visual_api，而不是桥接层伪造
        self.assertEqual(len(api.calls), 1)
        self.assertEqual(api.calls[0][0], "generate_from_assets")


class VisualClientCharacterValidationTest(unittest.TestCase):
    """场景 5：characters 只允许 gaga / suzhiwan / duo，不猜测不兜底。"""

    def test_invalid_characters_rejected_before_api_call(self):
        invalid_values = ["", "伽伽", "苏知晚", "双人", "both", "GAGA", " gaga", None, 123, ["gaga"]]
        for value in invalid_values:
            with self.subTest(characters=value):
                api = FakeVisualAPI(
                    generate_result={"success": True, "request_id": "never"}
                )
                client = VisualClient(FakeContext(FakeMeta(api)))
                result = asyncio.run(
                    client.request_visual(
                        prompt="场景", characters=value, request_id="req-char"
                    )
                )
                self.assertFalse(result["success"])
                self.assertEqual(result["error_code"], "INVALID_CHARACTERS")
                self.assertEqual(result["request_id"], "req-char")
                self.assertIn("gaga", result["error"])
                self.assertEqual(api.calls, [])

    def test_allowed_characters_forwarded_unchanged(self):
        for value in ("gaga", "suzhiwan", "duo"):
            with self.subTest(characters=value):
                api = FakeVisualAPI(
                    generate_result={"api_version": "1.1", "success": True, "request_id": "r"}
                )
                client = VisualClient(FakeContext(FakeMeta(api)))
                result = asyncio.run(
                    client.request_visual(prompt="场景", characters=value, request_id="r")
                )
                self.assertTrue(result["success"])
                self.assertEqual(api.calls[0][1]["characters"], value)


class StaticPrefixClosureRuleTest(unittest.TestCase):
    """提示词补丁：随机剧情闭环规则必须位于静态前缀块的故事规则中。"""

    def test_closure_rule_in_rules_provider_and_stable_prefix(self):
        from astrbot_plugin_mama_story.context_assembler import (
            DYNAMIC_TAIL_SECTIONS,
            STABLE_PREFIX_SECTIONS,
            RulesProvider,
        )

        items = RulesProvider().collect(None)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.section, "Rules")
        self.assertIn("必须在当前或下一轮直接交代对方身份、来意与关键内容", item.content)
        self.assertIn("推进到伽伽只需回应的具体节点", item.content)
        self.assertIn("严禁留白甩给用户续写", item.content)
        self.assertIn("严禁在同一动作/问句上复读", item.content)
        # 稳定前缀/动态尾巴拆分结构保持不变
        self.assertIn("Rules", STABLE_PREFIX_SECTIONS)
        self.assertEqual(STABLE_PREFIX_SECTIONS, ("Rules", "StableLore", "Summary"))
        self.assertEqual(
            DYNAMIC_TAIL_SECTIONS,
            ("PlotState", "Facts", "Lore", "RecentTurns", "Memory", "Candidates"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
