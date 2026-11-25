"""Xavfsizlik oqimlarini haqiqiy oynada tekshirish: shoshilinch ibora, LLM gapi, Probel, Esc.
Ishlatish: set QT_QPA_PLATFORM=offscreen va .venv\Scripts\python.exe scripts\safety_check.py"""
import sys, tempfile, pathlib, time
import numpy as np
from PySide6.QtWidgets import QApplication
from sado import profile as P
from sado.config import load_config
from sado.recognizer import Candidate, Result
P.PROFILES_DIR = pathlib.Path(tempfile.mkdtemp())
cfg = load_config(); cfg["security"]["scrypt_n"] = 1024
app = QApplication([])
from sado.gui import app as A
prof = P.Profile.create("S", "1234", ["uz"], cfg)
for pid in ("nafas", "suv", "iliq", "bering"):
    prof.save_voice("uz", pid, A.V.to_wav_bytes(np.zeros(800, np.float32), 16000))
w = A.MainWindow(cfg, prof); w.worker.stop()
plays = []
w.player.play = lambda wav: plays.append(len(wav)); w.player.beep = lambda: plays.append("beep")
w._play_sequence = lambda wavs: plays.append(("seq", len(wavs)))
R = lambda d, ids: Result(d, [Candidate(i, 1.0 + k) for k, i in enumerate(ids)], 0.5, 1.0)
ok = True
def check(name, cond):
    global ok; ok &= cond; print(("OK  " if cond else "XATO") + "  " + name)
seq = np.zeros((10, 219), np.float32)
# 1) shoshilinch ibora "auto" bo'lsa ham aytilmaydi
plays.clear(); w._show_result(R("auto", ["nafas", "suv", "iliq"]), seq, time.monotonic())
check("shoshilinch 'auto' -> ovoz chiqmadi", plays == [])
check("shoshilinch -> tasdiq tugmalari ko'rindi", w.cand_btns[0].isVisibleTo(w) and "Shoshilinch" in w.sub_lbl.text())
w.repeat_last(); check("Probel tasdiqlanmagan iborani aytmadi", plays == [])
w.choose(0); check("tasdiq bosilgach aytildi", len(plays) == 1)
# 2) oddiy ibora auto -> darhol
plays.clear(); w._show_result(R("auto", ["suv", "iliq", "bering"]), seq, time.monotonic())
check("oddiy 'auto' -> darhol aytildi", len(plays) == 1)
# 3) LLM gapi tasdiqsiz aytilmaydi
plays.clear()
slots = [[("iliq", "Iliq suv bering")], [("suv", "Menga suv bering")]]
w._llm_done({"choice": [0, 0], "text": "Iltimos, menga iliq suv bering", "voice_text": "", "llm": True, "ms": 900}, slots)
check("LLM gapi -> ovoz chiqmadi", plays == [])
check("LLM gapi -> tasdiq tugmalari ko'rindi", w.say_btn.isVisibleTo(w) and w.raw_btn.isVisibleTo(w))
w._say_sentence(use_llm=True); check("'Shu gapni ayt' bosilgach aytildi", plays == [("seq", 2)])
plays.clear(); w._llm_done({"choice": [0, 0], "text": "X", "voice_text": "", "llm": True}, slots)
w.cancel_current(); check("Esc kutilayotgan gapni bekor qildi", plays == [] and not w.say_btn.isVisibleTo(w))
w.close(); print("NATIJA:", "hammasi to'g'ri" if ok else "XATO BOR"); sys.exit(0 if ok else 1)
