from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib
import json
import re


class ImportErrorDetail(ValueError):
    pass


class DataConflictError(ValueError):
    pass


def number(value, field: str) -> Decimal:
    try:
        if isinstance(value, bool):
            raise ValueError()
        result = Decimal(str(value))
        if not result.is_finite() or result <= 0:
            raise ValueError()
        return result.normalize()
    except (InvalidOperation, ValueError):
        raise ImportErrorDetail(f"{field} 必须是大于 0 的数字，实际为 {value!r}") from None


def fmt(value) -> str:
    text = format(Decimal(value), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def natural_key(text: str):
    return tuple((0, int(p)) if p.isdigit() else (1, p.casefold()) for p in re.split(r"(\d+)", text))


def clean(value, fallback="") -> str:
    return str(value).strip() if value is not None else fallback


def labels(raw: dict) -> tuple[str, ...]:
    result = []
    label = raw.get("process_label") or {}
    if isinstance(label, dict):
        custom = label.get("custom_label") or []
        for v in custom if isinstance(custom, list) else [custom]:
            if isinstance(v, dict):
                result.extend(clean(x) for x in v.values() if x)
            elif v:
                result.append(clean(v))
        for v in label.get("auto_label") or []:
            if isinstance(v, dict):
                result.extend(clean(x) for k, x in v.items() if x and k not in ("lastCurve", "hingeName"))
    result.extend(clean(raw.get(k)) for k in ("plank_remarks", "remark") if raw.get(k))
    return tuple(dict.fromkeys(x for x in result if x))


PROCESS_PATTERNS = (
    ("斜切", r"斜切|切斜|打斜|斜边"),
    ("牛角", r"牛角"),
    ("灯槽", r"灯槽|灯带"),
    ("圆弧", r"圆弧"),
    ("海棠角", r"海棠角"),
    ("格栅", r"格栅"),
    ("封边", r"封边"),
    ("G型拉手", r"G\s*型拉手"),
    ("榻榻米拉手", r"榻榻米拉手"),
    ("拉槽", r"拉槽|开槽"),
    ("拉直器", r"拉直器"),
    ("反弹器", r"反弹器"),
    ("贴防水纸", r"防水纸"),
    ("下挂", r"下挂"),
    ("异形", r"异形"),
)


def recognized_processes(text: str) -> set[str]:
    result = set()
    for name, pattern in PROCESS_PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            # “无需斜切”等否定备注不作为加工要求。
            before = text[:match.start()].rstrip()
            if not re.search(r"(?:不需要|无需|不要|取消|不做|不拉|不铣|没有|无|不)$", before):
                result.add(name)
                break
    return result


def special_processes(raw: dict) -> tuple[str, ...]:
    """按板件识别工艺；同类标签、备注和名称互相补充但不重复计数。"""
    result = set()
    label = raw.get("process_label") or {}
    if isinstance(label, dict):
        custom = label.get("custom_label") or []
        for value in custom if isinstance(custom, list) else [custom]:
            values = value.values() if isinstance(value, dict) else [value]
            for v in values:
                text = clean(v)
                if not text:
                    continue
                found = recognized_processes(text)
                if found:
                    result.update(found)
                elif not re.search(r"不需要|无需|不要|取消|不做|无工艺|无特殊工艺", text):
                    # 新工艺保留 JSON 的明确标签，避免仅支持预设工艺。
                    result.add(text)
        auto = label.get("auto_label") or []
        for value in auto if isinstance(auto, list) else [auto]:
            if isinstance(value, dict):
                for key, v in value.items():
                    text = clean(v)
                    if not text or key == "hingeName" and "默认" in text:
                        continue
                    result.update(recognized_processes(text) or {text})
    for key in ("plank_remarks", "remark", "name", "partName"):
        result.update(recognized_processes(clean(raw.get(key))))
    # specialFlag 也用于斜切，不将它直接当作异形工艺。
    if raw.get("specialShape") is True:
        result.add("异形")
    return tuple(sorted(result, key=natural_key))


def process_totals(parts) -> dict[str, int]:
    counts = Counter()
    for part in parts:
        for process in set(part.processes):
            counts[process] += part.quantity
    return dict(sorted(counts.items(), key=lambda item: (item[0] not in ("斜切", "牛角"), natural_key(item[0]))))


def process_totals_by_material(parts) -> dict[tuple[str, str], dict[str, int]]:
    groups = defaultdict(list)
    for part in parts:
        if part.processes:
            groups[(part.material, part.color)].append(part)
    return {key: process_totals(group) for key, group in sorted(groups.items(),
        key=lambda item: (natural_key(item[0][0]), natural_key(item[0][1])))}


def dimensions(raw: dict, mode: str) -> tuple[Decimal, Decimal, str]:
    keys = ("fullSize", "oldSize", "oRect") if mode == "finished" else ("rect", "realRect")
    for key in keys:
        size = raw.get(key)
        if isinstance(size, dict) and size.get("width") is not None and size.get("height") is not None:
            a, b = number(size["width"], f"{key}.width"), number(size["height"], f"{key}.height")
            return max(a, b), min(a, b), key
    if mode == "finished" and raw.get("specWidth") is not None and raw.get("specHeight") is not None:
        a, b = number(raw["specWidth"], "specWidth"), number(raw["specHeight"], "specHeight")
        return max(a, b), min(a, b), "specWidth/specHeight"
    raise ImportErrorDetail("缺少成品尺寸 fullSize / specWidth、specHeight" if mode == "finished" else "缺少开料尺寸 rect")


@dataclass(frozen=True)
class Part:
    source: str
    row: int
    address: str
    order_no: str
    customer: str
    room: str
    cabinet: str
    name: str
    identifier: str
    identity: str
    material: str
    color: str
    thickness: Decimal
    length: Decimal
    width: Decimal
    cut_length: Decimal | None
    cut_width: Decimal | None
    quantity: int
    selected: bool
    special: bool
    grain: str
    edge: str
    light_edge: str
    notes: tuple[str, ...]
    size_source: str
    processes: tuple[str, ...] = ()

    @property
    def area(self) -> Decimal:
        return self.length * self.width * self.quantity / Decimal(1000000)

    @property
    def material_key(self):
        return self.material, self.color, self.thickness

    @property
    def label(self):
        return self.name + ("[异形]" if self.special and "异形" not in self.name else "") + (f"（{'；'.join(self.notes)}）" if self.notes else "")

    @property
    def fingerprint(self):
        return (self.address, self.order_no, self.customer, self.room, self.cabinet, self.name,
                self.material, self.color, self.thickness, self.length, self.width,
                self.cut_length, self.cut_width, self.quantity, self.special, self.grain,
                self.edge, self.light_edge, self.notes, self.processes)


@dataclass(frozen=True)
class Source:
    path: Path
    digest: str
    parts: tuple[Part, ...]
    warnings: tuple[str, ...]


def parse_file(path: str | Path) -> Source:
    path = Path(path).resolve()
    try:
        content = path.read_bytes()
        # 先检测 BOM；中文 Windows 的旧导出包也可能是 GB18030。
        if content.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = content.decode("utf-16")
        else:
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("gb18030")
        data = json.loads(text)
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise ImportErrorDetail(f"无法读取 {path.name}：{e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("layoutData"), list):
        raise ImportErrorDetail(f"{path.name} 不是 NC 导出 JSON：需要 layoutData 板件数组")
    if not data["layoutData"]:
        raise ImportErrorDetail(f"{path.name} 没有板件数据")
    result, warnings = [], []
    for i, r in enumerate(data["layoutData"], 1):
        try:
            if not isinstance(r, dict):
                raise ImportErrorDetail("板件记录必须是对象")
            length, width, size_source = dimensions(r, "finished")
            try:
                cut_l, cut_w, _ = dimensions(r, "cut")
            except ImportErrorDetail:
                cut_l = cut_w = None
            quantity = number(r.get("amount", 1), "数量 amount")
            if quantity != quantity.to_integral_value():
                raise ImportErrorDetail("数量 amount 必须是正整数")
            material, color = clean(r.get("matCode")), clean(r.get("texture"))
            if not material or not color:
                raise ImportErrorDetail("缺少基材 matCode 或花色 texture")
            name = clean(r.get("name"))
            if not name:
                name = clean(r.get("partName"), f"板件{i}")
            address = clean(r.get("address"))
            if not address:
                address = re.sub(r"_WebBluen$", "", path.stem).strip("_") or path.parent.name
                warnings.append("部分板件缺少地址，使用文件名或所在文件夹名称")
            result.append(Part(str(path), i, address, clean(r.get("orderNo")),
                clean(r.get("customer_name") or r.get("userName")), clean(r.get("roomName")) or "未命名房间",
                clean(r.get("wardrobeName") or r.get("loc")), name, clean(r.get("plankNum")),
                clean(r.get("partUniqueId") or r.get("oriPartUniqueId") or r.get("plankNum")),
                material, color, number(r.get("thick"), "厚度 thick"), length, width, cut_l, cut_w,
                int(quantity), r.get("isSelected") is not False,
                r.get("specialShape") is True or clean(r.get("specialFlag")) not in ("", "default"),
                clean(r.get("srcTexDir") or r.get("texDir")), clean(r.get("edgeInfo")),
                clean(r.get("lightEdgeInfo")), labels(r), size_source, special_processes(r)))
            if size_source != "fullSize":
                warnings.append(f"部分板件使用 {size_source} 作为成品尺寸")
        except ImportErrorDetail as e:
            raise ImportErrorDetail(f"{path.name} 第 {i} 条板件：{e}；该文件未导入") from e
    return Source(path, hashlib.sha256(content).hexdigest(), tuple(result), tuple(dict.fromkeys(warnings)))


def discover(paths) -> list[Path]:
    found = set()
    for value in paths:
        p = Path(value).resolve()
        if p.is_dir():
            found.update(x.resolve() for x in p.rglob("*") if x.is_file() and x.suffix.lower() == ".json")
        elif p.is_file() and p.suffix.lower() == ".json":
            found.add(p)
        else:
            raise ImportErrorDetail(f"路径不存在或不是 JSON 文件：{p}")
    return sorted(found, key=lambda p: natural_key(str(p)))


@dataclass(frozen=True)
class Dataset:
    parts: tuple[Part, ...]
    duplicates: int = 0
    unselected: int = 0

    @property
    def quantity(self):
        return sum(p.quantity for p in self.parts)

    @property
    def area(self):
        return sum((p.area for p in self.parts), Decimal(0))


def combine(sources, selected_only=True, deduplicate=True, mode="finished") -> Dataset:
    result, seen = [], {}
    duplicates = unselected = 0
    for source in sources:
        for original in source.parts:
            if selected_only and not original.selected:
                unselected += original.quantity
                continue
            p = original
            if mode == "cut":
                if p.cut_length is None:
                    raise ImportErrorDetail(f"{Path(p.source).name} 第 {p.row} 条缺少开料尺寸，请使用成品尺寸")
                p = replace(p, length=p.cut_length, width=p.cut_width, size_source="rect")
            key = (p.address, p.order_no, p.identity) if p.identity else None
            if deduplicate and key and key in seen:
                previous = seen[key]
                if p.fingerprint != previous.fingerprint:
                    raise DataConflictError(f"板件 {p.identifier or p.name} 在两个记录中的尺寸、数量或工艺不同：\n"
                        f"{previous.source}（第 {previous.row} 条）\n{p.source}（第 {p.row} 条）\n"
                        "请在导入列表取消勾选其中一个来源；若确需重复生产，可关闭重复板件去重。")
                duplicates += p.quantity
                continue
            if key:
                seen[key] = p
            result.append(p)
    return Dataset(tuple(result), duplicates, unselected)


@dataclass(frozen=True)
class Line:
    parts: tuple[Part, ...]

    @property
    def quantity(self):
        return sum(p.quantity for p in self.parts)

    @property
    def area(self):
        return sum((p.area for p in self.parts), Decimal(0))

    def text(self, cabinet=False):
        # 数量以实际 amount 累加；标签中的倍数也对应物理板件数量。
        counts = Counter()
        for p in self.parts:
            counts[(f"{p.cabinet} / " if cabinet and p.cabinet else "") + p.label] += p.quantity
        return "、".join(k + (f"*{v}" if v > 1 else "") for k, v in sorted(counts.items(), key=lambda kv: natural_key(kv[0])))


def group_lines(parts, merge=True) -> list[Line]:
    groups = defaultdict(list)
    for i, p in enumerate(parts):
        # 封边、纹理、异形和工艺不同的板件分别成行，避免隐藏生产区别。
        key = (p.material_key, p.length, p.width, p.grain, p.edge, p.light_edge, p.special, p.notes) if merge else (i,)
        groups[key].append(p)
    lines = [Line(tuple(v)) for v in groups.values()]
    return sorted(lines, key=lambda line: (natural_key(min(p.name for p in line.parts)), line.parts[0].length, line.parts[0].width))


def orders(parts):
    result = defaultdict(list)
    for p in parts:
        result[p.address].append(p)
    return dict(sorted(result.items(), key=lambda kv: natural_key(kv[0])))


def rooms(parts):
    result = defaultdict(list)
    for p in parts:
        result[p.room].append(p)
    return dict(sorted(result.items(), key=lambda kv: natural_key(kv[0])))


def materials(parts):
    result = defaultdict(list)
    for p in parts:
        result[p.material_key].append(p)
    return dict(sorted(result.items(), key=lambda kv: (natural_key(kv[0][0]), -kv[0][2], natural_key(kv[0][1]))))
