"""Story → 妈妈多媒体（astrbot_plugin_mama_multimedia）视觉联动桥接客户端。

只通过 AstrBot 的插件注册信息读取 ``plugin.visual_api``（公共接口），
不导入多媒体 / 豆包绘图插件的内部模块，不直接操作它们的数据库或私有属性。
所有不可用、异常、冷却与素材缺失都不抛给对话层：要么安全降级，要么原样
透传底层返回的 ``error_code`` / ``error``。
"""

from __future__ import annotations

import logging
import sys
from typing import Any

LOGGER = logging.getLogger(__name__)

VISUAL_PLUGIN_NAME = "astrbot_plugin_mama_multimedia"
VISUAL_API_VERSION = "1.1"
ALLOWED_CHARACTERS: tuple[str, ...] = ("gaga", "suzhiwan", "duo")
_ALLOWED_CHARACTER_SET = frozenset(ALLOWED_CHARACTERS)


def _error_result(
    error_code: str,
    error: str,
    *,
    request_id: str | None = None,
) -> dict[str, Any]:
    return {
        "api_version": VISUAL_API_VERSION,
        "success": False,
        "request_id": request_id,
        "error_code": error_code,
        "error": error,
    }


def _truthy_enabled(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


class VisualClient:
    """妈妈多媒体 visual_api 的窄桥接：发现、版本检查、透传调用。"""

    def __init__(self, context: Any) -> None:
        self.context = context

    # ---------- discovery / version ----------
    def _discover_api(self) -> Any | None:
        """安全发现 visual_api；任何异常/不兼容都返回 None。"""
        try:
            getter = getattr(self.context, "get_registered_star", None)
            if not callable(getter):
                return None
            meta = getter(VISUAL_PLUGIN_NAME)
        except Exception:
            LOGGER.warning("Visual plugin lookup failed", exc_info=True)
            return None
        if meta is None:
            return None

        # AstrBot 停用插件时 activated=False（star_cls 可能保留但不可调用）。
        try:
            if getattr(meta, "activated", True) is False:
                return None
        except Exception:
            return None

        # 插件配置总开关 enabled=false 时也视为未启用（仅公共配置，不碰私有属性）。
        config = getattr(meta, "config", None)
        if config is not None:
            try:
                raw_enabled = config.get("enabled", True) if hasattr(config, "get") else True
            except Exception:
                raw_enabled = True
            if raw_enabled is not None and not _truthy_enabled(raw_enabled):
                return None

        star_cls = getattr(meta, "star_cls", None)
        if star_cls is None:
            return None
        try:
            api = getattr(star_cls, "visual_api", None)
        except Exception:
            LOGGER.warning("Visual api property lookup failed", exc_info=True)
            return None
        if api is None:
            return None
        if not self._api_version_compatible(api, meta):
            return None
        if not callable(getattr(api, "search_assets", None)):
            return None
        if not callable(getattr(api, "generate_from_assets", None)):
            return None
        return api

    @staticmethod
    def _api_version_compatible(api: Any, meta: Any) -> bool:
        """要求 VISUAL_API_VERSION == '1.1'；不猜测、不接受旧/未知接口。"""
        api_version: Any = getattr(api, "VISUAL_API_VERSION", None)
        if api_version is None:
            api_version = getattr(api, "api_version", None)
        if api_version is None:
            module = sys.modules.get(str(getattr(type(api), "__module__", "") or ""))
            if module is not None:
                api_version = getattr(module, "VISUAL_API_VERSION", None)
        if api_version is not None:
            return str(api_version).strip() == VISUAL_API_VERSION

        # 兜底：接口对象没有版本常量时，只接受插件元数据 version 1.1.x。
        meta_version = str(getattr(meta, "version", "") or "").strip()
        return meta_version == VISUAL_API_VERSION or meta_version.startswith(
            VISUAL_API_VERSION + "."
        )

    def _api_ready(self, api: Any) -> bool:
        check = getattr(api, "available", None)
        if not callable(check):
            return True
        try:
            return bool(check())
        except Exception:
            LOGGER.warning("Visual api availability check failed", exc_info=True)
            return False

    def available(self) -> bool:
        """插件未加载、未启用、图库未就绪或接口版本不兼容时返回 False。"""
        try:
            api = self._discover_api()
            if api is None:
                return False
            return self._api_ready(api)
        except Exception:
            LOGGER.warning("Visual client availability check failed", exc_info=True)
            return False

    # ---------- public bridge methods ----------
    async def search_assets(
        self,
        keyword: str = "",
        category: str = "",
        tags: dict[str, list[str]] | None = None,
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        """检索图库素材；不可用或失败安全降级为空列表（不阻断对话）。"""
        api = self._discover_api()
        if api is None or not self._api_ready(api):
            LOGGER.info("Visual asset search skipped: multimedia visual_api unavailable")
            return []
        try:
            result = await api.search_assets(
                keyword=keyword,
                category=category,
                tags=tags,
                limit=limit,
            )
        except Exception:
            LOGGER.warning("Visual asset search failed", exc_info=True)
            return []
        return result if isinstance(result, list) else []

    async def request_visual(
        self,
        prompt: str,
        characters: str,
        image_ids: list[str] | tuple[str, ...] | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """调用 visual_api.generate_from_assets，原样透传错误码与错误说明。

        characters 只接受 "gaga" / "suzhiwan" / "duo"；不猜测、不落默认值。
        """
        if not isinstance(characters, str) or characters not in _ALLOWED_CHARACTER_SET:
            LOGGER.info("Visual request rejected: invalid characters=%r", characters)
            return _error_result(
                "INVALID_CHARACTERS",
                "characters 仅允许 gaga / suzhiwan / duo，未发起绘图请求。",
                request_id=request_id,
            )

        api = self._discover_api()
        if api is None or not self._api_ready(api):
            LOGGER.info("Visual request skipped: multimedia visual_api unavailable")
            return _error_result(
                "MULTIMEDIA_UNAVAILABLE",
                "妈妈多媒体插件未加载、未启用或视觉接口版本不兼容（需要 VISUAL_API_VERSION=1.1）。",
                request_id=request_id,
            )

        try:
            result = await api.generate_from_assets(
                prompt,
                image_ids=image_ids,
                characters=characters,
                request_id=request_id,
            )
        except Exception as exc:  # noqa: BLE001 - 桥接层绝不把异常抛给对话
            LOGGER.warning(
                "Visual generate_from_assets failed: %s", type(exc).__name__, exc_info=True
            )
            return _error_result(
                "VISUAL_BRIDGE_ERROR",
                f"调用妈妈多媒体视觉接口失败：{type(exc).__name__}",
                request_id=request_id,
            )
        if not isinstance(result, dict):
            LOGGER.warning(
                "Visual generate_from_assets returned invalid result type: %s",
                type(result).__name__,
            )
            return _error_result(
                "INVALID_RESULT",
                "妈妈多媒体视觉接口返回了无法识别的结果。",
                request_id=request_id,
            )
        # 不改写任何字段：success / error_code / error / 素材缺失 / COOLDOWN 原样透传。
        return result
