"""일반 사용자용 새 창: 파일 넣기 → 할 일 고르기 → 변환 중 → 완료.

변환은 기존 엔진(engine.plan / engine.run)과 백그라운드 작업(ConvertWorker)을 그대로 쓴다.
모든 변환기와 옵션이 필요하면 설정에서 '고급 화면'(main_window.MainWindow)을 연다.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core import engine
from ..core.errors import ConvertError
from ..core.registry import get
from ..core.utils import expand_inputs, human_size, natural_key
from . import theme
from .actions import ACTIONS_BY_ID, SHORTCUTS, Action, ActionState, Entry, Pick, actions_for, describe, file_filter, resolve
from .options_form import OptionsForm
from .widgets import ActionCard, DropZone, FileList, Pills, RowList, StatusRow, button, clear_layout, label
from .worker import ConvertWorker

HOME, CHOOSE, PROGRESS, DONE, SETTINGS = range(5)


def _page() -> QWidget:
    page = QWidget()
    page.setObjectName("Page")
    page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return page


def _panel() -> QFrame:
    frame = QFrame()
    frame.setObjectName("Panel")
    return frame


class SimpleWindow(QMainWindow):
    def __init__(self, initial_files: list[str] | None = None) -> None:
        super().__init__()
        self.setWindowTitle("파일 변환기")
        self.resize(1040, 720)
        self.setMinimumSize(880, 620)
        ini = os.environ.get("FCONV_SETTINGS")
        self.settings = QSettings(ini, QSettings.Format.IniFormat) if ini else QSettings("fileconv", "fileconv")
        self.files: list[Path] = []
        self.states: list[ActionState] = []
        self.action: Action | None = None
        self.target = ""
        self.picks: dict[int, Pills] = {}
        self.entries: dict[int, QLineEdit] = {}
        saved_dir = self.settings.value("simple/output_dir", "")
        self.default_out_dir: Path | None = Path(saved_dir) if saved_dir else None
        self.out_dir: Path | None = self.default_out_dir
        self.worker: ConvertWorker | None = None
        self.rows: list[StatusRow] = []
        self._closing = False
        self._back_to = HOME
        self.advanced = None
        self.setAcceptDrops(True)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_home())
        self.stack.addWidget(self._build_choose())
        self.stack.addWidget(self._build_progress())
        self.stack.addWidget(self._build_done())
        self.stack.addWidget(self._build_settings())
        self.setCentralWidget(self.stack)
        if initial_files:
            self.add_files(initial_files)

    # ================================================================ ① 처음 화면
    def _build_home(self) -> QWidget:
        page = _page()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 26, 36, 30)
        lay.setSpacing(14)
        top = QHBoxLayout()
        logo = QLabel()
        from .icon import make_icon  # 프로그램 아이콘과 같은 그림

        top.addWidget(logo)
        pm = _pil_to_pixmap(make_icon(64))
        pm.setDevicePixelRatio(2.0)
        logo.setPixmap(pm)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label("파일 변환기", "h1"))
        titles.addWidget(label("파일을 넣으면 할 수 있는 일을 알려 드려요", "muted"))
        top.addLayout(titles)
        top.addStretch(1)
        gear = button("설정", "Secondary", "gear")
        gear.clicked.connect(lambda: self.open_settings(HOME))
        top.addWidget(gear, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)
        lay.addSpacing(4)

        self.drop = DropZone()
        self.drop.filesDropped.connect(self.add_files)
        self.drop.browseClicked.connect(self.pick_files)
        lay.addWidget(self.drop, 1)

        lay.addSpacing(6)
        lay.addWidget(label("자주 쓰는 변환", "h3"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for i, (action_id, text) in enumerate(SHORTCUTS):
            action = ACTIONS_BY_ID[action_id]
            shortcut = button(text, "Shortcut", action.icon)
            shortcut.setIconSize(QSize(22, 22))
            shortcut.setToolTip(action.desc)
            shortcut.clicked.connect(lambda _=False, a=action: self.pick_files(a))
            grid.addWidget(shortcut, i // 3, i % 3)
        lay.addLayout(grid)
        return page

    # ================================================================ ② 할 일 고르기
    def _build_choose(self) -> QWidget:
        page = _page()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(24, 16, 24, 10)
        back = button("처음으로", "Link", "back")
        back.clicked.connect(self.go_home)
        head.addWidget(back)
        head.addSpacing(8)
        self.summary = label("", "h2")
        head.addWidget(self.summary, 1)
        more = button("파일 더 넣기", "Secondary", "plus")
        more.clicked.connect(lambda: self.pick_files(None, append=True))
        head.addWidget(more)
        outer.addLayout(head)

        body = QHBoxLayout()
        body.setContentsMargins(24, 4, 24, 16)
        body.setSpacing(20)

        # 왼쪽: 파일 목록
        left = QVBoxLayout()
        left.setSpacing(8)
        files_head = QHBoxLayout()
        files_head.addWidget(label("넣은 파일", "h3"))
        files_head.addStretch(1)
        self.sort_btn = button("이름순", "Link", "sort")
        self.sort_btn.clicked.connect(self.sort_files)
        files_head.addWidget(self.sort_btn)
        left.addLayout(files_head)
        self.order_hint = label("끌어서 순서를 바꿀 수 있어요. 이 순서대로 합쳐요.", "muted", wrap=True)
        left.addWidget(self.order_hint)
        self.file_list = FileList()
        self.file_list.changed.connect(self._files_edited)
        left.addWidget(self.file_list, 1)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(320)
        body.addWidget(left_box)

        # 오른쪽: 할 일 카드 + 설정 (스크롤) / 아래 고정: 저장 위치 + 시작
        right = QVBoxLayout()
        right.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 8, 8)
        inner_lay.setSpacing(12)
        inner_lay.addWidget(label("무엇을 할까요?", "h2"))
        self.card_grid = QGridLayout()
        self.card_grid.setHorizontalSpacing(12)
        self.card_grid.setVerticalSpacing(12)
        inner_lay.addLayout(self.card_grid)
        self.card_group = QButtonGroup(self)
        self.card_group.setExclusive(True)

        self.settings_panel = _panel()
        sp = QVBoxLayout(self.settings_panel)
        sp.setContentsMargins(18, 14, 18, 14)
        sp.setSpacing(10)
        self.settings_title = label("", "h3")
        sp.addWidget(self.settings_title)
        self.simple_box = QGridLayout()
        self.simple_box.setHorizontalSpacing(14)
        self.simple_box.setVerticalSpacing(10)
        self.simple_box.setColumnStretch(1, 1)
        sp.addLayout(self.simple_box)
        self.no_settings = label("따로 정할 것이 없어요. 아래 [변환 시작]만 누르면 돼요.", "muted")
        sp.addWidget(self.no_settings)
        self.detail_toggle = button("▸ 자세한 설정", "Link")
        self.detail_toggle.clicked.connect(self.toggle_details)
        sp.addWidget(self.detail_toggle)
        self.details = OptionsForm()
        self.details.setVisible(False)
        sp.addWidget(self.details)
        inner_lay.addWidget(self.settings_panel)
        inner_lay.addStretch(1)
        scroll.setWidget(inner)
        right.addWidget(scroll, 1)
        right_box = QWidget()
        right_box.setLayout(right)
        body.addWidget(right_box, 1)
        outer.addLayout(body, 1)

        bottom = QFrame()
        bottom.setObjectName("Bottom")
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(24, 14, 24, 14)
        bl.setSpacing(10)
        folder_icon = QLabel()
        folder_icon.setPixmap(theme.pixmap("folder", 20, theme.MUTED))
        bl.addWidget(folder_icon)
        save_box = QVBoxLayout()
        save_box.setSpacing(0)
        save_box.addWidget(label("저장 위치", "muted"))
        self.out_label = label("")
        save_box.addWidget(self.out_label)
        bl.addLayout(save_box)
        change = button("바꾸기", "Link")
        change.clicked.connect(self.pick_output_dir)
        bl.addWidget(change)
        self.reset_out = button("원본 폴더로", "Link")
        self.reset_out.clicked.connect(lambda: self.set_out_dir(None))
        bl.addWidget(self.reset_out)
        bl.addStretch(1)
        self.error = label("", "error", wrap=True)
        self.error.setMaximumWidth(360)
        bl.addWidget(self.error)
        self.start_btn = button("변환 시작", "Primary", "play")
        self.start_btn.setMinimumWidth(190)
        self.start_btn.clicked.connect(self.start)
        bl.addWidget(self.start_btn)
        outer.addWidget(bottom)
        self._update_out_label()
        return page

    # ================================================================ ③ 변환 중
    def _build_progress(self) -> QWidget:
        page = _page()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(60, 40, 60, 36)
        lay.setSpacing(12)
        self.progress_title = label("변환하는 중…", "h1")
        lay.addWidget(self.progress_title)
        self.progress_now = label("", "muted")
        lay.addWidget(self.progress_now)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(12)
        lay.addWidget(self.bar)
        lay.addSpacing(6)
        self.progress_list = RowList()
        lay.addWidget(self.progress_list, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = button("취소", "Secondary", "x", theme.MUTED)
        self.cancel_btn.clicked.connect(self.cancel)
        row.addWidget(self.cancel_btn)
        lay.addLayout(row)
        return page

    # ================================================================ ④ 완료
    def _build_done(self) -> QWidget:
        page = _page()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(60, 36, 60, 32)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(16)
        self.done_icon = QLabel()
        head.addWidget(self.done_icon, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        self.done_title = label("", "h1")
        self.done_sub = label("", "muted", wrap=True)
        texts.addWidget(self.done_title)
        texts.addWidget(self.done_sub)
        head.addLayout(texts, 1)
        lay.addLayout(head)
        lay.addSpacing(6)
        self.done_list = RowList()
        lay.addWidget(self.done_list, 1)
        row = QHBoxLayout()
        same = button("같은 파일로 다른 작업", "Link", "back")
        same.clicked.connect(lambda: self.stack.setCurrentIndex(CHOOSE))
        row.addWidget(same)
        row.addStretch(1)
        again = button("다른 파일 변환하기", "Secondary", "plus")
        again.clicked.connect(self.go_home)
        row.addWidget(again)
        self.open_folder_btn = button("폴더 열기", "Primary", "folder")
        self.open_folder_btn.clicked.connect(self._open_folder)
        row.addWidget(self.open_folder_btn)
        lay.addLayout(row)
        return page

    # ================================================================ 설정
    def _build_settings(self) -> QWidget:
        page = _page()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 22, 36, 28)
        lay.setSpacing(14)
        head = QHBoxLayout()
        back = button("돌아가기", "Link", "back")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(self._back_to))
        head.addWidget(back)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addWidget(label("설정", "h1"))

        where = _panel()
        wl = QVBoxLayout(where)
        wl.setContentsMargins(18, 14, 18, 14)
        wl.addWidget(label("변환한 파일을 저장할 곳", "h3"))
        self.where_same = QRadioButton("원본 파일과 같은 폴더")
        self.where_custom = QRadioButton("항상 이 폴더에:")
        wl.addWidget(self.where_same)
        row = QHBoxLayout()
        row.addWidget(self.where_custom)
        self.where_path = label("", "muted")
        row.addWidget(self.where_path, 1)
        pick = button("폴더 고르기", "Secondary", "folder")
        pick.clicked.connect(self._pick_default_dir)
        row.addWidget(pick)
        wl.addLayout(row)
        self.where_same.toggled.connect(self._save_default_dir)
        lay.addWidget(where)

        same = _panel()
        sl = QVBoxLayout(same)
        sl.setContentsMargins(18, 14, 18, 14)
        sl.addWidget(label("같은 이름의 파일이 이미 있으면", "h3"))
        self.dup_new = QRadioButton("새 이름으로 저장해요  (예: 사진 (1).jpg)")
        self.dup_over = QRadioButton("덮어써요  (원본 파일은 절대 덮어쓰지 않아요)")
        sl.addWidget(self.dup_new)
        sl.addWidget(self.dup_over)
        overwrite = self.settings.value("simple/overwrite", "false") == "true"
        (self.dup_over if overwrite else self.dup_new).setChecked(True)
        self.dup_over.toggled.connect(
            lambda on: self.settings.setValue("simple/overwrite", "true" if on else "false"))
        lay.addWidget(same)

        adv = _panel()
        al = QHBoxLayout(adv)
        al.setContentsMargins(18, 14, 18, 14)
        texts = QVBoxLayout()
        texts.addWidget(label("고급 화면", "h3"))
        texts.addWidget(label("변환 20종 전체와 세부 옵션을 모두 쓸 수 있는 화면이에요.", "muted"))
        al.addLayout(texts, 1)
        open_adv = button("고급 화면 열기", "Secondary", "gear")
        open_adv.clicked.connect(self.open_advanced)
        al.addWidget(open_adv)
        lay.addWidget(adv)
        lay.addStretch(1)
        lay.addWidget(label(f"파일 변환기 fileconv {__version__}", "muted"))
        self._refresh_settings_page()
        return page

    # ================================================================ 파일 넣기
    def pick_files(self, action: Action | None = None, append: bool = False) -> None:
        start = self.settings.value("last_input_dir", str(Path.home()))
        filters = file_filter(action) if action else "모든 파일 (*)"
        files, _ = QFileDialog.getOpenFileNames(self, "변환할 파일 고르기", start, filters)
        if files:
            self.settings.setValue("last_input_dir", str(Path(files[0]).parent))
            self.add_files(files, prefer=action.id if action else None, append=append)

    def add_files(self, paths: list[str], prefer: str | None = None, append: bool | None = None) -> None:
        if self.worker is not None:
            return
        try:
            found = expand_inputs(paths, recursive=True)
        except ConvertError as exc:
            QMessageBox.warning(self, "파일을 넣을 수 없어요", str(exc))
            return
        if not found:
            return
        keep = self.files if (append if append is not None else self.stack.currentIndex() == CHOOSE) else []
        seen = {p.resolve() for p in keep}
        self.files = keep + [p for p in found if p.resolve() not in seen and not seen.add(p.resolve())]
        self.file_list.set_files(self.files)
        self._show_actions(prefer)
        self.stack.setCurrentIndex(CHOOSE)

    def _files_edited(self) -> None:
        self.files = self.file_list.paths()
        if not self.files:
            self.go_home()
            return
        self._show_actions(self.action.id if self.action else None, keep_values=True)

    def sort_files(self) -> None:
        self.files = sorted(self.file_list.paths(), key=lambda p: natural_key(p.name))
        self.file_list.set_files(self.files)
        self._show_actions(self.action.id if self.action else None, keep_values=True)

    def go_home(self) -> None:
        if self.worker is not None:
            return
        self.files = []
        self.file_list.set_files([])
        self.action = None
        self.stack.setCurrentIndex(HOME)

    # ================================================================ 할 일 카드
    def _show_actions(self, prefer: str | None = None, keep_values: bool = False) -> None:
        self.summary.setText(describe(self.files))
        self.states = actions_for(self.files)
        for old in self.card_group.buttons():
            self.card_group.removeButton(old)
        clear_layout(self.card_grid)
        for i, state in enumerate(self.states):
            card = ActionCard(state.action.title, state.action.desc, state.action.icon)
            if not state.enabled:
                card.set_unavailable(state.reason)
            card.clicked.connect(lambda _=False, aid=state.action.id: self.select_action(aid))
            self.card_group.addButton(card)
            card.setProperty("action_id", state.action.id)
            self.card_grid.addWidget(card, i // 2, i % 2)
        enabled = [s.action.id for s in self.states if s.enabled]
        choice = next((a for a in (prefer, self.action.id if self.action else None) if a in enabled), None)
        choice = choice or (enabled[0] if enabled else None)
        if choice:
            self.select_action(choice, keep_values=keep_values and self.action is not None and choice == self.action.id)
        else:
            self.action = None
            self.settings_panel.setVisible(False)
            self.file_list.mark_unusable(set())
            self.start_btn.setEnabled(False)
            self.error.setText("이 파일로 할 수 있는 변환이 없어요" if not self.states else "")

    def _state(self, action_id: str) -> ActionState | None:
        return next((s for s in self.states if s.action.id == action_id), None)

    def select_action(self, action_id: str, keep_values: bool = False) -> None:
        state = self._state(action_id)
        if state is None or not state.enabled:
            return
        old_picks = {i: p.index() for i, p in self.picks.items()} if keep_values else {}
        old_entries = {i: e.text() for i, e in self.entries.items()} if keep_values else {}
        self.action = state.action
        for button_ in self.card_group.buttons():
            button_.setChecked(button_.property("action_id") == action_id)
        self.error.setText("")

        # 쉬운 설정 줄 다시 만들기
        clear_layout(self.simple_box)
        self.picks, self.entries = {}, {}
        for row, setting in enumerate(self.action.settings):
            self.simple_box.addWidget(label(setting.label, "muted"), row, 0)
            if isinstance(setting, Pick):
                pills = Pills([c[0] for c in setting.choices], old_picks.get(row, setting.default))
                pills.changed.connect(self._apply_simple)
                self.picks[row] = pills
                self.simple_box.addWidget(pills, row, 1)
            else:
                edit = QLineEdit(old_entries.get(row, ""))
                edit.setPlaceholderText(setting.placeholder)
                if setting.secret:
                    edit.setEchoMode(QLineEdit.EchoMode.Password)
                edit.textChanged.connect(lambda _t: self.error.setText(""))
                self.entries[row] = edit
                self.simple_box.addWidget(edit, row, 1)
        self.no_settings.setVisible(not self.action.settings)
        self.settings_title.setText(f"{self.action.title} — 설정")
        self.settings_panel.setVisible(True)
        self.details.set_converter(get(self.action.converter))
        self._apply_simple()

        # 파일 목록: 쓸 수 없는 파일 흐리게, 합치는 작업이면 순서 바꾸기
        self.file_list.mark_unusable(set(state.files))
        merging = self.action.merge and len(state.files) > 1
        self.file_list.set_reorderable(merging)
        self.order_hint.setVisible(merging)
        self.sort_btn.setVisible(merging)
        count = len(state.files)
        skipped = len(self.files) - count
        text = f"{count}개를 하나로 합치기" if merging else ("변환 시작" if count == 1 else f"{count}개 변환 시작")
        self.start_btn.setText(text)
        self.start_btn.setEnabled(True)
        self.start_btn.setToolTip(f"흐리게 표시된 {skipped}개는 이 작업에서 빠져요" if skipped else "")

    def _apply_simple(self, *_args) -> None:
        """고른 쉬운 설정을 '자세한 설정'에도 반영한다 (자세한 설정이 최종 값)."""
        if self.action is None:
            return
        picks = {i: p.index() for i, p in self.picks.items()}
        target, options = resolve(self.action, picks, {})
        self.target = target
        visible = {k: v for k, v in options.items() if "password" not in k}
        self.details.set_values(visible)

    def toggle_details(self) -> None:
        show = not self.details.isVisible()
        self.details.setVisible(show)
        self.detail_toggle.setText("▾ 자세한 설정 접기" if show else "▸ 자세한 설정")

    # ================================================================ 저장 위치
    def _update_out_label(self) -> None:
        self.out_label.setText(str(self.out_dir) if self.out_dir else "원본 파일과 같은 폴더")
        self.out_label.setToolTip(str(self.out_dir) if self.out_dir else "")
        self.reset_out.setVisible(self.out_dir is not None)

    def set_out_dir(self, folder: Path | None) -> None:
        self.out_dir = folder
        self._update_out_label()

    def pick_output_dir(self) -> None:
        start = str(self.out_dir or (self.files[0].parent if self.files else Path.home()))
        folder = QFileDialog.getExistingDirectory(self, "저장할 폴더", start)
        if folder:
            self.set_out_dir(Path(folder))

    # ================================================================ 변환
    def start(self) -> None:
        state = self._state(self.action.id) if self.action else None
        if state is None or self.worker is not None:
            return
        usable = set(state.files)
        files = [p for p in self.file_list.paths() if p in usable]
        try:
            target, simple = resolve(self.action, {i: p.index() for i, p in self.picks.items()},
                                     {i: e.text() for i, e in self.entries.items()})
            # 최종 옵션 = 자세한 설정(쉬운 설정에서 고른 값이 이미 들어 있음) + 늘 쓰는 옵션 + 쉬운 설정의 글자 입력
            typed = {s.option for s in self.action.settings if isinstance(s, Entry)}
            options = {**self.details.values(), **self.action.fixed,
                       **{k: v for k, v in simple.items() if k in typed}}
            overwrite = self.settings.value("simple/overwrite", "false") == "true"
            tasks = engine.plan(files, target, output_dir=self.out_dir, merge=self.action.merge and len(files) > 1,
                                using=self.action.converter, options=options, overwrite=overwrite)
        except ConvertError as exc:
            self.error.setText(str(exc))
            return
        self._run(tasks)

    def _run(self, tasks: list[engine.Task]) -> None:
        self.progress_list.clear()
        self.tasks = tasks
        self.rows = [self.progress_list.add(StatusRow(_task_title(task), "기다리는 중", "wait")) for task in tasks]
        self.progress_title.setText(f"{self.action.title} — 변환하는 중…")
        self.progress_now.setText("")
        self.bar.setValue(0)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("취소")
        self.stack.setCurrentIndex(PROGRESS)
        self.worker = ConvertWorker(tasks, self)
        self.worker.task_started.connect(self._on_started)
        self.worker.task_progress.connect(self._on_progress)
        self.worker.task_done.connect(self._on_task_done)
        self.worker.all_done.connect(self._on_all_done)
        self.worker.start()

    def cancel(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.cancel_btn.setText("취소하는 중…")

    def _on_started(self, index: int, _label: str) -> None:
        total = len(self.rows)
        self.progress_now.setText(f"{index + 1}/{total} · {_task_title(self.tasks[index])}")
        self.rows[index].set_state("run", "변환하는 중…")

    def _on_progress(self, index: int, fraction: float) -> None:
        total = max(1, len(self.rows))
        self.bar.setValue(int((index + fraction) / total * 1000))
        self.rows[index].set_state("run", f"변환하는 중… {int(fraction * 100)}%")

    def _on_task_done(self, index: int, ok: bool, message: str) -> None:
        self.rows[index].set_state("ok" if ok else "fail", "완료" if ok else friendly_error(message))

    def _on_all_done(self, ok: int, failed: int) -> None:
        worker = self.worker
        worker.wait()
        self.worker = None
        if self._closing:
            self.close()
            return
        self._show_results(worker.results)

    def _show_results(self, results: list[engine.TaskResult]) -> None:
        done = [r for r in results if r.ok]
        failed = [r for r in results if not r.ok and not r.cancelled]
        cancelled = [r for r in results if r.cancelled]
        if cancelled:
            self.done_icon.setPixmap(theme.pixmap("x", 56, theme.MUTED))
            self.done_title.setText("변환을 취소했어요")
            self.done_sub.setText(f"끝난 {len(done)}개는 저장했어요." if done else "만들다 만 파일은 남기지 않았어요.")
        elif failed:
            self.done_icon.setPixmap(theme.pixmap("alert", 56, theme.WARNING))
            self.done_title.setText(f"{len(done)}개 완료, {len(failed)}개는 못 했어요" if done else "변환하지 못했어요")
            self.done_sub.setText("못 한 파일은 아래에 이유를 적어 두었어요.")
        else:
            self.done_icon.setPixmap(theme.pixmap("check-circle", 56, theme.SUCCESS))
            outputs = sum(len(r.outputs) for r in done)
            self.done_title.setText("완료했어요!" if len(done) == 1 else f"{len(done)}개 모두 완료했어요!")
            where = str(self.out_dir) if self.out_dir else "원본 파일과 같은 폴더"
            self.done_sub.setText(f"파일 {outputs}개를 만들었어요 · 저장 위치: {where}")
        self.done_list.clear()
        self._outputs: list[Path] = []
        for result in done:
            for out in result.outputs:
                size = human_size(out.stat().st_size) if out.exists() else ""
                detail = " · ".join(x for x in (size, result.note) if x)
                row = self.done_list.add(StatusRow(out.name, detail, "ok"))
                row.setToolTip(str(out))
                row.add_button("열기", lambda _=False, p=out: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
                self._outputs.append(out)
        for result in failed:
            row = self.done_list.add(StatusRow(_task_title(result.task), friendly_error(result.error or "실패"), "fail"))
            row.setToolTip(result.error or "")
        for result in cancelled:
            self.done_list.add(StatusRow(_task_title(result.task), "취소했어요", "cancel"))
        self.open_folder_btn.setEnabled(bool(self._outputs))
        self.stack.setCurrentIndex(DONE)

    def _open_folder(self) -> None:
        if self._outputs:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._outputs[0].parent)))

    # ================================================================ 설정 화면
    def open_settings(self, back_to: int) -> None:
        self._back_to = back_to
        self._refresh_settings_page()
        self.stack.setCurrentIndex(SETTINGS)

    def _refresh_settings_page(self) -> None:
        custom = self.default_out_dir is not None
        self.where_custom.setChecked(custom)
        self.where_same.setChecked(not custom)
        self.where_path.setText(str(self.default_out_dir) if custom else "(폴더를 고르세요)")

    def _pick_default_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "변환한 파일을 저장할 폴더", str(self.default_out_dir or Path.home()))
        if folder:
            self.default_out_dir = Path(folder)
            self.settings.setValue("simple/output_dir", folder)
            self.set_out_dir(self.default_out_dir)
            self._refresh_settings_page()

    def _save_default_dir(self, same: bool) -> None:
        if same:
            self.default_out_dir = None
            self.settings.setValue("simple/output_dir", "")
            self.set_out_dir(None)

    def open_advanced(self) -> None:
        from .main_window import MainWindow

        if self.advanced is None:
            self.advanced = MainWindow()
        self.advanced.show()
        self.advanced.raise_()

    # ================================================================ 창 전체에 끌어다 놓기 / 닫기
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and self.worker is None and self.stack.currentIndex() in (HOME, CHOOSE, DONE):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.add_files(paths)

    def closeEvent(self, event) -> None:
        if self.worker is not None:
            if not self._closing:
                answer = QMessageBox.question(self, "닫기", "변환하는 중이에요. 그만하고 닫을까요?")
                if answer != QMessageBox.StandardButton.Yes:
                    event.ignore()
                    return
                if self.worker is None:
                    super().closeEvent(event)
                    return
                self._closing = True  # 작업 스레드가 끝난 뒤에 닫는다 (도중에 창을 없애면 프로그램이 강제 종료됨)
                self.cancel()
            event.ignore()
            return
        super().closeEvent(event)


def _task_title(task: engine.Task) -> str:
    """진행·결과 줄에 보일 이름: 파일 하나면 그 이름, 합치기면 '첫 파일 외 N개 → 결과 이름'."""
    if len(task.inputs) == 1:
        return task.inputs[0].name
    return f"{task.inputs[0].name} 외 {len(task.inputs) - 1}개 → {task.output.name}"


def friendly_error(message: str) -> str:
    """오류 끝에 붙은 영어 기술 설명 괄호를 뗀다 (전체 문장은 마우스를 올리면 보인다).
    예) '이미지를 열 수 없습니다: a.jpg (cannot identify image file …)' → '이미지를 열 수 없습니다: a.jpg'"""
    main, sep, rest = message.partition(" (")
    if sep and rest.endswith(")") and sum(ch.isascii() for ch in rest) >= len(rest) * 0.6:
        return main
    return message


def _pil_to_pixmap(image):
    """Pillow 그림 → QPixmap (프로그램 아이콘을 화면 위쪽에 그대로 쓰기 위해)."""
    import io

    from PySide6.QtGui import QPixmap

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    pm = QPixmap()
    pm.loadFromData(buf.getvalue(), "PNG")
    return pm
