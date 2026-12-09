"""Qt-free work-mode and panel-layout state for Studio."""

from dataclasses import dataclass, field, replace
from functools import partial
import json
import re
from json_safety import _loads_limited


PANELS = {
    "operators": {"name": "処理を選ぶ", "aliases": ["operator", "operations", "処理", "検索"]},
    "pipeline": {"name": "処理手順と調整", "aliases": ["stage list", "stages", "knobs", "pipeline", "段階", "つまみ"]},
    "display": {"name": "表示と分析", "aliases": ["display range", "histogram", "inspector", "problems", "ヒストグラム", "検査", "問題"]},
    "program": {"name": "コード", "aliases": ["code", "code pane", "program", "プログラム"]},
    "variables": {"name": "変数とオブジェクト", "aliases": ["variables", "objects", "watch", "変数"]},
    "compare": {"name": "段の前後", "aliases": ["段階の前後比較", "compare", "stage in out", "before after", "比較"]},
    "project": {"name": "プロジェクト", "aliases": ["project", "folder", "files", "explorer", "tree", "フォルダ", "ファイル", "ツリー", "エクスプローラ"]},
    "ab": {"name": "A/B 比較", "aliases": ["a/b", "ab compare", "result compare", "結果比較"]},
    "result": {"name": "結果画像", "aliases": ["result", "result view", "image", "画像", "graphics"]},
}


_PANEL_SEARCH_NAMES = {panel: set() for panel in PANELS}


def _fold_panel_name(value):
    """Normalize panel-name separators, spacing, and case for search.

    パネル名の区切り・空白・大文字小文字を検索用にそろえる。
    """
    text = str(value).casefold()
    text = re.sub(r"[·—&/]", " ", text)
    return " ".join(text.split())


def _set_panel_search_names(names):
    """Replace the live dock-name index for one Studio window.

    現在の dock 題と英語・翻訳名を置き換える。同じプロセスで窓を
    作り直しても、前の言語や Python モードの名前を残さない。
    """
    for panel in _PANEL_SEARCH_NAMES:
        _PANEL_SEARCH_NAMES[panel].clear()
    for panel, values in names.items():
        if panel not in PANELS:
            continue
        _PANEL_SEARCH_NAMES[panel].update(str(value) for value in values if value)


@dataclass(frozen=True)
class WorkMode:
    id: str
    label: str
    visible: frozenset[str]
    large: str
    collapsed: frozenset[str] = frozenset()


MODES = {
    "build": WorkMode("build", "処理を組む", frozenset({"operators", "pipeline", "program", "result"}), "result"),
    "compare": WorkMode("compare", "結果を比べる", frozenset({"ab", "pipeline", "result"}), "ab", frozenset({"pipeline"})),
    "inspect": WorkMode("inspect", "数値を調べる", frozenset({"result", "display", "variables"}), "display", frozenset({"pipeline"})),
    "code": WorkMode("code", "コードにする", frozenset({"program", "result"}), "program"),
}


def _flags_for(mode_id):
    mode = _mode(mode_id)
    return {panel: {"visible": panel in mode.visible, "collapsed": panel in mode.collapsed}
            for panel in PANELS}


@dataclass
class LayoutState:
    mode: str = "build"
    panels: dict = field(default_factory=lambda: _flags_for("build"))
    overrides: dict = field(default_factory=dict)
    focus_image: bool = False
    previous: dict | None = None


def _mode(mode_id):
    if mode_id not in MODES:
        raise ValueError("unknown work mode: %r" % mode_id)
    return MODES[mode_id]


def _panel(panel_id):
    if panel_id not in PANELS:
        raise ValueError("unknown panel id: %r" % panel_id)
    return panel_id


def apply_mode(state, mode_id):
    _mode(mode_id)
    flags = _flags_for(mode_id)
    for panel, values in state.overrides.get(mode_id, {}).items():
        _panel(panel)
        flags[panel].update(values)
    return replace(state, mode=mode_id, panels=flags, focus_image=False, previous=None)


def toggle_focus_image(state):
    if state.focus_image:
        if not isinstance(state.previous, dict) or set(state.previous) != set(PANELS):
            # A state assembled by an older/corrupt settings reader must not make
            # leaving image focus crash; restore the current mode's safe defaults.
            return apply_mode(replace(state, focus_image=False, previous=None), state.mode)
        return replace(state, panels={k: dict(v) for k, v in state.previous.items()},
                       focus_image=False, previous=None)
    previous = {k: dict(v) for k, v in state.panels.items()}
    flags = {panel: {"visible": panel == "result", "collapsed": False} for panel in PANELS}
    return replace(state, panels=flags, focus_image=True, previous=previous)


def set_override(state, panel, visible=None, collapsed=None):
    _panel(panel)
    if visible is None and collapsed is None:
        return state
    overrides = {mode: {key: dict(value) for key, value in values.items()}
                 for mode, values in state.overrides.items()}
    values = overrides.setdefault(state.mode, {}).setdefault(panel, {})
    if visible is not None:
        values["visible"] = bool(visible)
    if collapsed is not None:
        values["collapsed"] = bool(collapsed)
    answer = replace(state, overrides=overrides)
    return apply_mode(answer, state.mode)


def find_panels(query):
    raw = str(query or "").strip().casefold()
    needle = _fold_panel_name(raw)
    if not needle:
        # A separator-only query must not become the empty substring (which
        # matches every panel).  '/' is the deliberate short alias for A/B.
        if raw == "/":
            return ["ab"]
        return [] if raw else list(PANELS)

    def score(panel, info):
        texts = [panel, info["name"], *info["aliases"], *_PANEL_SEARCH_NAMES[panel]]
        best = None
        for text in texts:
            folded = _fold_panel_name(text)
            if folded == needle:
                rank = 0                         # exact name / alias
            elif folded.startswith(needle):
                rank = 1                         # prefix
            elif needle in folded.split():
                rank = 2                         # whole word
            elif needle in folded:
                rank = 3                         # substring
            else:
                continue
            best = rank if best is None else min(best, rank)
        return best

    ranked = [(score(panel, info), order, panel)
              for order, (panel, info) in enumerate(PANELS.items())
              if score(panel, info) is not None]
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [panel for _rank, _order, panel in ranked]


def _to_json(state):
    data = {"mode": state.mode, "panels": state.panels, "overrides": state.overrides,
            "focus_image": state.focus_image, "previous": state.previous}
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def _from_json(value):
    try:
        data = _loads_limited(value, label="layout JSON")
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid layout JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("layout JSON must be an object")
    mode = data.get("mode", "build")
    if not isinstance(mode, str):
        raise ValueError("layout mode must be text")
    _mode(mode)
    overrides = data.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("layout overrides must be an object")
    for override_mode, values in overrides.items():
        if not isinstance(override_mode, str) or not isinstance(values, dict):
            raise ValueError("layout overrides must map modes to objects")
        _mode(override_mode)
        for panel, flags in values.items():
            _panel(panel)
            if not isinstance(flags, dict):
                raise ValueError("layout override for %s must be an object" % panel)
            _validate_flags(flags, "layout override for %s" % panel)
    state = LayoutState(mode=mode, overrides=overrides)
    state = apply_mode(state, mode)
    supplied = data.get("panels", {})
    if not isinstance(supplied, dict):
        raise ValueError("layout panels must be an object")
    for panel, values in supplied.items():
        _panel(panel)
        if not isinstance(values, dict):
            raise ValueError("layout panel %s must be an object" % panel)
        _validate_flags(values, "layout panel %s" % panel)
        state.panels[panel].update(values)
    previous = data.get("previous")
    focus_image = data.get("focus_image", False)
    if not isinstance(focus_image, bool):
        raise ValueError("layout focus_image must be true or false")
    if previous is not None:
        if not isinstance(previous, dict):
            raise ValueError("layout previous must be an object")
        _validate_panel_map(previous, "layout previous")
    if focus_image:
        if previous is None:
            raise ValueError("focused layout has no previous panel state")
        if set(previous) != set(PANELS):
            raise ValueError("focused layout previous must contain every panel")
        if any(set(flags) != {"visible", "collapsed"} for flags in previous.values()):
            raise ValueError("focused layout previous must contain visible and collapsed flags")
    return replace(state, focus_image=focus_image, previous=previous)


def _validate_flags(values, where):
    if not isinstance(values, dict):
        raise ValueError("%s must be an object" % where)
    unknown = set(values) - {"visible", "collapsed"}
    if unknown:
        raise ValueError("%s has unknown flag %r" % (where, sorted(unknown)[0]))
    for key, value in values.items():
        if not isinstance(value, bool):
            raise ValueError("%s.%s must be true or false" % (where, key))


def _validate_panel_map(values, where):
    for panel, flags in values.items():
        _panel(panel)
        if not isinstance(flags, dict):
            raise ValueError("%s.%s must be an object" % (where, panel))
        _validate_flags(flags, "%s.%s" % (where, panel))


# Keep the deliberately small public API names without making generic ``to_json`` /
# ``from_json`` look like facade operations to the reachability name heuristic.
to_json = partial(_to_json)
from_json = partial(_from_json)
