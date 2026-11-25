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
    QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .. import __version__
from ..config import LANG_NAMES, ROOT, load_config, load_phrases, phrase_map
from ..profile import LockedError, PinError, Profile, import_profile, list_profiles
from ..recognizer import DTWRecognizer, leave_one_out
from .. import voice as V
from .worker import Worker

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


class MainWindow(QMainWindow):
    MODE_LIVE, MODE_ENROLL, MODE_IDLE = "live", "enroll", "idle"

    def __init__(self, cfg: dict, profile: Profile):
        super().__init__()
        self.cfg = cfg
        self.p = profile
        self.rec = DTWRecognizer(cfg["recognizer"])
        self.player = V.Player()
        self.recorder = V.Recorder()
        self.bus = Bus()
        self.bus.tts_done.connect(self._tts_done)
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
        self.resize(1400, 820)

        split = QSplitter()
        split.addWidget(self._build_camera_panel())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_live_tab(), "Jonli")
        self.tabs.addTab(self._build_enroll_tab(), "Kalibrovka")
        self.tabs.addTab(self._build_voice_tab(), "Ovoz banki")
        self.tabs.addTab(self._build_stats_tab(), "Natija va sozlamalar")
        self.tabs.currentChanged.connect(self._tab_changed)
        split.addWidget(self.tabs)
        split.setSizes([700, 700])
        self.setCentralWidget(split)

        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.repeat_last)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.cancel_current)

        self.worker = Worker(cfg)
        self.worker.frame.connect(self._on_frame)
        self.worker.status.connect(self._on_status)
        self.worker.segment.connect(self._on_segment)
        self.worker.vad_start.connect(lambda: self.vad_lbl.setText("● gapiryapti…"))
        self.worker.error.connect(lambda m: QMessageBox.critical(self, "Kamera / model", m))
        self.worker.start()
        self._refresh_all()

    # ---------------- kamera paneli
    def _build_camera_panel(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.video = QLabel("Kamera ishga tushmoqda…")
        self.video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video.setMinimumSize(480, 360)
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
        v.addWidget(self.warn_lbl)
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

        self.emg_box = QGroupBox("Shoshilinch iboralar (bosilsa darhol aytiladi)")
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
        self.enroll_prog = QLabel("")
        v.addWidget(self.enroll_prog)

        row = QHBoxLayout()
        row.addWidget(QLabel("Har ibora uchun takror:"))
        self.rep_spin = QSpinBox()
        self.rep_spin.setRange(2, 10)
        self.rep_spin.setValue(5)
        row.addWidget(self.rep_spin)
        b_all = QPushButton("Yetishmaganlarini ketma-ket")
        b_all.setObjectName("primary")
        b_all.clicked.connect(self.enroll_missing)
        b_sel = QPushButton("Tanlanganni yozish")
        b_sel.clicked.connect(self.enroll_selected)
        b_skip = QPushButton("O'tkazib yuborish")
        b_skip.clicked.connect(self.enroll_skip)
        b_stop = QPushButton("To'xtatish")
        b_stop.clicked.connect(self.enroll_stop)
        b_del = QPushButton("Namunalarni o'chirish")
        b_del.clicked.connect(self.enroll_delete)
        for b in (b_all, b_sel, b_skip, b_stop, b_del):
            row.addWidget(b)
        row.insertStretch(2)
        v.addLayout(row)

        self.enroll_tbl = QTableWidget(0, 3)
        self.enroll_tbl.setHorizontalHeaderLabels(["Ibora", "Namuna", "id"])
        self.enroll_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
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
        row2 = QHBoxLayout()
        self.rec_btn = QPushButton("● Yozish")
        self.rec_btn.setObjectName("primary")
        self.rec_btn.clicked.connect(self.toggle_record)
        b_file = QPushButton("Fayldan…")
        b_file.clicked.connect(self.voice_from_file)
        b_play = QPushButton("▶ Tinglash")
        b_play.clicked.connect(self.voice_play)
        b_del = QPushButton("O'chirish")
        b_del.clicked.connect(self.voice_delete)
        self.tts_btn = QPushButton("Yetishmaganini Windows ovozi bilan")
        self.tts_btn.clicked.connect(self.voice_fill_tts)
        for b in (self.rec_btn, b_file, b_play, b_del, self.tts_btn):
            row2.addWidget(b)
        v.addLayout(row2)
        self.vb_tbl = QTableWidget(0, 3)
        self.vb_tbl.setHorizontalHeaderLabels(["Ibora", "Ovoz", "id"])
        self.vb_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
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
        self.sp_reject.setRange(0.1, 20.0)
        self.sp_reject.setSingleStep(0.1)
        self.sp_reject.setValue(rc["reject_distance"])
        self.sp_margin.valueChanged.connect(lambda x: rc.__setitem__("auto_margin", x))
        self.sp_reject.valueChanged.connect(lambda x: rc.__setitem__("reject_distance", x))
        f.addRow("Avtomatik aytish uchun margin ≥", self.sp_margin)
        f.addRow("“Tushunmadim” chegarasi (masofa) >", self.sp_reject)
        hint = QLabel("Margin katta = kamroq xato, lekin ko'proq tasdiqlash so'raladi.")
        hint.setObjectName("muted")
        f.addRow(hint)
        v.addWidget(g2)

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
                                           Qt.TransformationMode.SmoothTransformation)
        self.video.setPixmap(pm)

    def _on_status(self, s: dict) -> None:
        self.fps_lbl.setText(f"FPS {s['fps']:.0f}")
        self.act_bar.setValue(int(min(1.0, s["activity"] / 0.15) * 100))
        if not s["active"]:
            self.vad_lbl.setText("○ jim")
        self.warn_lbl.setText("  ·  ".join(s["warnings"]))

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

    def _on_segment(self, seq, t_end: float) -> None:
        self.vad_lbl.setText("○ jim")
        if self.mode == self.MODE_ENROLL:
            self._enroll_add(seq)
        elif self.mode == self.MODE_LIVE:
            self._recognize(seq, t_end)

    # ================================================================ jonli rejim
    def _recognize(self, seq, t_end: float) -> None:
        tmpl = self._templates_for_lang()
        if not tmpl:
            self.result_lbl.setText("Avval “Kalibrovka” bo'limida iboralarni yozing")
            return
        r = self.rec.recognize(seq, tmpl)
        self.last_seq = seq
        self.last_result = r
        pm = phrase_map(self.speak_lang)
        for b in self.cand_btns:
            b.setVisible(False)
        if r.decision == "reject":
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
            f"qaror: {r.decision}  ·  margin {r.margin:.2f}  ·  eng yaqin masofa "
            f"{r.candidates[0].distance:.2f}  ·  DTW {r.ms:.0f} ms  ·  gap tugaganidan javobgacha "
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
        elif V.sapi_available(self.voice_lang) and vp:
            self._tts_async(self.voice_lang, pid, vp.text, play=True)
        elif not quiet_missing:
            self.player.beep()
            self.sub_lbl.setText(self.sub_lbl.text() + "  [bu ibora uchun ovoz yozilmagan]")
        self.p.audit("ibora aytildi")  # matn yozilmaydi
        if confirmed and self.learn_cb.isChecked() and self.last_seq is not None:
            self.p.add_template(key(self.speak_lang, pid), self.last_seq)
            self.last_seq = None
            self._refresh_enroll()

    def repeat_last(self) -> None:
        if self.tabs.currentIndex() == 0 and self.last_result and self.last_result.candidates:
            wav = self.p.load_voice(self.voice_lang, self.last_result.candidates[0].phrase_id)
            if wav:
                self.player.play(wav)

    def cancel_current(self) -> None:
        for b in self.cand_btns:
            b.setVisible(False)
        self.last_seq = None
        self.result_lbl.setText("Ovozsiz gapiring…")
        self.sub_lbl.setText("")

    # ================================================================ kalibrovka
    def _phrases_ids(self) -> list[str]:
        return [p.id for p in load_phrases(self.speak_lang)]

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
        self.enroll_prog.setText(f"{self.enroll_done + 1} / {self.enroll_target}   ·   "
                                 f"navbatda yana {len(self.enroll_queue) - 1} ta ibora")

    def _enroll_add(self, seq) -> None:
        if not self.enroll_queue:
            return
        pid = self.enroll_queue[0]
        self.p.add_template(key(self.speak_lang, pid), seq)
        self.player.beep()
        self.enroll_done += 1
        self._refresh_enroll()
        if self.enroll_done >= self.enroll_target:
            self.enroll_queue.pop(0)
            self._enroll_next_prompt()
        else:
            self._show_prompt()

    def enroll_skip(self) -> None:
        if self.enroll_queue:
            self.enroll_queue.pop(0)
            self._enroll_next_prompt()

    def enroll_stop(self) -> None:
        self.enroll_queue = []
        self.mode = self.MODE_IDLE
        self.prompt_lbl.setText("To'xtatildi")
        self.enroll_prog.setText("")

    def enroll_delete(self) -> None:
        rows = sorted({i.row() for i in self.enroll_tbl.selectedIndexes()})
        if not rows:
            return
        if QMessageBox.question(self, "O'chirish", f"{len(rows)} ta ibora namunalari o'chirilsinmi?") \
                != QMessageBox.StandardButton.Yes:
            return
        for r in rows:
            self.p.templates.pop(key(self.speak_lang, self.enroll_tbl.item(r, 2).text()), None)
        self.p.save_templates()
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
        if not V.sapi_available(lang):
            QMessageBox.information(self, "Ovoz", "Bu til uchun Windows'da oflayn ovoz yo'q. "
                                    "O'zbekcha iboralarni mikrofondan yozing yoki fayldan qo'shing.")
            return
        for ph in load_phrases(lang):
            if not self.p.has_voice(lang, ph.id):
                self._tts_async(lang, ph.id, ph.text, play=False)

    def _tts_async(self, lang: str, pid: str, text: str, play: bool) -> None:
        def job():
            try:
                wav = V.sapi_tts(text, lang)
                self.p.save_voice(lang, pid, wav)
                if play:
                    self.player.play(wav)
                self.bus.tts_done.emit(lang, pid, True)
            except Exception:  # noqa: BLE001
                self.bus.tts_done.emit(lang, pid, False)
        threading.Thread(target=job, daemon=True).start()

    def _tts_done(self, lang: str, pid: str, ok: bool) -> None:
        self._refresh_voice()

    # ================================================================ natija
    def measure(self) -> None:
        tm = self._templates_for_lang()
        if sum(len(v) for v in tm.values()) < 4:
            self.acc_lbl.setText("Kamida 2 ta iboraga 2 tadan namuna kerak")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            r = leave_one_out(tm, self.cfg["recognizer"])
        finally:
            QApplication.restoreOverrideCursor()
        self.acc_lbl.setText(f"{LANG_NAMES[self.speak_lang]}: {len(tm)} ibora, {r['n']} namuna\n"
                             f"Top-1 aniqlik: {r['top1'] * 100:.1f}%   ·   Top-3: {r['top3'] * 100:.1f}%\n"
                             f"O'rtacha tanish vaqti: {r['ms_avg']:.1f} ms")
        self.p.audit("aniqlik o'lchandi")

    def export_profile(self) -> None:
        fn, _ = QFileDialog.getSaveFileName(self, "Eksport", f"{self.p.meta['name']}.sadoprofile",
                                            "Sado profili (*.sadoprofile)")
        if fn:
            self.p.export(Path(fn))
            QMessageBox.information(self, "Eksport", "Saqlandi. Fayl ichidagi ma'lumot shifrlangan, "
                                    "ochish uchun shu PIN kerak.")

    # ================================================================ yangilash
    def _refresh_all(self) -> None:
        self._fill_emergency()
        self._refresh_enroll()
        idx = self.vb_lang.findData(self.voice_lang)
        if idx >= 0:
            self.vb_lang.setCurrentIndex(idx)
        self._refresh_voice()

    def _refresh_enroll(self) -> None:
        phs = load_phrases(self.speak_lang)
        sel = self.enroll_tbl.currentRow()
        self.enroll_tbl.setRowCount(len(phs))
        for i, ph in enumerate(phs):
            n = len(self.p.templates.get(key(self.speak_lang, ph.id), []))
            self.enroll_tbl.setItem(i, 0, QTableWidgetItem(("⚠ " if ph.emergency else "") + ph.text))
            it = QTableWidgetItem(f"{n}" + (" ✓" if n >= 3 else ""))
            self.enroll_tbl.setItem(i, 1, it)
            self.enroll_tbl.setItem(i, 2, QTableWidgetItem(ph.id))
        if 0 <= sel < len(phs):
            self.enroll_tbl.selectRow(sel)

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
        self.tts_btn.setEnabled(V.sapi_available(lang))

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.recording_pid:
            self.recorder.stop()
        self.worker.stop()
        self.p.audit("profil yopildi")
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
    win.show()
    QTimer.singleShot(0, win.raise_)
    return app.exec()
