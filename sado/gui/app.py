"""Sado ish stoli ilovasi (PySide6)."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QFont, QIcon, QImage, QPixmap, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QBrush, QColor

from .. import __version__
from ..config import LANG_NAMES, ROOT, load_config, load_phrases, phrase_map
from ..profile import LockedError, PinError, Profile, import_profile, list_profiles
from ..recognizer import DTWRecognizer, gate_decision, leave_one_out
from .. import llm as L
from .. import voice as V
from .mathview import MathPanel
from .worker import RecognizerThread, Worker

ICON = ROOT / "assets" / "sado.ico"

STYLE = """
QWidget { font-size: 14px; }
QMainWindow, QDialog { background: #f6f7f9; }
QPushButton { padding: 8px 14px; border-radius: 8px; border: 1px solid #c9ced6; background: #fff; }
QPushButton:hover { background: #eef3ff; }
QPushButton#primary { background: #2563eb; color: white; border: none; font-weight: 600; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#danger { background: #dc2626; color: white; border: none; font-weight: 600; }
QPushButton#cand { font-size: 20px; padding: 14px; text-align: left; }
QLabel#big { font-size: 40px; font-weight: 700; color: #111827; }
QLabel#prompt { font-size: 30px; font-weight: 700; color: #1d4ed8; }
QLabel#dots { font-size: 26px; color: #16a34a; letter-spacing: 2px; }
QLabel#count { font-size: 18px; font-weight: 600; }
QStatusBar QLabel { font-size: 13px; padding: 0 8px; }
QLabel#warn { color: #b45309; font-weight: 600; }
QLabel#muted { color: #6b7280; }
QTabWidget::pane { border: 1px solid #d9dde3; border-radius: 8px; background: white; }
QTabBar::tab { padding: 8px 16px; }
QGroupBox { font-weight: 600; border: 1px solid #d9dde3; border-radius: 8px; margin-top: 12px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
"""


def apply_light_theme(app: QApplication) -> None:
    """Windows qorong'i rejimida ham matnlar ko'rinishi uchun yorug' palitra."""
    from PySide6.QtGui import QColor, QPalette
    app.setStyle("Fusion")
    pal = QPalette()
    R = QPalette.ColorRole
    for role, col in [(R.Window, "#f6f7f9"), (R.WindowText, "#111827"), (R.Base, "#ffffff"),
                      (R.AlternateBase, "#f3f4f6"), (R.Text, "#111827"), (R.Button, "#ffffff"),
                      (R.ButtonText, "#111827"), (R.Highlight, "#2563eb"),
                      (R.HighlightedText, "#ffffff"), (R.ToolTipBase, "#ffffff"),
                      (R.ToolTipText, "#111827"), (R.PlaceholderText, "#9ca3af")]:
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)


def key(lang: str, pid: str) -> str:
    return f"{lang}:{pid}"


# ---------------------------------------------------------------- Kirish oynasi
class LoginDialog(QDialog):
    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self.profile: Profile | None = None
        self.setWindowTitle("Sado — mijozni tanlang")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        t = QLabel("Sado")
        t.setObjectName("big")
        lay.addWidget(t)
        sub = QLabel("Lab harakatidan ovoz — internetsiz. Mijozni tanlang yoki yangisini qo'shing.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.open_selected)
        lay.addWidget(self.list)
        row = QHBoxLayout()
        b_open = QPushButton("Ochish")
        b_open.setObjectName("primary")
        b_open.clicked.connect(self.open_selected)
        b_new = QPushButton("Yangi mijoz")
        b_new.clicked.connect(self.new_profile)
        b_imp = QPushButton("Import…")
        b_imp.clicked.connect(self.import_prof)
        for b in (b_open, b_new, b_imp):
            row.addWidget(b)
        lay.addLayout(row)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for p in list_profiles():
            it = QListWidgetItem(f"{p['name']}    ·  {p['id'][:8]}  ·  {', '.join(p['languages'])}")
            it.setData(Qt.ItemDataRole.UserRole, p["id"])
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def open_selected(self) -> None:
        it = self.list.currentItem()
        if not it:
            return
        pin, ok = QInputDialog.getText(self, "PIN", "PIN-kodni kiriting:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        try:
            self.profile = Profile.open(it.data(Qt.ItemDataRole.UserRole), pin, self.cfg)
            self.accept()
        except (PinError, LockedError) as e:
            QMessageBox.warning(self, "Kirish", str(e))

    def new_profile(self) -> None:
        d = QDialog(self)
        d.setWindowTitle("Yangi mijoz")
        f = QFormLayout(d)
        name = QLineEdit()
        name.setPlaceholderText("Ism yoki taxallus")
        pin1, pin2 = QLineEdit(), QLineEdit()
        for p in (pin1, pin2):
            p.setEchoMode(QLineEdit.EchoMode.Password)
            p.setMaxLength(8)
        langs = {code: QCheckBox(n) for code, n in LANG_NAMES.items()}
        langs["uz"].setChecked(True)
        lrow = QHBoxLayout()
        for c in langs.values():
            lrow.addWidget(c)
        f.addRow("Ism:", name)
        f.addRow("PIN (4–8 raqam):", pin1)
        f.addRow("PIN qayta:", pin2)
        f.addRow("Tillar:", lrow)
        note = QLabel("PIN hech qayerda saqlanmaydi. Unutilsa, profilni ochib bo'lmaydi.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        f.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        if not name.text().strip():
            QMessageBox.warning(self, "Xato", "Ism kiriting")
            return
        if pin1.text() != pin2.text():
            QMessageBox.warning(self, "Xato", "PIN-kodlar mos emas")
            return
        sel = [c for c, cb in langs.items() if cb.isChecked()] or ["uz"]
        try:
            self.profile = Profile.create(name.text().strip(), pin1.text(), sel, self.cfg)
            self.accept()
        except PinError as e:
            QMessageBox.warning(self, "Xato", str(e))

    def import_prof(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "Profil fayli", "", "Sado profili (*.sadoprofile)")
        if fn:
            try:
                import_profile(Path(fn))
                self.refresh()
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Import", str(e))


# ---------------------------------------------------------------- Asosiy oyna
class Bus(QObject):
    tts_done = Signal(str, str, bool)   # lang, pid, ok
    llm_done = Signal(object, object)   # natija dict, slotlar
    llm_status = Signal(bool)
    measured = Signal(object)


class MainWindow(QMainWindow):
    MODE_LIVE, MODE_ENROLL, MODE_IDLE = "live", "enroll", "idle"

    def __init__(self, cfg: dict, profile: Profile):
        super().__init__()
        self.cfg = cfg
        self.p = profile
        self.rec = DTWRecognizer(cfg["recognizer"])
        V.setup_tts(cfg, ROOT)
        self.player = V.Player()
        self.recorder = V.Recorder()
        self.bus = Bus()
        self.bus.tts_done.connect(self._tts_done)
        self.bus.llm_done.connect(self._llm_done)
        self.bus.llm_status.connect(self._llm_status)
        self.bus.measured.connect(self._measured)
        self.slots: list[list[str]] = []      # gap rejimi: har bo'lak uchun top-3 ibora id
        self.slot_seqs: list = []
        self.llm_ok = False
        self.sentence_timer = QTimer(self)
        self.sentence_timer.setSingleShot(True)
        self.sentence_timer.timeout.connect(self.finish_sentence)
        self.mode = self.MODE_LIVE
        self.last_seq = None
        self.last_result = None
        self.enroll_queue: list[str] = []
        self.enroll_target = 0
        self.enroll_done = 0
        self.recording_pid: str | None = None
        langs = profile.meta["languages"]
        self.speak_lang = cfg["default_speak_lang"] if cfg["default_speak_lang"] in langs else langs[0]
        self.voice_lang = cfg["default_voice_lang"] if cfg["default_voice_lang"] in langs else langs[0]

        self.setWindowTitle(f"Sado {__version__} — {profile.meta['name']}")
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))
        scr = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1400, scr.width()), min(820, scr.height()))
        self.setMinimumSize(900, 560)

        split = QSplitter()
        split.setChildrenCollapsible(False)
        left = QScrollArea()
        left.setWidgetResizable(True)
        left.setFrameShape(QScrollArea.Shape.NoFrame)
        left.setWidget(self._build_camera_panel())
        left.setMinimumWidth(380)
        split.addWidget(left)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_live_tab(), "Jonli")
        self.tabs.addTab(self._build_enroll_tab(), "Kalibrovka")
        self.tabs.addTab(self._build_voice_tab(), "Ovoz banki")
        st = QScrollArea()
        st.setWidgetResizable(True)
        st.setFrameShape(QScrollArea.Shape.NoFrame)
        st.setWidget(self._build_stats_tab())
        self.tabs.addTab(st, "Natija va sozlamalar")
        self.tabs.currentChanged.connect(self._tab_changed)
        split.addWidget(self.tabs)
        self.tabs.setMinimumWidth(480)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 6)
        split.setSizes([int(self.width() * 0.42), int(self.width() * 0.58)])
        self.setCentralWidget(split)
        self._build_statusbar()

        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.repeat_last)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.cancel_current)

        self.rthread = RecognizerThread(self.rec)
        self.rthread.done.connect(self._on_recognized)
        self.rthread.start()
        self.worker = Worker(cfg)
        self.worker.frame.connect(self._on_frame)
        self.worker.mouth.connect(self._on_mouth)
        self.worker.feat.connect(self.math.push)
        self.worker.status.connect(self._on_status)
        self.worker.segment.connect(self._on_segment)
        self.worker.vad_start.connect(lambda: self.vad_lbl.setText("● gapiryapti…"))
        self.worker.error.connect(lambda m: QMessageBox.critical(self, "Kamera / model", m))
        self.worker.start()
        self._refresh_all()
        threading.Thread(target=self._llm_probe, daemon=True).start()

    def _llm_probe(self) -> None:
        lc = self.cfg.get("llm", {})
        ok = bool(lc.get("enabled")) and L.available(lc.get("model", ""))
        self.bus.llm_status.emit(ok)
        if ok:
            L.warmup(lc["model"])   # modelni xotiraga oldindan yuklash

    def _llm_status(self, ok: bool) -> None:
        self.llm_ok = ok
        self.sentence_cb.setEnabled(ok)
        self.llm_lbl.setText(f"LLM: {self.cfg['llm']['model']} — "
                             + ("tayyor (lokal Ollama)" if ok else "topilmadi (Ollama ishga tushmagan)"))

    # ---------------- kamera paneli
    def _build_camera_panel(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.video = QLabel("Kamera ishga tushmoqda…")
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video.setMinimumSize(320, 220)
        self.video.setStyleSheet("background:#111827;color:#9ca3af;border-radius:10px;")
        v.addWidget(self.video, 1)
        row = QHBoxLayout()
        self.fps_lbl = QLabel("FPS —")
        self.vad_lbl = QLabel("○ jim")
        self.act_bar = QProgressBar()
        self.act_bar.setRange(0, 100)
        self.act_bar.setTextVisible(False)
        self.act_bar.setMaximumHeight(10)
        row.addWidget(self.fps_lbl)
        row.addWidget(self.vad_lbl)
        row.addWidget(QLabel("harakat:"))
        row.addWidget(self.act_bar, 1)
        v.addLayout(row)
        self.warn_lbl = QLabel("")
        self.warn_lbl.setObjectName("warn")
        self.warn_lbl.setWordWrap(True)
        v.addWidget(self.warn_lbl)
        self.math = MathPanel()
        v.addWidget(self.math)
        return w

    # ---------------- Jonli
    def _build_live_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        langs = self.p.meta["languages"]
        row = QHBoxLayout()
        self.speak_cb = QComboBox()
        self.voice_cb = QComboBox()
        for c in langs:
            self.speak_cb.addItem(LANG_NAMES[c], c)
            self.voice_cb.addItem(LANG_NAMES[c], c)
        self.speak_cb.setCurrentIndex(langs.index(self.speak_lang))
        self.voice_cb.setCurrentIndex(langs.index(self.voice_lang))
        self.speak_cb.currentIndexChanged.connect(self._lang_changed)
        self.voice_cb.currentIndexChanged.connect(self._lang_changed)
        row.addWidget(QLabel("Gapirish tili:"))
        row.addWidget(self.speak_cb)
        row.addSpacing(16)
        row.addWidget(QLabel("Ovoz tili:"))
        row.addWidget(self.voice_cb)
        row.addStretch()
        v.addLayout(row)

        self.result_lbl = QLabel("Ovozsiz gapiring…")
        self.result_lbl.setObjectName("big")
        self.result_lbl.setWordWrap(True)
        self.result_lbl.setMinimumHeight(110)
        v.addWidget(self.result_lbl)
        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("muted")
        v.addWidget(self.sub_lbl)

        self.cand_btns = []
        for i in range(3):
            b = QPushButton("")
            b.setObjectName("cand")
            b.setVisible(False)
            b.clicked.connect(lambda _=False, i=i: self.choose(i))
            self.cand_btns.append(b)
            v.addWidget(b)

        row2 = QHBoxLayout()
        b_rep = QPushButton("Takrorla (Probel)")
        b_rep.clicked.connect(self.repeat_last)
        b_can = QPushButton("Bekor qil (Esc)")
        b_can.clicked.connect(self.cancel_current)
        self.learn_cb = QCheckBox("Tasdiqlangan gapdan o'rganish")
        self.learn_cb.setChecked(True)
        row2.addWidget(b_rep)
        row2.addWidget(b_can)
        row2.addStretch()
        row2.addWidget(self.learn_cb)
        v.addLayout(row2)

        g = QGroupBox("Gap rejimi — bir nechta bo'lakni ketma-ket ayting, LLM to'g'ri gap tuzadi")
        gl = QVBoxLayout(g)
        r3 = QHBoxLayout()
        self.sentence_cb = QCheckBox("Yoqish")
        self.sentence_cb.setEnabled(False)
        self.sentence_cb.toggled.connect(lambda on: self.clear_sentence())
        b_fin = QPushButton("Gapni yakunlash")
        b_fin.clicked.connect(self.finish_sentence)
        b_clr = QPushButton("Tozalash")
        b_clr.clicked.connect(self.clear_sentence)
        r3.addWidget(self.sentence_cb)
        r3.addStretch()
        r3.addWidget(b_fin)
        r3.addWidget(b_clr)
        gl.addLayout(r3)
        self.slots_lbl = QLabel("")
        self.slots_lbl.setWordWrap(True)
        self.slots_lbl.setStyleSheet("font-size:16px;")
        gl.addWidget(self.slots_lbl)
        sr = QHBoxLayout()
        self.say_btn = QPushButton("✓ Shu gapni ayt")
        self.say_btn.setObjectName("primary")
        self.say_btn.clicked.connect(lambda: self._say_sentence(use_llm=True))
        self.raw_btn = QPushButton("Bo'laklarni o'zgarishsiz ayt")
        self.raw_btn.clicked.connect(lambda: self._say_sentence(use_llm=False))
        self.drop_btn = QPushButton("✕ Bekor")
        self.drop_btn.clicked.connect(self._drop_sentence)
        for b in (self.say_btn, self.raw_btn, self.drop_btn):
            b.setVisible(False)
            sr.addWidget(b)
        sr.addStretch()
        gl.addLayout(sr)
        self.pending_sentence = None
        self.llm_lbl = QLabel("LLM: tekshirilmoqda…")
        self.llm_lbl.setObjectName("muted")
        gl.addWidget(self.llm_lbl)
        v.addWidget(g)

        self.emg_box = QGroupBox("Shoshilinch iboralar (qo'lda bosilsa darhol aytiladi; "
                                 "lab orqali tanilsa — faqat tasdiqdan keyin)")
        self.emg_grid = QGridLayout(self.emg_box)
        v.addWidget(self.emg_box)
        self.metrics_lbl = QLabel("")
        self.metrics_lbl.setObjectName("muted")
        v.addWidget(self.metrics_lbl)
        v.addStretch()
        return w

    def _fill_emergency(self) -> None:
        while self.emg_grid.count():
            it = self.emg_grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        emg = [p for p in load_phrases(self.speak_lang) if p.emergency]
        for i, ph in enumerate(emg):
            b = QPushButton(ph.text)
            b.setObjectName("danger")
            b.clicked.connect(lambda _=False, pid=ph.id: self.speak(pid, confirmed=False))
            self.emg_grid.addWidget(b, i // 3, i % 3)

    # ---------------- Kalibrovka
    def _build_enroll_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        info = QLabel("Har iborani ekranda ko'rib, ovozsiz (faqat lab bilan) aniq ayting. "
                      "Gap tugagach 0,5 soniya jim turing — namuna avtomatik saqlanadi.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        v.addWidget(info)
        self.prompt_lbl = QLabel("")
        self.prompt_lbl.setObjectName("prompt")
        self.prompt_lbl.setWordWrap(True)
        self.prompt_lbl.setMinimumHeight(90)
        v.addWidget(self.prompt_lbl)
        prow = QHBoxLayout()
        self.enroll_dots = QLabel("")
        self.enroll_dots.setObjectName("dots")
        self.enroll_prog = QLabel("")
        self.enroll_prog.setObjectName("count")
        prow.addWidget(self.enroll_dots)
        prow.addWidget(self.enroll_prog)
        prow.addStretch()
        v.addLayout(prow)

        self.stage_prog = QProgressBar()
        self.stage_prog.setFormat("Bosqich: %v / %m takror  (%p%)")
        self.stage_prog.setMinimumHeight(26)
        v.addWidget(self.stage_prog)
        self.phr_prog = QProgressBar()
        self.phr_prog.setFormat("Tugallangan iboralar: %v / %m")
        self.phr_prog.setMinimumHeight(22)
        v.addWidget(self.phr_prog)

        row0 = QHBoxLayout()
        row0.addWidget(QLabel("Bosqich:"))
        self.stage_cb = QComboBox()
        n1 = int(self.cfg.get("enroll", {}).get("stage1_count", 30))
        self.stage_cb.addItem(f"1-bosqich: {n1} ta asosiy ibora", 1)
        self.stage_cb.addItem(f"2-bosqich (ixtiyoriy): barcha {len(load_phrases('uz'))} ta ibora", 2)
        self.stage_cb.currentIndexChanged.connect(lambda _: self._refresh_enroll())
        row0.addWidget(self.stage_cb)
        row0.addSpacing(16)
        row0.addWidget(QLabel("Har ibora necha marta:"))
        self.rep_spin = QSpinBox()
        self.rep_spin.setRange(3, 20)
        self.rep_spin.setValue(int(self.cfg.get("enroll", {}).get("repeats", 10)))
        self.rep_spin.valueChanged.connect(lambda _: self._refresh_enroll())
        row0.addWidget(self.rep_spin)
        row0.addStretch()
        v.addLayout(row0)

        row = QGridLayout()
        b_all = QPushButton("Bosqichni boshlash / davom ettirish")
        b_all.setObjectName("primary")
        b_all.clicked.connect(self.enroll_missing)
        b_sel = QPushButton("Tanlanganni yozish")
        b_sel.clicked.connect(self.enroll_selected)
        b_undo = QPushButton("Oxirgisini bekor qilish")
        b_undo.clicked.connect(self.enroll_undo)
        b_skip = QPushButton("O'tkazib yuborish")
        b_skip.clicked.connect(self.enroll_skip)
        b_stop = QPushButton("To'xtatish")
        b_stop.clicked.connect(self.enroll_stop)
        b_del = QPushButton("Namunalarni o'chirish")
        b_del.clicked.connect(self.enroll_delete)
        for i, b in enumerate((b_all, b_sel, b_undo, b_skip, b_stop, b_del)):
            row.addWidget(b, i // 3, i % 3)
        v.addLayout(row)

        self.enroll_tbl = QTableWidget(0, 3)
        self.enroll_tbl.setHorizontalHeaderLabels(["Ibora", "Yozildi", "id"])
        self.enroll_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.enroll_tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.enroll_tbl.setColumnHidden(2, True)
        self.enroll_tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.enroll_tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        v.addWidget(self.enroll_tbl, 1)
        return w

    # ---------------- Ovoz banki
    def _build_voice_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        info = QLabel("Har ibora mijozning (yoki roziligi bilan yaqinining) ovozida oldindan yoziladi. "
                      "Jonli rejimda tayyor fayl darhol ijro etiladi. Fayllar shifrlangan holda saqlanadi.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        v.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel("Til:"))
        self.vb_lang = QComboBox()
        for c in self.p.meta["languages"]:
            self.vb_lang.addItem(LANG_NAMES[c], c)
        self.vb_lang.currentIndexChanged.connect(self._refresh_voice)
        row.addWidget(self.vb_lang)
        row.addStretch()
        v.addLayout(row)
        row2 = QGridLayout()
        self.rec_btn = QPushButton("● Yozish")
        self.rec_btn.setObjectName("primary")
        self.rec_btn.clicked.connect(self.toggle_record)
        b_file = QPushButton("Fayldan…")
        b_file.clicked.connect(self.voice_from_file)
        b_play = QPushButton("▶ Tinglash")
        b_play.clicked.connect(self.voice_play)
        b_del = QPushButton("O'chirish")
        b_del.clicked.connect(self.voice_delete)
        self.tts_btn = QPushButton("Yetishmaganini oflayn ovoz bilan")
        self.tts_btn.clicked.connect(self.voice_fill_tts)
        for i, b in enumerate((self.rec_btn, b_file, b_play, b_del)):
            row2.addWidget(b, 0, i)
        row2.addWidget(self.tts_btn, 1, 0, 1, 4)
        v.addLayout(row2)
        self.vb_tbl = QTableWidget(0, 3)
        self.vb_tbl.setHorizontalHeaderLabels(["Ibora", "Ovoz", "id"])
        self.vb_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.vb_tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.vb_tbl.setColumnHidden(2, True)
        self.vb_tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.vb_tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        v.addWidget(self.vb_tbl, 1)
        return w

    # ---------------- Natija va sozlamalar
    def _build_stats_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Aniqlik (shu mijoz namunalarida, birini chiqarib tekshirish)")
        gl = QVBoxLayout(g)
        self.acc_lbl = QLabel("Hali o'lchanmagan")
        self.acc_lbl.setStyleSheet("font-size:18px;")
        b = QPushButton("Aniqlikni o'lchash")
        b.clicked.connect(self.measure)
        gl.addWidget(self.acc_lbl)
        gl.addWidget(b)
        v.addWidget(g)

        g2 = QGroupBox("Tanuvchi sozlamalari")
        f = QFormLayout(g2)
        rc = self.cfg["recognizer"]
        self.sp_margin = QDoubleSpinBox()
        self.sp_margin.setRange(0.0, 1.0)
        self.sp_margin.setSingleStep(0.02)
        self.sp_margin.setValue(rc["auto_margin"])
        self.sp_reject = QDoubleSpinBox()
        self.sp_reject.setRange(1.0, 5.0)
        self.sp_reject.setSingleStep(0.1)
        self.sp_reject.setValue(float(rc.get("reject_factor", 2.0)))
        self.sp_margin.valueChanged.connect(lambda x: rc.__setitem__("auto_margin", x))
        self.sp_reject.valueChanged.connect(self._set_reject)
        f.addRow("Avtomatik aytish uchun margin ≥", self.sp_margin)
        f.addRow("“Tushunmadim” chegarasi (odatiy farqdan necha baravar) >", self.sp_reject)
        hint = QLabel("Margin katta = kamroq xato, lekin ko'proq tasdiqlash so'raladi.")
        hint.setObjectName("muted")
        f.addRow(hint)
        v.addWidget(g2)

        g4 = QGroupBox("Ma'lumotlar bazasi (samples.db, har qator AES-256-GCM)")
        g4l = QVBoxLayout(g4)
        self.db_lbl = QLabel("")
        g4l.addWidget(self.db_lbl)
        v.addWidget(g4)

        g5 = QGroupBox("Ishlatilayotgan modellar (hammasi shu kompyuterda)")
        g5l = QVBoxLayout(g5)
        models_txt = "\n".join([
            "1. MediaPipe Face Landmarker (Google, float16, 3,7 MB) — 478 yuz nuqtasi + 52 ifoda",
            "2. O'z matematik modelimiz: 219 o'lchamli xususiyat + piksel DCT + DTW (neyron tarmoqsiz)",
            f"3. LLM: {self.cfg['llm']['model']} (Ollama, lokal) — bo'laklardan to'g'ri gap tuzadi",
            "4. Ovoz: mijozning o'z yozuvlari; yo'q bo'lsa oflayn TTS (uz: Silero, ru/en: Windows)",
            "Keyingi (v1): Auto-AVSR lab o'qish enkoderi — bazadagi og'iz tasvirlarida moslashtiriladi",
        ])
        ml = QLabel(models_txt)
        ml.setWordWrap(True)
        g5l.addWidget(ml)
        v.addWidget(g5)

        g3 = QGroupBox("Profil")
        h = QHBoxLayout(g3)
        b_exp = QPushButton("Shifrlangan eksport…")
        b_exp.clicked.connect(self.export_profile)
        h.addWidget(QLabel(f"ID: {self.p.id}"))
        h.addStretch()
        h.addWidget(b_exp)
        v.addWidget(g3)
        priv = QLabel("Maxfiylik: to'liq yuz videosi hech qachon saqlanmaydi — faqat lab raqamlari "
                      "(shifrlangan). Ilova ishlash paytida internetga chiqmaydi.")
        priv.setWordWrap(True)
        priv.setObjectName("muted")
        v.addWidget(priv)
        v.addStretch()
        return w

    # ================================================================ hodisalar
    def _on_frame(self, img: QImage) -> None:
        pm = QPixmap.fromImage(img).scaled(self.video.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.FastTransformation)
        self.video.setPixmap(pm)
        self.worker.ui_busy = False

    def _on_mouth(self, img: QImage) -> None:
        self.math.set_mouth(img)

    def _on_status(self, s: dict) -> None:
        self.fps_lbl.setText(f"FPS {s['fps']:.0f} · {s['proc_ms']:.0f} ms")
        self.act_bar.setValue(int(min(1.0, s["activity"] / 0.15) * 100))
        if not s["active"]:
            self.vad_lbl.setText("○ jim")
        w = list(s["warnings"])
        if 0 < s["fps"] < 20:
            w.append(f"Kamera {s['fps']:.0f} kadr/s — xonani yoritsangiz 30 kadr/s bo'ladi, aniqlik oshadi")
        self.warn_lbl.setText("  ·  ".join(w))

    def _tab_changed(self, idx: int) -> None:
        if idx == 0:
            self.mode = self.MODE_LIVE
        elif idx == 1:
            self.mode = self.MODE_ENROLL if self.enroll_queue else self.MODE_IDLE
        else:
            self.mode = self.MODE_IDLE

    def _lang_changed(self) -> None:
        self.speak_lang = self.speak_cb.currentData()
        self.voice_lang = self.voice_cb.currentData()
        self._refresh_all()

    def _templates_for_lang(self) -> dict:
        pre = self.speak_lang + ":"
        return {k[len(pre):]: v for k, v in self.p.templates.items() if k.startswith(pre)}

    def _on_segment(self, seq, rois, t_end: float) -> None:
        self.vad_lbl.setText("○ jim")
        self.math.show_segment(seq)
        if self.mode == self.MODE_ENROLL:
            self._enroll_add(seq, rois)
        elif self.mode == self.MODE_LIVE:
            tmpl = self._templates_for_lang()
            if not tmpl:
                self.result_lbl.setText("Avval “Kalibrovka” bo'limida iboralarni yozing")
                return
            self.vad_lbl.setText("◌ tanilmoqda…")
            # ro'yxatlar nusxasi: fon oqimi ishlayotganda asosiy oqim ularni o'zgartirishi mumkin
            self.rthread.submit(seq, {k: list(v) for k, v in tmpl.items()}, t_end)

    def _on_recognized(self, r, seq, t_end: float) -> None:
        self.vad_lbl.setText("○ jim")
        if self.mode != self.MODE_LIVE:
            return
        if self.sentence_cb.isChecked() and r.candidates and r.decision != "reject":
            self._add_slot(r, seq)
            return
        self._show_result(r, seq, t_end)

    # ================================================================ jonli rejim
    def _show_result(self, r, seq, t_end: float) -> None:
        if r.decision == "empty":
            return
        self.last_seq = seq
        self.last_result = r
        pm = phrase_map(self.speak_lang)
        for b in self.cand_btns:
            b.setVisible(False)
            b.setObjectName("cand")
            b.setStyle(b.style())
        emergency = {pid for pid, ph in pm.items() if ph.emergency}
        decision = gate_decision(r.decision, r.candidates[0].phrase_id if r.candidates else None, emergency)
        if decision == "confirm":
            top = r.candidates[0].phrase_id
            self.result_lbl.setText(f"⚠ {pm[top].text}?")
            self.sub_lbl.setText("Shoshilinch ibora — avtomatik aytilmaydi. To'g'ri bo'lsa bosing.")
            for b, c in zip(self.cand_btns, r.candidates):
                b.setText(pm[c.phrase_id].text if c.phrase_id in pm else c.phrase_id)
                b.setVisible(True)
            self.cand_btns[0].setObjectName("danger")
            self.cand_btns[0].setStyle(self.cand_btns[0].style())
        elif r.decision == "reject":
            self.result_lbl.setText("Tushunmadim, qaytaring")
            self.sub_lbl.setText("")
            self.speak("tushunmadim", confirmed=False, quiet_missing=True)
        elif r.decision == "auto":
            pid = r.candidates[0].phrase_id
            self.speak(pid, confirmed=True)
        else:
            self.result_lbl.setText("Qaysi birini aytdingiz?")
            self.sub_lbl.setText("Variantni bosing")
            for b, c in zip(self.cand_btns, r.candidates):
                b.setText(f"{pm[c.phrase_id].text if c.phrase_id in pm else c.phrase_id}")
                b.setVisible(True)
        total = (time.monotonic() - t_end) * 1000
        self.metrics_lbl.setText(
            f"qaror: {decision}  ·  margin {r.margin:.2f}  ·  eng yaqin masofa "
            f"{r.candidates[0].distance:.2f} (chegara {self.rec.reject:.2f})  ·  DTW {r.ms:.0f} ms  ·  gap tugaganidan javobgacha "
            f"{total + self.cfg['vad']['end_silence_s'] * 1000:.0f} ms")

    def choose(self, i: int) -> None:
        if self.last_result and i < len(self.last_result.candidates):
            pid = self.last_result.candidates[i].phrase_id
            for b in self.cand_btns:
                b.setVisible(False)
            self.speak(pid, confirmed=True)

    def speak(self, pid: str, confirmed: bool, quiet_missing: bool = False) -> None:
        sp = phrase_map(self.speak_lang).get(pid)
        vp = phrase_map(self.voice_lang).get(pid)
        self.result_lbl.setText(sp.text if sp else pid)
        self.sub_lbl.setText(f"({LANG_NAMES[self.voice_lang]}: {vp.text})"
                             if vp and self.voice_lang != self.speak_lang else "")
        wav = self.p.load_voice(self.voice_lang, pid)
        if wav:
            self.player.play(wav)
        elif V.tts_available(self.voice_lang) and vp:
            self._tts_async(self.voice_lang, pid, vp.text, play=True)
        elif not quiet_missing:
            self.player.beep()
            self.sub_lbl.setText(self.sub_lbl.text() + "  [bu ibora uchun ovoz yozilmagan]")
        self.last_spoken = pid
        self.p.audit("ibora aytildi")  # matn yozilmaydi
        if confirmed and self.learn_cb.isChecked() and self.last_seq is not None:
            self.p.add_template(key(self.speak_lang, pid), self.last_seq, src="learn")
            self.last_seq = None
            self._refresh_enroll()

    def repeat_last(self) -> None:
        """Probel: faqat haqiqatan aytilgan oxirgi iborani takrorlaydi (tasdiqlanmagan variantni emas)."""
        pid = getattr(self, "last_spoken", None)
        if self.tabs.currentIndex() == 0 and pid:
            self.speak(pid, confirmed=False, quiet_missing=True)

    def _set_reject(self, x: float) -> None:
        self.cfg["recognizer"]["reject_factor"] = x
        self.rec._cache_key = None   # keyingi tanishda chegara qayta hisoblanadi

    def _refresh_db(self) -> None:
        d = self.p.db_stats()
        self.db_lbl.setText(f"{d['samples']} ta namuna · {d['frames']} kadr · "
                            f"og'iz tasviri bilan: {d['with_roi']} · {d['mb']:.1f} MB")

    # ================================================================ gap rejimi (LLM)
    def _add_slot(self, r, seq) -> None:
        self.slots.append([c.phrase_id for c in r.candidates[:3]])
        self.slot_seqs.append(seq)
        pm = phrase_map(self.speak_lang)
        parts = []
        for i, s in enumerate(self.slots, 1):
            opts = " / ".join(pm[x].text if x in pm else x for x in s)
            parts.append(f"<b>{i}.</b> {opts}")
        self.slots_lbl.setText("<br>".join(parts))
        self.result_lbl.setText("…")
        self.sentence_timer.start(int(float(self.cfg["llm"].get("pause_s", 2.5)) * 1000))

    def clear_sentence(self) -> None:
        self.slots, self.slot_seqs = [], []
        self.slots_lbl.setText("")
        self.sentence_timer.stop()

    def finish_sentence(self) -> None:
        self.sentence_timer.stop()
        if not self.slots:
            return
        pm = phrase_map(self.speak_lang)
        pairs = [([(x, pm[x].text) for x in s if x in pm], q) for s, q in zip(self.slots, self.slot_seqs)]
        pairs = [(s, q) for s, q in pairs if s]   # bo'lak va uning yozuvi birga filtrlanadi
        self.slot_seqs = [q for _, q in pairs]
        slots = [s for s, _ in pairs]
        if not slots:
            self.clear_sentence()
            return
        if len(slots) == 1:   # bitta bo'lak — LLM shart emas
            self._llm_done({"choice": [0], "text": slots[0][0][1], "voice_text": "", "llm": False}, slots)
            return
        self.result_lbl.setText("LLM gap tuzmoqda…")
        lc, sl, vl = self.cfg["llm"], self.speak_lang, self.voice_lang
        t0 = time.monotonic()

        def job():
            res = L.build_sentence(lc["model"], slots, sl, vl, float(lc.get("timeout_s", 25)))
            res["ms"] = (time.monotonic() - t0) * 1000
            self.bus.llm_done.emit(res, slots)
        threading.Thread(target=job, daemon=True).start()

    def _llm_done(self, res: dict, slots) -> None:
        """Xavfsizlik qoidasi: LLM tuzgan gap HECH QACHON o'zi aytilmaydi. LLM gapni "chiroyli" qilib
        ma'nosini o'zgartirishi mumkin — shuning uchun gap ekranda ko'rsatiladi va faqat tasdiqdan
        keyin aytiladi. Muqobil: bo'laklarning o'zini (LLM'siz) aytish."""
        text = res["text"]
        chosen = [s[c][0] for s, c in zip(slots, res["choice"]) if s]
        raw = " + ".join(s[c][1] for s, c in zip(slots, res["choice"]) if s)
        vt = res.get("voice_text") or ""
        self.pending_sentence = {"text": text, "voice_text": vt, "chosen": chosen,
                                 "raw_ids": [s[0][0] for s in slots if s]}
        self.result_lbl.setText(text + "  ?")
        self.sub_lbl.setText(f"Bo'laklar: {raw}" + (f"   ·   ({LANG_NAMES[self.voice_lang]}: {vt})" if vt else "")
                             + (f"   ·   LLM {res.get('ms', 0):.0f} ms" if res.get("llm") else ""))
        for b in (self.say_btn, self.raw_btn, self.drop_btn):
            b.setVisible(True)
        self.slots_lbl.setText("Gap tayyor — tasdiqlang yoki bekor qiling.")
        self.sentence_timer.stop()

    def _say_sentence(self, use_llm: bool) -> None:
        ps = self.pending_sentence
        if not ps:
            return
        self._hide_sentence_buttons()
        if use_llm:
            ids, text, say = ps["chosen"], ps["text"], ps["voice_text"] or ps["text"]
        else:   # LLM'siz: har bo'lakning eng ishonchli varianti, o'zgarishsiz
            pm = phrase_map(self.voice_lang)
            ids = ps["raw_ids"]
            text = say = " ".join(pm[i].text for i in ids if i in pm)
        self.result_lbl.setText(text)
        # Ovoz: tayyor yozuvlar ketma-ket; yo'q bo'lsa oflayn TTS (uz Silero, ru/en Windows) butun gapni o'qiydi
        wavs = [self.p.load_voice(self.voice_lang, pid) for pid in ids]
        if wavs and all(wavs):
            self._play_sequence(wavs)
        elif V.tts_available(self.voice_lang):
            lang = self.voice_lang
            threading.Thread(target=lambda: self.player.play(V.tts(say, lang)), daemon=True).start()
        else:
            self.player.beep()
        # LLM tanlovi o'rganishga qo'shilmaydi (xato bo'lak bazani "zaharlashi" mumkin).
        self.p.audit("gap aytildi (tasdiqlangan)")
        self.clear_sentence()

    def _drop_sentence(self) -> None:
        self._hide_sentence_buttons()
        self.result_lbl.setText("Bekor qilindi")
        self.sub_lbl.setText("")
        self.clear_sentence()

    def _hide_sentence_buttons(self) -> None:
        self.pending_sentence = None
        for b in (self.say_btn, self.raw_btn, self.drop_btn):
            b.setVisible(False)

    def _play_sequence(self, wavs: list[bytes]) -> None:
        import io
        import numpy as np
        import soundfile as sf
        parts, sr0 = [], None
        for w in wavs:
            a, sr = sf.read(io.BytesIO(w), dtype="float32")
            if a.ndim > 1:
                a = a.mean(1)
            if sr0 is None:
                sr0 = sr
            elif sr != sr0:   # oddiy chiziqli qayta namunalash
                a = np.interp(np.linspace(0, len(a), int(len(a) * sr0 / sr), endpoint=False),
                              np.arange(len(a)), a).astype(np.float32)
            parts += [a, np.zeros(int(0.12 * sr0), np.float32)]
        self.player.play(V.to_wav_bytes(np.concatenate(parts), sr0))

    def cancel_current(self) -> None:
        self._hide_sentence_buttons()
        self.clear_sentence()
        for b in self.cand_btns:
            b.setVisible(False)
        self.last_seq = None
        self.result_lbl.setText("Ovozsiz gapiring…")
        self.sub_lbl.setText("")

    # ================================================================ kalibrovka
    def _stage_phrases(self):
        allp = load_phrases(self.speak_lang)
        if self.stage_cb.currentData() == 1:
            return allp[: int(self.cfg.get("enroll", {}).get("stage1_count", 30))]
        return allp

    def _phrases_ids(self) -> list[str]:
        return [p.id for p in self._stage_phrases()]

    def enroll_missing(self) -> None:
        n = self.rep_spin.value()
        self.enroll_queue = [pid for pid in self._phrases_ids()
                             if len(self.p.templates.get(key(self.speak_lang, pid), [])) < n]
        self._enroll_begin()

    def enroll_selected(self) -> None:
        rows = sorted({i.row() for i in self.enroll_tbl.selectedIndexes()})
        self.enroll_queue = [self.enroll_tbl.item(r, 2).text() for r in rows]
        self._enroll_begin(force=True)

    def _enroll_begin(self, force: bool = False) -> None:
        if not self.enroll_queue:
            self.prompt_lbl.setText("Hamma iboralar yozilgan ✓")
            return
        self.mode = self.MODE_ENROLL
        self.enroll_force = force
        self._enroll_next_prompt()

    def _enroll_next_prompt(self) -> None:
        if not self.enroll_queue:
            self.mode = self.MODE_IDLE
            self.prompt_lbl.setText("Kalibrovka tugadi ✓  Endi “Jonli” bo'limiga o'ting.")
            self.enroll_prog.setText("")
            self.enroll_dots.setText("")
            self.p.audit("kalibrovka tugadi")
            return
        pid = self.enroll_queue[0]
        have = len(self.p.templates.get(key(self.speak_lang, pid), []))
        self.enroll_target = self.rep_spin.value()
        self.enroll_done = 0 if self.enroll_force else have
        if self.enroll_force:
            self.enroll_target = self.rep_spin.value()
        self._show_prompt()

    def _show_prompt(self) -> None:
        pid = self.enroll_queue[0]
        ph = phrase_map(self.speak_lang)[pid]
        self.prompt_lbl.setText(f"Ovozsiz ayting:  «{ph.text}»")
        d, t = self.enroll_done, self.enroll_target
        self.enroll_dots.setText("●" * min(d, t) + "○" * max(0, t - d))
        self.enroll_prog.setText(f"{d + 1}-takror ({d} / {t} yozildi)   ·   "
                                 f"navbatda yana {len(self.enroll_queue) - 1} ta ibora")
        self._select_enroll_row(pid)

    def _enroll_add(self, seq, rois=None) -> None:
        if not self.enroll_queue:
            return
        pid = self.enroll_queue[0]
        self.p.add_template(key(self.speak_lang, pid), seq, roi=rois, src="enroll")
        self.last_enroll_key = key(self.speak_lang, pid)
        self.player.beep()
        self.enroll_done += 1
        self._refresh_enroll()
        if self.enroll_done >= self.enroll_target:
            self.enroll_queue.pop(0)
            self._enroll_next_prompt()
        else:
            self._show_prompt()

    def enroll_undo(self) -> None:
        k = getattr(self, "last_enroll_key", None)
        if k and self.p.undo_last(k):
            if self.enroll_queue and k == key(self.speak_lang, self.enroll_queue[0]) and self.enroll_done > 0:
                self.enroll_done -= 1
                self._show_prompt()
            self._refresh_enroll()

    def enroll_skip(self) -> None:
        if self.enroll_queue:
            self.enroll_queue.pop(0)
            self._enroll_next_prompt()

    def enroll_stop(self) -> None:
        self.enroll_queue = []
        self.mode = self.MODE_IDLE
        self.prompt_lbl.setText("To'xtatildi")
        self.enroll_prog.setText("")
        self.enroll_dots.setText("")

    def enroll_delete(self) -> None:
        rows = sorted({i.row() for i in self.enroll_tbl.selectedIndexes()})
        if not rows:
            return
        if QMessageBox.question(self, "O'chirish", f"{len(rows)} ta ibora namunalari o'chirilsinmi?") \
                != QMessageBox.StandardButton.Yes:
            return
        for r in rows:
            self.p.remove_templates(key(self.speak_lang, self.enroll_tbl.item(r, 2).text()))
        self._refresh_enroll()

    # ================================================================ ovoz banki
    def _vb_selected(self) -> str | None:
        r = self.vb_tbl.currentRow()
        return self.vb_tbl.item(r, 2).text() if r >= 0 else None

    def toggle_record(self) -> None:
        if self.recording_pid is None:
            pid = self._vb_selected()
            if not pid:
                QMessageBox.information(self, "Ovoz", "Avval jadvaldan iborani tanlang")
                return
            try:
                self.recorder.start()
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Mikrofon", str(e))
                return
            self.recording_pid = pid
            self.rec_btn.setText("■ To'xtatish va saqlash")
        else:
            wav = self.recorder.stop()
            lang = self.vb_lang.currentData()
            if wav:
                self.p.save_voice(lang, self.recording_pid, wav)
                self.p.audit("ovoz yozildi")
            else:
                QMessageBox.information(self, "Ovoz", "Ovoz eshitilmadi, qayta urinib ko'ring")
            self.recording_pid = None
            self.rec_btn.setText("● Yozish")
            self._refresh_voice()
            # keyingi qatorga o'tish
            r = self.vb_tbl.currentRow()
            if wav and r + 1 < self.vb_tbl.rowCount():
                self.vb_tbl.selectRow(r + 1)

    def voice_from_file(self) -> None:
        pid = self._vb_selected()
        if not pid:
            return
        fn, _ = QFileDialog.getOpenFileName(self, "Audio fayl", "", "Audio (*.wav *.ogg *.flac *.mp3)")
        if fn:
            try:
                self.p.save_voice(self.vb_lang.currentData(), pid, V.import_file(Path(fn)))
                self._refresh_voice()
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Import", str(e))

    def voice_play(self) -> None:
        pid = self._vb_selected()
        if pid:
            wav = self.p.load_voice(self.vb_lang.currentData(), pid)
            if wav:
                self.player.play(wav)

    def voice_delete(self) -> None:
        pid = self._vb_selected()
        if pid:
            self.p.delete_voice(self.vb_lang.currentData(), pid)
            self._refresh_voice()

    def voice_fill_tts(self) -> None:
        lang = self.vb_lang.currentData()
        if not V.tts_available(lang):
            QMessageBox.information(self, "Ovoz", "Bu til uchun oflayn ovoz o'rnatilmagan. "
                                    "Iboralarni mikrofondan yozing yoki fayldan qo'shing.")
            return
        todo = [ph for ph in load_phrases(lang) if not self.p.has_voice(lang, ph.id)]
        if not todo:
            return
        self._tts_busy = True
        self.tts_btn.setEnabled(False)

        def job():   # bitta oqimda ketma-ket (model bir vaqtda bitta so'rov oladi)
            for ph in todo:
                try:
                    self.p.save_voice(lang, ph.id, V.tts(ph.text, lang))
                    self.bus.tts_done.emit(lang, ph.id, True)
                except Exception:  # noqa: BLE001
                    self.bus.tts_done.emit(lang, ph.id, False)
            self.bus.tts_done.emit(lang, "", True)
        threading.Thread(target=job, daemon=True).start()

    def _tts_async(self, lang: str, pid: str, text: str, play: bool) -> None:
        def job():
            try:
                wav = V.tts(text, lang)
                self.p.save_voice(lang, pid, wav)
                if play:
                    self.player.play(wav)
                self.bus.tts_done.emit(lang, pid, True)
            except Exception:  # noqa: BLE001
                self.bus.tts_done.emit(lang, pid, False)
        threading.Thread(target=job, daemon=True).start()

    def _tts_done(self, lang: str, pid: str, ok: bool) -> None:
        if not pid:          # to'ldirish tugadi
            self._tts_busy = False
        self._refresh_voice()

    # ================================================================ natija
    def measure(self) -> None:
        tm = self._templates_for_lang()
        if sum(len(v) for v in tm.values()) < 4:
            self.acc_lbl.setText("Kamida 2 ta iboraga 2 tadan namuna kerak")
            return
        self.acc_lbl.setText("O'lchanmoqda… (bir necha soniya)")
        cfg = self.cfg["recognizer"]
        snap = {k: list(v) for k, v in tm.items()}
        threading.Thread(target=lambda: self.bus.measured.emit((len(snap), leave_one_out(snap, cfg))),
                         daemon=True).start()

    def _measured(self, data) -> None:
        n_ph, r = data
        self.acc_lbl.setText(f"{LANG_NAMES[self.speak_lang]}: {n_ph} ibora, {r['n']} ta tekshiruv\n"
                             f"Top-1 aniqlik: {r['top1'] * 100:.1f}%   ·   Top-3: {r['top3'] * 100:.1f}%\n"
                             f"O'rtacha tanish vaqti: {r['ms_avg']:.1f} ms")
        self._refresh_db()
        self.p.audit("aniqlik o'lchandi")

    def export_profile(self) -> None:
        fn, _ = QFileDialog.getSaveFileName(self, "Eksport", f"{self.p.meta['name']}.sadoprofile",
                                            "Sado profili (*.sadoprofile)")
        if fn:
            self.p.export(Path(fn))
            QMessageBox.information(self, "Eksport", "Saqlandi. Fayl ichidagi ma'lumot shifrlangan, "
                                    "ochish uchun shu PIN kerak.")

    # ================================================================ holat paneli (pastda, doim ko'rinadi)
    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self.sb_s1 = QLabel()
        self.sb_s2 = QLabel()
        self.sb_db = QLabel()
        self.sb_voice = QLabel()
        for w in (self.sb_s1, self.sb_s2, self.sb_db, self.sb_voice):
            sb.addPermanentWidget(w)
        self.sb_s1.setStyleSheet("font-weight:600;")
        self._update_statusbar()

    def _stage_count(self, stage: int) -> tuple[int, int, int, int]:
        allp = load_phrases(self.speak_lang)
        if stage == 1:
            allp = allp[: int(self.cfg.get("enroll", {}).get("stage1_count", 30))]
        need = self.rep_spin.value()
        ns = [len(self.p.templates.get(key(self.speak_lang, ph.id), [])) for ph in allp]
        return sum(min(n, need) for n in ns), len(allp) * need, sum(n >= need for n in ns), len(allp)

    def _update_statusbar(self) -> None:
        if not hasattr(self, "sb_s1"):
            return
        for lbl, st in ((self.sb_s1, 1), (self.sb_s2, 2)):
            d, t, f, n = self._stage_count(st)
            lbl.setText(f"{st}-bosqich{' (ixtiyoriy)' if st == 2 else ''}: {d}/{t} takror "
                        f"({100 * d / max(1, t):.0f}%) · {f}/{n} ibora tayyor")
        total = sum(len(v) for k, v in self.p.templates.items() if k.startswith(self.speak_lang + ":"))
        self.sb_db.setText(f"Jami namunalar: {total}")
        vl = self.voice_lang
        nv = sum(self.p.has_voice(vl, ph.id) for ph in load_phrases(vl))
        self.sb_voice.setText(f"Ovozlar: {nv}/{len(load_phrases(vl))}")

    def _select_enroll_row(self, pid: str) -> None:
        for r in range(self.enroll_tbl.rowCount()):
            it = self.enroll_tbl.item(r, 2)
            if it and it.text() == pid:
                self.enroll_tbl.selectRow(r)
                self.enroll_tbl.scrollToItem(self.enroll_tbl.item(r, 0))
                return

    # ================================================================ yangilash
    def _refresh_all(self) -> None:
        self._refresh_db()
        self._fill_emergency()
        self._refresh_enroll()
        idx = self.vb_lang.findData(self.voice_lang)
        if idx >= 0:
            self.vb_lang.setCurrentIndex(idx)
        self._refresh_voice()

    def _refresh_enroll(self) -> None:
        phs = self._stage_phrases()
        need = self.rep_spin.value()
        sel = self.enroll_tbl.currentRow()
        self.enroll_tbl.setUpdatesEnabled(False)
        self.enroll_tbl.setRowCount(len(phs))
        done = full = 0
        green, amber = QBrush(QColor("#dcfce7")), QBrush(QColor("#fef9c3"))
        for i, ph in enumerate(phs):
            n = len(self.p.templates.get(key(self.speak_lang, ph.id), []))
            done += min(n, need)
            full += n >= need
            a = QTableWidgetItem(("⚠ " if ph.emergency else "") + ph.text)
            it = QTableWidgetItem(f"  {n} / {need}" + ("  ✓" if n >= need else ""))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if n > 0:
                for x in (a, it):
                    x.setBackground(green if n >= need else amber)
            self.enroll_tbl.setItem(i, 0, a)
            self.enroll_tbl.setItem(i, 1, it)
            self.enroll_tbl.setItem(i, 2, QTableWidgetItem(ph.id))
        self.enroll_tbl.setUpdatesEnabled(True)
        if 0 <= sel < len(phs):
            self.enroll_tbl.selectRow(sel)
        self.stage_prog.setRange(0, max(1, len(phs) * need))
        self.stage_prog.setValue(done)
        self.phr_prog.setRange(0, max(1, len(phs)))
        self.phr_prog.setValue(full)
        self._update_statusbar()

    def _refresh_voice(self) -> None:
        lang = self.vb_lang.currentData()
        if not lang:
            return
        phs = load_phrases(lang)
        sel = self.vb_tbl.currentRow()
        self.vb_tbl.setRowCount(len(phs))
        for i, ph in enumerate(phs):
            self.vb_tbl.setItem(i, 0, QTableWidgetItem(ph.text))
            self.vb_tbl.setItem(i, 1, QTableWidgetItem("✓ bor" if self.p.has_voice(lang, ph.id) else "—"))
            self.vb_tbl.setItem(i, 2, QTableWidgetItem(ph.id))
        if 0 <= sel < len(phs):
            self.vb_tbl.selectRow(sel)
        self.tts_btn.setEnabled(V.tts_available(lang) and not getattr(self, "_tts_busy", False))
        self.tts_btn.setToolTip(f"Ovoz: {V.tts_engine(lang)}")
        self._update_statusbar()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.recording_pid:
            self.recorder.stop()
        self.worker.stop()
        self.rthread.stop()
        self.p.audit("profil yopildi")
        self.p.close()
        super().closeEvent(e)


def run_app() -> int:
    cfg = load_config()
    if cfg["security"].get("offline", True):
        from ..security import enable_offline_guard
        enable_offline_guard()
    app = QApplication(sys.argv)
    app.setApplicationName("Sado")
    apply_light_theme(app)
    f = QFont("Segoe UI", 10)
    app.setFont(f)
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    dlg = LoginDialog(cfg)
    if dlg.exec() != QDialog.DialogCode.Accepted or dlg.profile is None:
        return 0
    win = MainWindow(cfg, dlg.profile)
    win.showMaximized()   # ekranga to'liq sig'adi, hech narsa kesilmaydi
    QTimer.singleShot(0, win.raise_)
    return app.exec()
