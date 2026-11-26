"""새 화면(일반 사용자용)의 '할 일' 목록.

파일을 넣으면 "이 파일로 할 수 있는 일"을 큰 카드로 보여 준다. 카드 하나가 Action 하나이고,
Action 은 일반 사용자 말(예: '소리만 MP3로')을 기존 변환기(예: to-audio → mp3)와 옵션으로 이어 준다.
화면(Qt)과 떨어져 있어서 Qt 없이도 시험할 수 있다.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Union

from ..core.errors import ConvertError
from ..core.registry import get, norm_ext
from ..core.utils import human_size

TARGET = "__target__"  # 고르는 값이 출력 형식을 바꿀 때 쓰는 특별한 키

# ---------------------------------------------------------------- 파일 종류

@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    icon: str
    exts: frozenset[str]


KINDS: dict[str, Kind] = {k.key: k for k in (
    Kind("video", "동영상", "film", frozenset({"mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "m4v", "mpg", "mpeg",
                                              "ts", "3gp"})),
    Kind("audio", "음성", "music", frozenset({"mp3", "wav", "aac", "m4a", "flac", "ogg", "opus", "wma", "aiff"})),
    Kind("image", "사진", "image", frozenset({"jpg", "png", "webp", "bmp", "gif", "tiff", "heic", "heif", "ico", "jfif"})),
    Kind("pdf", "PDF", "pdf", frozenset({"pdf"})),
    Kind("word", "Word 문서", "doc", frozenset({"docx", "doc", "rtf", "odt"})),
    Kind("slides", "발표 자료", "slides", frozenset({"pptx", "ppt", "odp"})),
    Kind("excel", "엑셀", "table", frozenset({"xlsx", "xlsm", "xls", "ods"})),
    Kind("hwp", "한글 문서", "doc", frozenset({"hwp", "hwpx"})),
    Kind("table", "표(CSV)", "table", frozenset({"csv", "tsv", "json", "txt"})),
    Kind("text", "글", "text", frozenset({"txt", "md", "html"})),
)}


def kinds_of(path: Path) -> list[str]:
    """이 파일이 속하는 종류들 (.txt 는 '표'이기도 하고 '글'이기도 하다)."""
    ext = norm_ext(path.suffix)
    return [k.key for k in KINDS.values() if ext in k.exts]


def kind_icon(path: Path) -> str:
    kinds = kinds_of(path)
    return KINDS[kinds[0]].icon if kinds else "file"


# ---------------------------------------------------------------- 쉬운 설정

@dataclass(frozen=True)
class Pick:
    """알약 버튼 중 하나 고르기. choices: (보이는 이름, 바꿀 옵션들). 옵션에 TARGET 이 있으면 출력 형식이 바뀐다."""

    label: str
    choices: tuple[tuple[str, dict[str, Any]], ...]
    default: int = 0


@dataclass(frozen=True)
class Entry:
    """글자 입력 (구간, 쪽 번호, 비밀번호)."""

    label: str
    option: str
    placeholder: str = ""
    secret: bool = False
    required: bool = False


Setting = Union[Pick, Entry]

QUALITY = Pick("음질", (("보통", {"bitrate": "128k"}), ("좋음", {"bitrate": "192k"}), ("최고", {"bitrate": "320k"})),
               default=1)
START = Entry("시작", "start", "예: 0:05  (비우면 처음부터)")
END = Entry("끝", "end", "예: 1:30  (비우면 끝까지)")


def formats(*names: str, default: int = 0) -> Pick:
    return Pick("형식", tuple((n.upper(), {TARGET: n}) for n in names), default)


# ---------------------------------------------------------------- 할 일

@dataclass(frozen=True)
class Action:
    id: str
    kind: str
    title: str
    desc: str
    icon: str
    converter: str
    target: str
    merge: bool = False          # 여러 파일을 하나로 합치는 일 (파일 순서가 중요 → 화면에서 순서 바꾸기 가능)
    min_files: int = 1
    fixed: dict[str, Any] = field(default_factory=dict)   # 항상 쓰는 옵션
    settings: tuple[Setting, ...] = ()
    require_any: tuple[str, ...] = ()   # 이 옵션들 중 하나는 적어야 함 (예: 구간 자르기의 시작/끝)
    need: str = ""                       # 변환기를 쓸 수 없을 때 보여 줄 쉬운 안내

    @property
    def accepts(self) -> frozenset[str]:
        """이 일에 쓸 수 있는 확장자 = 파일 종류 ∩ 변환기가 받는 형식."""
        return KINDS[self.kind].exts & get(self.converter).inputs

    def takes(self, path: Path) -> bool:
        return norm_ext(path.suffix) in self.accepts


OFFICE_NEED = "MS Office 또는 무료 LibreOffice 가 설치된 PC 에서 돼요"

ACTIONS: tuple[Action, ...] = (
    # 동영상
    Action("video.mp3", "video", "소리만 MP3로", "동영상에서 소리만 뽑아 MP3 파일로 저장해요", "music",
           "to-audio", "mp3", settings=(QUALITY,)),
    Action("video.shrink", "video", "용량 줄이기", "화질과 크기를 낮춰 파일을 작게 만들어요", "compress",
           "video-convert", "mp4", settings=(
               Pick("화질", (("작은 파일", {"quality": "낮음(작은 파일)"}), ("보통", {"quality": "보통"}),
                            ("좋은 화질", {"quality": "높음"})), default=1),
               Pick("크기", (("그대로", {"resolution": "원본"}), ("1080p", {"resolution": "1080p"}),
                            ("720p", {"resolution": "720p"}), ("480p", {"resolution": "480p"})), default=2))),
    Action("video.gif", "video", "GIF 만들기", "짧은 구간을 움직이는 그림(GIF)으로 만들어요", "gif",
           "video-to-gif", "gif", settings=(
               Pick("크기", (("작게", {"width": 320}), ("보통", {"width": 480}), ("크게", {"width": 720})), default=1),
               START, END)),
    Action("video.format", "video", "다른 형식으로", "MP4·MKV 등 다른 동영상 형식으로 바꿔요", "swap",
           "video-convert", "mp4", settings=(formats("mp4", "mkv", "webm", "mov", "avi"),)),
    Action("video.subs", "video", "자막 꺼내기", "동영상 안에 들어 있는 자막을 SRT 파일로 저장해요", "subtitle",
           "subtitle-extract", "srt"),
    # 음성
    Action("audio.mp3", "audio", "MP3로 바꾸기", "어디서나 재생되는 MP3 파일로 바꿔요", "music",
           "to-audio", "mp3", settings=(QUALITY,)),
    Action("audio.join", "audio", "하나로 이어 붙이기", "여러 음성 파일을 순서대로 이어 한 파일로 만들어요", "merge",
           "to-audio", "mp3", merge=True, min_files=2, settings=(QUALITY,)),
    Action("audio.cut", "audio", "구간 자르기", "원하는 부분만 잘라 MP3로 저장해요", "scissors",
           "to-audio", "mp3", settings=(START, END, QUALITY), require_any=("start", "end")),
    Action("audio.format", "audio", "다른 형식으로", "WAV·M4A·FLAC 등 다른 음성 형식으로 바꿔요", "swap",
           "to-audio", "wav", settings=(formats("wav", "m4a", "flac", "ogg", "opus", "aac"),)),
    # 사진
    Action("image.pdf", "image", "PDF로 묶기", "사진 여러 장을 순서대로 PDF 하나로 묶어요", "pdf",
           "images-to-pdf", "pdf", merge=True, settings=(
               Pick("용지", (("사진 크기 그대로", {"page_size": "원본크기"}),
                            ("A4 용지", {"page_size": "A4", "margin_mm": 10.0}))),)),
    Action("image.jpg", "image", "JPG로 바꾸기", "아이폰 사진(HEIC)·PNG 등을 JPG 로 바꿔요", "image",
           "image-convert", "jpg"),
    Action("image.shrink", "image", "크기 줄이기", "사진 크기를 줄여 용량을 작게 해요", "resize",
           "image-convert", "jpg", settings=(
               Pick("크기", (("작게", {"max_width": 1280, "max_height": 1280}),
                            ("보통", {"max_width": 1920, "max_height": 1920}),
                            ("크게", {"max_width": 2560, "max_height": 2560})), default=1),
               formats("jpg", "png"))),
    Action("image.format", "image", "다른 형식으로", "PNG·WEBP·아이콘(ICO) 등으로 바꿔요", "swap",
           "image-convert", "png", settings=(formats("png", "jpg", "webp", "bmp", "gif", "ico", "tiff"),)),
    # PDF
    Action("pdf.merge", "pdf", "하나로 합치기", "여러 PDF 를 순서대로 이어 붙여요", "merge",
           "pdf-tools", "pdf", merge=True, min_files=2),
    Action("pdf.compress", "pdf", "용량 줄이기", "PDF 안의 사진을 압축해 파일을 작게 해요", "compress",
           "pdf-compress", "pdf", settings=(
               Pick("줄이는 정도", (("조금", {"image_quality": 80, "max_image_px": 2400}),
                                ("보통", {"image_quality": 60, "max_image_px": 1600}),
                                ("많이", {"image_quality": 40, "max_image_px": 1200})), default=1),)),
    Action("pdf.split", "pdf", "쪽마다 나누기", "한 쪽씩(또는 몇 쪽씩) 나눠 여러 PDF 로 저장해요", "split",
           "pdf-split", "pdf", settings=(
               Pick("나누는 단위", (("1쪽씩", {"every": 1}), ("2쪽씩", {"every": 2}), ("5쪽씩", {"every": 5}),
                                ("10쪽씩", {"every": 10}))),)),
    Action("pdf.images", "pdf", "사진으로 바꾸기", "쪽마다 그림 파일(PNG·JPG)로 저장해요", "image",
           "pdf-to-image", "png", settings=(
               Pick("선명도", (("보통", {"dpi": 150}), ("선명하게", {"dpi": 300}))), formats("png", "jpg"))),
    Action("pdf.text", "pdf", "글자만 뽑기", "PDF 안의 글자를 텍스트 파일로 저장해요", "text",
           "pdf-to-text", "txt"),
    Action("pdf.pages", "pdf", "원하는 쪽만", "필요한 쪽만 골라 새 PDF 로 만들어요", "pages",
           "pdf-tools", "pdf", settings=(Entry("쪽 번호", "pages", "예: 1-3, 5", required=True),)),
    Action("pdf.rotate", "pdf", "쪽 돌리기", "옆으로 누운 쪽을 바로 세워요", "rotate",
           "pdf-tools", "pdf", settings=(
               Pick("방향", (("오른쪽으로 90°", {"rotate": "90"}), ("180°", {"rotate": "180"}),
                            ("왼쪽으로 90°", {"rotate": "270"}))),)),
    Action("pdf.lock", "pdf", "암호 걸기", "열 때 비밀번호를 묻도록 잠가요", "lock",
           "pdf-tools", "pdf", settings=(Entry("새 비밀번호", "new_password", secret=True, required=True),)),
    Action("pdf.unlock", "pdf", "암호 풀기", "비밀번호를 알면 암호 없는 PDF 로 저장해요", "unlock",
           "pdf-tools", "pdf", settings=(Entry("지금 비밀번호", "password", secret=True, required=True),)),
    # 문서
    Action("word.pdf", "word", "PDF로", "Word 문서를 PDF 로 바꿔요", "pdf", "office-to-pdf", "pdf", need=OFFICE_NEED),
    Action("word.text", "word", "글자만 뽑기", "문서의 글자(표 포함)를 텍스트 파일로 저장해요", "text",
           "docx-to-text", "txt"),
    Action("slides.pdf", "slides", "PDF로", "발표 자료(PPT)를 PDF 로 바꿔요", "pdf", "office-to-pdf", "pdf",
           need=OFFICE_NEED),
    Action("excel.csv", "excel", "CSV로", "엑셀 시트를 CSV 파일로 저장해요 (한글 안 깨짐)", "table",
           "excel-to-text", "csv"),
    Action("excel.pdf", "excel", "PDF로", "엑셀 파일을 PDF 로 바꿔요", "pdf", "office-to-pdf", "pdf",
           need=OFFICE_NEED),
    Action("hwp.pdf", "hwp", "PDF로", "한글 문서를 PDF 로 바꿔요", "pdf", "hwp-to-pdf", "pdf",
           need="한컴오피스 한글이 설치된 PC 에서만 돼요"),
    Action("hwp.text", "hwp", "글자만 뽑기", "한글 문서의 글자를 텍스트 파일로 (한컴오피스 없어도 돼요)", "text",
           "hwp-to-text", "txt"),
    # 표
    Action("table.excel", "table", "엑셀로", "표 파일을 엑셀(xlsx)로 바꿔요", "table", "text-to-excel", "xlsx"),
    Action("table.excel_merge", "table", "엑셀 하나로 모으기", "파일마다 시트 하나씩, 엑셀 파일 하나로 모아요", "merge",
           "text-to-excel", "xlsx", merge=True, min_files=2),
    Action("table.fix", "table", "한글 깨짐 고치기", "엑셀에서 열면 한글이 깨지는 CSV 를 고쳐요", "wand",
           "table-convert", "csv", fixed={"out_encoding": "utf-8-sig"}),
    # 글
    Action("text.pdf", "text", "PDF로", "글·Markdown·웹페이지를 PDF 로 만들어요", "pdf", "text-to-pdf", "pdf",
           settings=(Pick("용지", (("A4", {"page_size": "A4"}), ("A5", {"page_size": "A5"}))),)),
    Action("text.html", "text", "웹페이지로", "Markdown 문서를 보기 좋은 웹페이지(HTML)로 만들어요", "globe",
           "markdown-to-html", "html"),
)

ACTIONS_BY_ID = {a.id: a for a in ACTIONS}

# 처음 화면의 '자주 쓰는 변환' (할 일 id, 버튼 글자)
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("video.mp3", "동영상 → MP3"),
    ("image.pdf", "사진 → PDF"),
    ("table.excel", "CSV → 엑셀"),
    ("pdf.merge", "PDF 합치기"),
    ("pdf.compress", "PDF 용량 줄이기"),
    ("word.pdf", "Word → PDF"),
)


# ---------------------------------------------------------------- 파일 → 보여 줄 카드

@dataclass
class ActionState:
    action: Action
    files: list[Path]     # 이 일에 쓸 수 있는 파일 (화면 순서대로)
    enabled: bool
    reason: str = ""      # 쓸 수 없을 때 이유


def actions_for(files: list[Path]) -> list[ActionState]:
    """넣은 파일로 할 수 있는 일들. 종류가 섞이면 가장 많은 종류를 기준으로 고른다."""
    counts = Counter(k for f in files for k in kinds_of(f))
    if not counts:
        return []
    top = max(counts.values())
    main = {k for k, n in counts.items() if n == top}
    states: list[ActionState] = []
    for action in ACTIONS:
        if action.kind not in main:
            continue
        usable = [f for f in files if action.takes(f)]
        ok, why = get(action.converter).is_available()
        if not ok:
            states.append(ActionState(action, usable, False, action.need or why))
        elif len(usable) < action.min_files:
            states.append(ActionState(action, usable, False, f"파일이 {action.min_files}개 이상 있어야 해요"))
        else:
            states.append(ActionState(action, usable, True))
    return states


def describe(files: list[Path]) -> str:
    """'강의.mp4 외 2개 · 동영상 · 1.2GB' 처럼 넣은 파일을 한 줄로."""
    if not files:
        return ""
    total = 0
    for f in files:
        try:
            total += f.stat().st_size
        except OSError:
            pass
    labels = Counter(KINDS[kinds_of(f)[0]].label if kinds_of(f) else "기타 파일" for f in files)
    if len(labels) == 1:
        kind = next(iter(labels))
        name = files[0].name if len(files) == 1 else f"{files[0].name} 외 {len(files) - 1}개"
        return f"{name} · {kind} · {human_size(total)}"
    parts = ", ".join(f"{label} {n}" for label, n in labels.most_common())
    return f"파일 {len(files)}개 · {parts} · {human_size(total)}"


def file_filter(action: Action) -> str:
    """파일 고르기 창의 형식 거르기 (예: '동영상 (*.mp4 *.mkv …)')."""
    patterns = " ".join(f"*.{e}" for e in sorted(action.accepts))
    return f"{KINDS[action.kind].label} ({patterns});;모든 파일 (*)"


# ---------------------------------------------------------------- 고른 값 → 변환 설정

def resolve(action: Action, picks: dict[int, int] | None = None,
            entries: dict[int, str] | None = None) -> tuple[str, dict[str, Any]]:
    """쉬운 설정에서 고른 값 → (출력 형식, 변환기 옵션). 필수 입력이 빠졌으면 ConvertError."""
    picks, entries = picks or {}, entries or {}
    target = action.target
    options: dict[str, Any] = dict(action.fixed)
    for index, setting in enumerate(action.settings):
        if isinstance(setting, Pick):
            chosen = dict(setting.choices[picks.get(index, setting.default)][1])
            target = chosen.pop(TARGET, target)
            options.update(chosen)
        else:
            text = (entries.get(index) or "").strip()
            if text:
                options[setting.option] = text
            elif setting.required:
                raise ConvertError(f"'{setting.label}' 을(를) 적어 주세요")
    if action.require_any and not any(options.get(name) for name in action.require_any):
        labels = [s.label for s in action.settings if isinstance(s, Entry) and s.option in action.require_any]
        raise ConvertError(f"{' 또는 '.join(labels)} 시간을 적어 주세요")
    return target, options
