"""
Arayüzün uçtan uca testi. Ekran açmadan çalışır, deneme videolarını kendisi üretir.
    QT_QPA_PLATFORM=offscreen uv run python tests/gui_test.py [ekran_görüntüsü_klasörü]
Çıkış kodu 0 = hepsi geçti.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import gui
import main
import updater

WORK = Path(tempfile.mkdtemp(prefix="zm-test-"))
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
VIDEOS = WORK / "videolar"
OUT = WORK / "cikti"

app = QApplication([])
app.setStyle("Fusion")
app.setApplicationName("ZM Test")
gui.setup_log()
results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


def pump(ms=50):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def shot(widget, name):
    pump(120)
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        widget.grab().save(str(SHOTS / name))


def wait_worker(w):
    while w.worker:
        pump(50)


# Mesaj kutuları testte beklemesin: sıradaki cevabı ver (True = onay butonu)
answers = []


def fake_exec(box):
    box.show()
    pump(60)
    want = answers.pop(0) if answers else False
    btn = next((b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole), None) if want else None
    box.clickedButton = lambda: btn
    box.hide()
    return 0


QMessageBox.exec = fake_exec

# --- Deneme videoları -------------------------------------------------------
VIDEOS.mkdir(parents=True)
ff = main.find_ffmpeg()
for name, src, size, dur in (("a_deniz.mp4", "testsrc2", "1280x720", 4), ("b_kamera.mp4", "smptehdbars", "640x360", 2),
                             ("c_sahne.mov", "testsrc", "640x360", 2), ("d_telefon.mp4", "testsrc2", "360x640", 2),
                             ("e_toplantı.mp4", "testsrc", "640x360", 2)):
    subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", f"{src}=s={size}:r=25:d={dur}",
                    "-pix_fmt", "yuv420p", str(VIDEOS / name)], check=True)
(VIDEOS / "not.txt").write_text("video değil")
files = sorted(VIDEOS.glob("*.m*"))

w = gui.MainWindow()
w.settings.clear()
gui.stats_path().unlink(missing_ok=True)
w = gui.MainWindow()
w.out_dir = OUT
gui.apply_theme("light")
w.show()
w.activateWindow()
pump(200)
shot(w, "01_bos.png")

# --- Ekleme ------------------------------------------------------------------
w.overlay.appear(); pump(300); shot(w, "02_surukleme.png"); w.overlay.disappear(); pump(300)
check("sürükleme katmanı kapandı", not w.overlay.isVisible())
w.add_paths(files + [VIDEOS / "not.txt"]); pump(300)
check("5 video eklendi", len(w.videos) == 5)
check("video olmayan reddedildi", "eklenmedi" in w.hint.text())
w.add_paths([files[0]])
check("aynı video tekrar eklenmedi", len(w.videos) == 5)
check("son tarih kutusu kapalı başlar", not w.remember.isChecked())
v = w.videos
check("tek tarihte İptal gizli", not v[0].del_btn.isVisible())
v[0].add_date(); v[0].add_date(); v[0].add_date(); pump()
check("çok tarihte İptal görünür", v[0].del_btn.isVisible())
last = v[0].dates[-1]; v[0].del_btn.click(); pump(300)
check("İptal son tarihi kaldırdı", len(v[0].dates) == 3 and last not in v[0].dates)

# --- Tarih alanı -------------------------------------------------------------
e = v[0].dates[1].edit
QTest.mouseClick(e, Qt.LeftButton, Qt.NoModifier, QPoint(e.width() - 20, e.height() // 2)); pump()
check("boş alana tıklayınca imleç başta", e.cursorPosition() == 0)
v[0].dates[0].edit.setFocus(); pump()
order = []
for _ in range(4):
    order.append(app.focusWidget()); QTest.keyClick(app.focusWidget(), Qt.Key_Tab); pump()
check("Tab ekrandaki sırayla gider", order == [v[0].dates[0].edit, v[0].dates[1].edit, v[0].dates[2].edit, v[1].dates[0].edit])
v[0].dates[0].edit.setFocus(); v[0].dates[0].edit.setCursorPosition(0); pump()
QTest.keyClicks(v[0].dates[0].edit, "12102026143000"); QTest.keyClick(v[0].dates[0].edit, Qt.Key_Return); pump()
check("Enter sıradaki boş alana geçer", app.focusWidget() is v[0].dates[1].edit)
check("son tarih hatırlandı", w.last_date == "12.10.2026 14:30:00")
v[0].dates[1].edit.setText("13.10.2026 09:00:00")
v[1].dates[0].edit.setText("31.02.2026 25:00:00")   # hatalı
v[2].dates[0].edit.setText("20.10.2026 10:15")       # eksik
v[3].dates[0].edit.setText("05.09.2026 08:00:00")
pump(); shot(w, "03_dolu.png")
check("hatalıyken de buton tıklanabilir", w.run_btn.isEnabled() and "(3)" in w.run_btn.text())

# --- Çalıştırma ---------------------------------------------------------------
answers[:] = [False]; w.run_or_stop(); pump()
check("'Önce düzelteyim': başlamadı", w.worker is None)
check("'Önce düzelteyim': ilk hatalı alana gitti", w.focusWidget() is v[1].dates[0].edit)
check("eksik alan kırmızı oldu", v[2].dates[0].problem == "Tarih eksik" and v[2].dates[0].edit.property("invalid"))
answers[:] = [True]; w.run_or_stop(); pump(150)
check("geçerlilerle başladı", w.worker is not None)
check("işlerken saat geri dönüyor", w.clock.spinning)
check("Zaman Adam balonu çıktı", w.toast.isVisible() and w.toast.text.text())
running = next((d for d in w.all_dates() if d.state == gui.RUNNING), None)
check("satırda koşan adam ve canlı süre", running and running.buddy.isVisible() and " sn" in running.status.text())
shot(w, "04_isleniyor.png")
wait_worker(w); pump(900); shot(w, "05_bitti.png")
outs = sorted(str(p.relative_to(OUT)) for p in OUT.rglob("*.mp4"))
print("   çıktılar:", outs)
check("ay klasörü + gün_ay_yıl adı", "2026-10 Ekim/a_deniz_12_10_2026_14_30_00.mp4" in outs
      and "2026-09 Eylül/d_telefon_05_09_2026_08_00_00.mp4" in outs and len(outs) == 3)
check("bitince balon 'hazır'", "hazır" in w.toast.text.text().lower())
check("biten satırda okey veren adam, tik yok", v[0].dates[0].buddy.mode == "ok" and v[0].dates[0].buddy.isVisible()
      and "✓" not in v[0].dates[0].status.text() and "Tamamlandı" in v[0].dates[0].status.text())
check("Bitenleri temizle görünüyor", w.clear_done_btn.isVisible())
check("'Hepsini temizle' adı", w.clear_btn.text() == "Hepsini temizle")
gui.apply_theme("dark"); shot(w, "06_bitti_koyu.png"); gui.apply_theme("light")
pump(5200)
check("balon birkaç saniye sonra kayboldu", not w.toast.isVisible())

answers[:] = [False]; w.run_or_stop(); pump()
check("işlenecek yokken başlamadı", w.worker is None)

# --- Son tarih, gelecek tarih, aynı çıktı ---------------------------------------
w.remember.setChecked(True)
v[0].dates[2].edit.setText("14.10.2026 18:45:00"); pump()
extra = WORK / "ekstra.mp4"; shutil.copy(files[0], extra)
w.add_paths([extra]); pump(200)
check("yeni videoya son tarih yazıldı", w.videos[-1].dates[0].edit.text() == "14.10.2026 18:45:00")
deniz = v[0]
deniz.add_date(); fut = deniz.dates[-1]; fut.edit.setText("01.01.2099 10:00:00"); pump()
check("gelecek tarih uyarısı (engellemez)", "Gelecekte" in fut.status.text() and fut.is_job())
deniz.remove_last_date(); pump(300)

w.clear_finished(); pump(300)
check("Bitenleri temizle: bitenler gitti, bekleyenler kaldı",
      all(d.state not in (gui.DONE, gui.EXISTS) for d in w.all_dates()) and deniz in w.videos
      and any(x.path.name == "e_toplantı.mp4" for x in w.videos))

deniz.add_date(); dup = deniz.dates[-1]; dup.edit.setText("12.10.2026 14:30:00"); pump()
for other in w.all_dates():
    if other is not dup and other.is_pending():
        other.edit.clear()
pump()
answers[:] = [True, False]; w.run_or_stop(); pump(100); wait_worker(w)
check("aynı çıktı: Atla -> zaten vardı", dup.state == gui.EXISTS and "atlandı" in dup.status.text())
target = gui.output_path(w.out_dir, deniz.path, dup.value()); before = target.stat().st_mtime
dup.set_state(gui.READY)
answers[:] = [True, True]; w.run_or_stop(); pump(100); wait_worker(w)
check("aynı çıktı: Yeniden oluştur -> üzerine yazıldı", dup.state == gui.DONE and target.stat().st_mtime > before)

orig_free = gui.free_space; gui.free_space = lambda folder: 1
dup.set_state(gui.READY); dup.edit.setText("12.10.2026 14:31:00")
answers[:] = [True, False]; w.run_or_stop(); pump()
check("disk az: Vazgeç -> başlamadı", w.worker is None)
gui.free_space = orig_free

gone = WORK / "silinecek.mp4"; shutil.copy(files[1], gone)
w.add_paths([gone]); pump(200); gv = w.videos[-1]; gv.dates[0].edit.setText("01.10.2026 10:00:00")
dup.edit.clear(); gone.unlink(); pump()
answers[:] = [True]; w.run_or_stop(); pump(100); wait_worker(w)
check("silinen video için anlaşılır hata", "Video bulunamadı" in gv.dates[0].status.text())
logtext = gui.log_path().read_text(encoding="utf-8")
check("hata kaydı yazıldı", "Hata:" in logtext and "Bitti" in logtext)

# --- Kapatma ve durdurma --------------------------------------------------------
answers[:] = [False]; ev = QCloseEvent(); w.closeEvent(ev)
check("işlenmemiş video varken kapanış soruldu", not ev.isAccepted())
long_src = WORK / "uzun.mp4"
subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=40",
                "-pix_fmt", "yuv420p", str(long_src)], check=True)
w.add_paths([long_src]); pump(200); lv = w.videos[-1]; lv.dates[0].edit.setText("15.10.2026 10:00:00")
gv.dates[0].edit.clear(); pump()
answers[:] = [True]; w.run_or_stop(); pump(100)
while not any(d.state == gui.RUNNING for d in w.all_dates()):
    pump(20)
pump(400)
w.run_or_stop(); pump()
check("Durdur: 'Durduruluyor' yazıyor", "Durduruluyor" in w.run_btn.text())
wait_worker(w)
check("durdurunca yarım dosya kalmadı", not list(OUT.rglob("*.part.mp4")) and lv.dates[0].state == gui.READY)

# --- Tek tek iptal: 1. çalışırken iptal, 2. sıradan çıkar, 3. işlensin ----------------
lv.add_date(); lv.add_date(); pump()
lv.dates[1].edit.setText("16.10.2026 10:00:00"); lv.dates[2].edit.setText("17.10.2026 10:00:00"); pump()
first, second, third = lv.dates
answers[:] = [True]; w.run_or_stop(); pump(50)
check("iptal: sıradakinde '✕ İptal' görünüyor", second.state == gui.QUEUED and second.cancel_btn.isVisible())
second.cancel_btn.click(); pump()
check("iptal: sıradaki hemen 'Sıradan çıkarıldı'", second.state == gui.CANCELLED and "çıkarıldı" in second.status.text())
while first.state != gui.RUNNING:
    pump(10)
first.cancel_btn.click(); pump(30)
check("iptal: çalışan 'İptal ediliyor'", first.state == gui.CANCELLED or "İptal ediliyor" in first.status.text())
wait_worker(w); pump(100)
made = sorted(p.name for p in OUT.rglob("uzun_*.mp4"))
print("   çıktılar:", made)
check("iptal: sadece 3. işlendi", first.state == gui.CANCELLED and second.state == gui.CANCELLED
      and third.state == gui.DONE and made == ["uzun_17_10_2026_10_00_00.mp4"])
check("iptal: yarım dosya kalmadı", not list(OUT.rglob("*.part.mp4")))
check("iptal: iptal edilenler yeniden işlenebilir", first.is_pending() and second.is_pending()
      and "(2)" in w.run_btn.text())

# --- Güncelleme duyurusu ve ayarlar -------------------------------------------------
newinfo = updater.UpdateInfo({"latest": "9.9.9", "url": "x", "sha256": "ab", "notes": "Yeni şeyler."})
opened = []
w.open_update = lambda: opened.append(1)
w.announce_update(newinfo); pump(900); shot(w, "07_guncelleme_balonu.png")
check("güncelleme: Zaman Adam haber verdi", w.toast.isVisible() and "Yeni sürüm" in w.toast.text.text())
check("güncelleme: Ayarlar rozeti", w.badge.isVisible())
QTest.mouseClick(w.toast, Qt.LeftButton); pump()
check("güncelleme: balona tıklayınca açılır", opened == [1] and not w.toast.isVisible())
sd = gui.SettingsDialog(w); sd.show(); shot(sd, "08_ayarlar_guncelleme.png")
check("ayarlar: 'Şimdi güncelle'", "Şimdi güncelle" in sd.update_btn.text()); sd.close()
w.update_info = None; w.badge.hide()

vfile = WORK / "v_new.json"
vfile.write_text(json.dumps({"latest": "9.9.9", "min_supported": "1.0.0", "url": "x", "sha256": "ab"}))
updater.VERSION_URL = vfile.as_uri()
w.settings.setValue("last_update_check", 0)
sd = gui.SettingsDialog(w); sd.show(); pump(800)
check("ayarlar: eski kontrolde kendiliğinden denetledi", "Şimdi güncelle" in sd.update_btn.text() and w.badge.isVisible())
sd.close(); w.update_info = None; w.badge.hide()
sd = gui.SettingsDialog(w); sd.show(); pump(800)
check("ayarlar: yeni kontrolde tekrar denetlemedi", "Son kontrol: bugün" in sd.update_status.text())
check("ayarlar: hızlandırma satırı dolu", sd.speed.text() and "Belirleniyor" not in sd.speed.text())
shot(sd, "09_ayarlar.png")
gui.apply_theme("dark"); shot(sd, "10_ayarlar_koyu.png"); sd.close(); gui.apply_theme("light")

wn = gui.WhatsNewDialog(w, "Zaman Adam geldi."); wn.show(); shot(wn, "11_yenilikler.png"); wn.close()

# --- En hızlı ayar ölçümü ------------------------------------------------------------
gui.tune_cache().unlink(missing_ok=True)
main._encoder, main.tuned = None, False
w.start_tuning()
saw_overlay = False
while w.tuner:
    saw_overlay = saw_overlay or w.tune_overlay.isVisible()
    if w.tune_overlay.isVisible() and "deneniyor" in w.tune_overlay.step_label.text():
        shot(w, "12_olcum.png")
    pump(30)
check("ölçüm: ilk açılışta ekran göründü", saw_overlay)
check("ölçüm: en hızlı ayar seçildi ve kaydedildi", main.tuned and gui.tune_cache().exists())
check("ölçüm: bitince 'Buldum'", "Buldum" in w.tune_overlay.title.text()); shot(w, "13_olcum_bitti.png")
pump(2500)
check("ölçüm: ekran kendiliğinden kapandı", not w.tune_overlay.isVisible())
main._encoder, main.tuned = None, False
w.start_tuning(); saw_overlay = False
while w.tuner:
    saw_overlay = saw_overlay or w.tune_overlay.isVisible()
    pump(20)
check("ölçüm: ikinci açılışta tekrar ölçmedi", not saw_overlay and main.tuned)
orig_limit = main.TUNE_TOTAL_LIMIT; main.TUNE_TOTAL_LIMIT = 0  # süre sınırı hemen dolsun
main._encoder, main.tuned = None, False
w.start_tuning(force=True)
while w.tuner:
    pump(20)
main.TUNE_TOTAL_LIMIT = orig_limit
saved = json.loads(gui.tune_cache().read_text())
check("ölçüm: süre dolunca güvenli varsayılan seçildi ve kaydedildi",
      main._encoder == main.pick_encoder() and saved["timed_out"] and saved["profile"] == main._encoder
      and "Güvenli" in w.tune_overlay.title.text())
check("ölçüm: iptal butonu yok", not hasattr(w.tune_overlay, "skip"))

# --- Saat şablonları ---------------------------------------------------------------------
import cv2
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QToolButton
import shiboken6


def flush_deletes():
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    pump()


def dark(path, x, y, w_, h_):
    cap = cv2.VideoCapture(str(path)); ok, fr = cap.read(); cap.release()
    return ok and fr[y:y + h_, x:x + w_].mean() < 40


def first_frame_size(path):
    cap = cv2.VideoCapture(str(path)); ok, fr = cap.read(); cap.release()
    return (fr.shape[1], fr.shape[0]) if ok else None


def reset_list():
    w.clear_finished(); pump(300)
    for v in list(w.videos):
        w.remove_video(v)
    pump(300)


check("şablon: başta sadece Standart var", gui.STORE.items == [] and gui.STORE.default_id == gui.STANDARD)
check("şablon: ana ekran etiketi 'Varsayılan saat şablonu'",
      any(l.text() == "Varsayılan saat şablonu:" for l in w.findChildren(gui.QLabel)))
std_filter = main.drawtext_filter(datetime(2026, 1, 1))
check("şablon: Standart filtre çözünürlükten bağımsız ve eskisiyle aynı ölçüler",
      std_filter == main.drawtext_filter(datetime(2026, 1, 1), None, 3840, 2160)
      and "fontsize=30" in std_filter and "boxborderw=4" in std_filter and "x=28" in std_filter and "y=64" in std_filter)

# Düzenleyici: video olmadan
ed = gui.TemplateEditor(w); ed.show(); pump(200)
check("düzenleyici: video yokken 'video seçin' alanı", ed.empty.isVisible() and not ed.canvas.isVisible()
      and "1080p" in ed.size_label.text())
ed.load_video(VIDEOS / "not.txt"); pump()
check("düzenleyici: açılamayan dosya uyarısı, çökme yok", "açılamadı" in ed.video_name.text() and ed.frame is None)
ed.load_video(files[0]); pump(200)
check("düzenleyici: video yüklenince ilk kare görünür", ed.canvas.isVisible() and ed.frame is not None)
std_like = main.style_values(ed.template, 1280, 720)
check("düzenleyici: yeni şablon Standart'ın yerinden başlar", std_like == (30, 24, 60, 4))
x0 = ed.template["x"]
ed._nudge(1, 0); pump()
check("düzenleyici: sağ ok kutuyu sağa kaydırır", ed.template["x"] > x0)
for _ in range(20):
    ed._nudge(-1, -1)
check("düzenleyici: sol üst kenarda durur, dışarı çıkmaz", ed.template["x"] == 0 and ed.template["y"] == 0)
ed.setFocus(); QTest.keyClick(ed, Qt.Key_Down); pump()
check("düzenleyici: klavye oku kutuyu taşır", ed.template["y"] > 0)
ed.name.setFocus(); y1 = ed.template["y"]; QTest.keyClick(ed.name, Qt.Key_Down); pump()
check("düzenleyici: ad yazılırken oklar kutuyu oynatmaz", ed.template["y"] == y1)
ed._dragged(5000, 5000); pump()
fp, dx, dy, pd = main.style_values(ed.template, 1280, 720); rb = main.TextRenderer(fp, pd)
check("düzenleyici: dışarı sürüklenen kutu görüntü içinde kalır", dx + rb.w * 1.06 <= 1281 and dy + rb.h * 1.06 <= 721)
ed._corner(1, 1); ed.slider.setValue(70); pump(200)
font_px, bx, by, pad = main.style_values(ed.template, 1280, 720)
box = main.TextRenderer(font_px, pad)
check("düzenleyici: sağ alt köşeye konup büyütülünce köşede kalır, görüntünün içinde",
      font_px > 40 and 1240 <= bx + box.w * 1.06 <= 1281 and 690 <= by + box.h * 1.06 <= 721)
ed.slider.setValue(120); pump()
fmax, mx, my, mpad = main.style_values(ed.template, 1280, 720); mb = main.TextRenderer(fmax, mpad)
check("düzenleyici: en büyük boyutta da yazı görüntüye sığar", mx >= 0 and mx + mb.w * 1.06 <= 1281)
ed.slider.setValue(70); pump()
check("düzenleyici: boyut yazısı px gösterir", ed.size_label.text().startswith(f"{font_px} px"))
shot(ed, "14_sablon_duzenleyici.png")
ed.name.setText("   ")
ed._save(); pump()
tpl = gui.STORE.items[0] if gui.STORE.items else {}
check("şablon: boş ad 'Şablon 1' olarak kaydedildi", tpl.get("name") == "Şablon 1")
check("şablon: ana ekrandaki seçimde görünüyor", w.template_combo.findData(tpl.get("id")) >= 0)
check("şablon: kaydetmek varsayılanı değiştirmez", gui.STORE.default_id == gui.STANDARD)

ed = gui.TemplateEditor(w, video=files[0]); ed.reject(); pump()
check("şablon: Vazgeç kaydetmez", len(gui.STORE.items) == 1)
ed = gui.TemplateEditor(w, video=files[0]); ed.name.setText("Şablon 1"); ed._save(); pump()
check("şablon: aynı ad '(2)' ile ayrılır", gui.STORE.items[-1]["name"] == "Şablon 1 (2)")
ed = gui.TemplateEditor(w, video=files[0]); ed.name.setText("Standart"); ed._save(); pump()
check("şablon: 'Standart' adı ayrılmış", gui.STORE.items[-1]["name"] == "Standart (2)")
check("şablon: ad en çok 30 karakter", ed.name.maxLength() == 30)
gui.STORE.delete(gui.STORE.items[-1]["id"]); gui.STORE.delete(gui.STORE.items[-1]["id"]); pump()
check("şablon: sonraki öneri 'Şablon 2'", gui.STORE.next_name() == "Şablon 2")

# Dikey ve döndürülmüş video
ed = gui.TemplateEditor(w, template=tpl, video=VIDEOS / "d_telefon.mp4"); ed.show(); pump(200)
pf, px_, py_, ppad = main.style_values(ed.template, 360, 640); pb = main.TextRenderer(pf, ppad)
check("düzenleyici: dikey videoda kutu görüntü içinde", px_ >= 0 and px_ + pb.w * 1.06 <= 361 and py_ + pb.h * 1.06 <= 641)
shot(ed, "16_sablon_dikey.png"); ed.reject()
rot = VIDEOS / "f_dondurulmus.mp4"
subprocess.run([ff, "-loglevel", "error", "-display_rotation", "90", "-i", str(files[1]), "-c", "copy", str(rot)], check=True)
rinfo = main.video_info(rot)
check("döndürülmüş video: görünen boyut (360x640)", (rinfo["width"], rinfo["height"]) == (360, 640))
ed = gui.TemplateEditor(w, template=tpl, video=rot); pump(100)
check("düzenleyici: döndürülmüş videonun karesi de dik", ed.frame is not None and ed.frame.shape[:2] == (640, 360))
ed.reject()

# Ana ekran ve tarih satırları
reset_list()
w.remember.setChecked(False)
w.add_paths([files[0]]); pump(300); tv = w.videos[-1]
r0 = tv.dates[0]
check("satır: şablon seçimi varsayılanı gösterir (Standart)", r0.template_combo.currentText() == "Standart")
check("satır: seçenekler ad ad", [r0.template_combo.itemText(i) for i in range(r0.template_combo.count())]
      == ["Standart", "Şablon 1", "+ Yeni şablon oluştur…"])
r0.edit.setText("03.03.2026 03:03:03"); tv.add_date(); r1 = tv.dates[1]; r1.edit.setText("03.03.2026 03:03:03"); pump()
check("satır: aynı tarih aynı şablonla iki kez eklenemez", r1.problem == "Bu tarih bu şablonla zaten ekli")
r1.template_combo._picked(r1.template_combo.findData(tpl["id"])); pump()
check("satır: aynı tarih farklı şablonla eklenebilir", r1.problem == "" and r1.effective_template() == tpl["id"])
check("satır: diğer satırın seçimi değişmedi", r0.effective_template() == gui.STANDARD)
shot(w, "15_sablon_satirlar.png")

check("çıktı adı: Standart'ta değişmedi",
      w.job_output(tv, r0).name == "a_deniz_03_03_2026_03_03_03.mp4" and w.job_output(tv, r0).parent.name.startswith("2026-03"))
check("çıktı adı: şablonluda şablon adı eki", w.job_output(tv, r1).name == "a_deniz_03_03_2026_03_03_03_Şablon-1.mp4")
w.monthly = False
check("çıktı adı: aylara göre kapalıyken de ek var", w.job_output(tv, r1) == w.out_dir / "a_deniz_03_03_2026_03_03_03_Şablon-1.mp4")
w.monthly = True

# İşlerken kilit, sonra çıktılar
answers[:] = [True, True]; w.run_or_stop(); pump(60)
check("işlerken: ana ekrandaki şablon seçimi kilitli", w.worker and not w.template_combo.isEnabled())
check("işlerken: satırdaki şablon seçimi kilitli", not r0.template_combo.isEnabled() and not r1.template_combo.isEnabled())
wait_worker(w)
check("bitince: ana ekrandaki seçim açık, biten satırınki kilitli",
      w.template_combo.isEnabled() and not r1.template_combo.isEnabled())
std_out, tpl_out = w.job_output(tv, r0), w.job_output(tv, r1)
check("şablon: iki ayrı çıktı oluştu", r0.state == gui.DONE and r1.state == gui.DONE and std_out.exists() and tpl_out.exists())
# Kutunun üst kenarındaki iç boşluk (yazı yok, düz siyah) kontrol edilir
check("şablon: Standart çıktıda kutu sol üstte", dark(std_out, 26, 61, 40, 2))
check("şablon: şablonlu çıktıda kutu sağ altta, sol üst boş", dark(tpl_out, bx + 4, by + 1, 40, 2)
      and not dark(tpl_out, 26, 61, 40, 2))
check("şablon: çıktı boyutu girişle aynı", first_frame_size(tpl_out) == (1280, 720))
jobs = gui.load_stats()["jobs"][-2:]
check("teşhis: işte şablon türü var, adı yok", sorted(j.get("template") for j in jobs) == ["standart", "özel"]
      and "Şablon" not in json.dumps(jobs, ensure_ascii=False))

# Aynı çıktı tekrar: şablonlu dosya için de sorulur
r1.set_state(gui.READY); r0.set_state(gui.READY); pump()
answers[:] = [False]; w.run_or_stop(); pump(100); wait_worker(w)  # "Çıktı zaten var" -> Atla
check("aynı çıktı: şablonlu dosya da 'zaten vardı'", r1.state == gui.EXISTS and r0.state == gui.EXISTS)

# Hata/iptal satırında şablon değişince yeniden işlenebilir
r1.set_state(gui.CANCELLED); pump()
r1.template_combo._picked(r1.template_combo.findData(gui.STANDARD)); pump()
check("satır: iptal edilmiş satırda şablon değişince 'hazır' olur", r1.state == gui.READY)
check("satır: Standart seçilince tekrar aynı tarih uyarısı", r1.problem == "Bu tarih bu şablonla zaten ekli")
r1.template_combo._picked(r1.template_combo.findData(tpl["id"])); pump()

# Ana ekrandan yeni şablon: kaydedilen varsayılan olur
def fake_editor(video=None, template=None):
    e = gui.TemplateEditor(w, template=template, video=video); e._corner(1, 0); e._save(); return e.template
w.open_template_editor = fake_editor
w.template_combo._picked(w.template_combo.findData(gui.TemplateCombo.NEW)); pump()
tpl2 = gui.STORE.items[-1]
check("ana ekran: '+ Yeni şablon oluştur…' kaydedileni varsayılan yapar",
      tpl2["name"] == "Şablon 2" and gui.STORE.default_id == tpl2["id"] and w.template_combo.currentData() == tpl2["id"])
tv.add_date(); r2 = tv.dates[-1]; pump()
check("satır: dokunulmamış satır yeni varsayılanı gösterir", r2.template_combo.currentText() == "Şablon 2"
      and r2.effective_template() == tpl2["id"] and r0.template_combo.currentText() == "Şablon 2")
check("satır: elle seçilen şablon varsayılan değişince korunur", r1.effective_template() == tpl["id"]
      and r1.template_combo.currentText() == "Şablon 1")
r2.template_combo._picked(r2.template_combo.findData(gui.TemplateCombo.NEW)); pump()
tpl3 = gui.STORE.items[-1]
check("satır: satırdan yeni şablon sadece o satıra seçilir",
      r2.effective_template() == tpl3["id"] and gui.STORE.default_id == tpl2["id"])
r2.template_combo._picked(r2.template_combo.findData(tpl2["id"])); pump()
check("satır: varsayılanı seçen satır yine varsayılana uyar", r2.template_id is None)
del w.open_template_editor

# Düzenleme: ad değişince seçimler korunur
edited = dict(tpl); edited["name"] = "Sağ alt büyük"
ed = gui.TemplateEditor(w, template=edited, video=files[0]); ed._save(); pump()
check("düzenle: yeni ad seçimlerde görünür, seçim korunur",
      r1.template_combo.currentText() == "Sağ alt büyük" and r1.effective_template() == tpl["id"]
      and len(gui.STORE.items) == 3)

# Ayarlar ve yönetim penceresi
sd = gui.SettingsDialog(w); sd.show(); pump()
check("ayarlar: şablon satırı sayı ve varsayılanı gösterir", sd.templates_note.text() == "3 kayıtlı şablon · varsayılan: Şablon 2")
check("ayarlar: 'Düzenle' butonu", any(b.text() == "Düzenle" for b in sd.findChildren(gui.QPushButton)))
sd.close()
td = gui.TemplatesDialog(w); td.show(); pump()
shot(td, "17_sablon_yonetimi.png")
names = [l.text() for l in td.findChildren(gui.QLabel) if l.objectName() == "rowTitle"]
check("yönetim: Standart + 3 şablon, varsayılan işaretli", len(names) == 4 and "Şablon 2  · varsayılan" in names)

def sil(name):
    rows = [l.parent() for l in td.findChildren(gui.QLabel) if l.objectName() == "rowTitle" and l.text().startswith(name)]
    btn = [b for b in rows[0].findChildren(QToolButton) if b.text() == "Sil"][0]
    QTest.mouseClick(btn, Qt.LeftButton); pump(100); flush_deletes()

answers[:] = [False]; sil("Sağ alt büyük")
check("yönetim: silmede Vazgeç silmez", len(gui.STORE.items) == 3)
answers[:] = [True]; sil("Sağ alt büyük")
check("yönetim: gerçek tıklamayla sil, çökme yok", len(gui.STORE.items) == 2 and shiboken6.isValid(td)
      and len([l for l in td.findChildren(gui.QLabel) if l.objectName() == "rowTitle"]) == 3)
check("silinen şablonu seçen satır varsayılana döndü", r1.template_id is None
      and r1.effective_template() == tpl2["id"] and r1.template_combo.currentText() == "Şablon 2")
check("silinen şablonun çıktı adında 'Standart' eki yok", "_Standart" not in w.job_output(tv, r1).name)
answers[:] = [True]; sil("Şablon 2")
check("varsayılan silinince Standart olur", gui.STORE.default_id == gui.STANDARD
      and w.template_combo.currentData() == gui.STANDARD and r0.template_combo.currentText() == "Standart")
td.close()
d = gui.TemplatesDialog(w); d.exec = lambda: 0; gui.run_dialog(d); flush_deletes()
check("pencereler kapanınca silinir (bellekte birikmez)", not shiboken6.isValid(d))

# Kayıt: yeniden açılınca aynı; bozuk kayıt açılışı düşürmez
store2 = gui.TemplateStore(w.settings)
check("kayıt: şablonlar ve varsayılan saklanır", [t["id"] for t in store2.items] == [t["id"] for t in gui.STORE.items]
      and store2.default_id == gui.STORE.default_id)
real = w.settings.value("templates")
w.settings.setValue("templates", '[{"name": "eksik"}, 5, {"id": "ok", "name": "İyi", "size": 0.03, "x": 0.1, "y": 0.1}]')
w.settings.setValue("default_template", "yok")
bad = gui.TemplateStore(w.settings)
check("kayıt: bozuk şablonlar atlanır, varsayılan Standart", [t["name"] for t in bad.items] == ["İyi"]
      and bad.default_id == gui.STANDARD)
w.settings.setValue("templates", "{bozuk json")
check("kayıt: bozuk JSON açılışı düşürmez", gui.TemplateStore(w.settings).items == [])
w.settings.setValue("templates", real); w.settings.setValue("default_template", gui.STORE.default_id)

gui.apply_theme("dark")
ed = gui.TemplateEditor(w, template=gui.STORE.items[0], video=files[0]); ed.show(); pump(200)
shot(ed, "18_sablon_duzenleyici_koyu.png"); ed.reject(); gui.apply_theme("light")
for t in list(gui.STORE.items):
    gui.STORE.delete(t["id"])
reset_list()

# --- Teşhis bilgisi --------------------------------------------------------------------
stats = gui.load_stats()
check("teşhis: biten işler kaydedildi", stats["total_jobs"] >= 3 and stats["jobs"][0]["result"] == "tamam"
      and stats["jobs"][0]["res"] == "1280x720")
check("teşhis: hata da kaydedildi", any(j["result"].startswith("hata") for j in stats["jobs"]))
report = gui.diagnostics_report()
print("   " + report.replace("\n", "\n   ")[:900])
check("teşhis: rapor sistem, ölçüm ve işleri içeriyor",
      "teşhis raporu" in report and "İşlemci:" in report and "Hız ölçümü" in report and "tamam" in report)
check("teşhis: raporda dosya adı ve tarih yok",
      not any(x in report for x in ("a_deniz", "uzun", "silinecek", "12.10.2026", str(OUT))))
w.copy_report()
check("teşhis: panoya kopyalandı", "teşhis raporu" in app.clipboard().text())
check("teşhis: hatırlatma balonu yok", "Hız raporunuz" not in w.toast.text.text())

print(f"\n{sum(results)}/{len(results)} geçti")
shutil.rmtree(WORK, ignore_errors=True)
os._exit(0 if all(results) else 1)
