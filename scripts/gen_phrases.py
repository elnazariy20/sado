"""Iboralar ro'yxatini 3 tilda yaratadi: python scripts/gen_phrases.py

Diqqat: phrases/*.yaml ni qo'lda tahrirlagan bo'lsangiz, bu skript ularni qayta yozadi.
"""
import pathlib

P = [
    ("salom", "Salom", "Здравствуйте", "Hello", 0),
    ("rahmat", "Rahmat", "Спасибо", "Thank you", 0),
    ("ha", "Ha", "Да", "Yes", 0),
    ("yoq", "Yo'q", "Нет", "No", 0),
    ("suv", "Menga suv bering", "Дайте мне воды", "Please give me water", 0),
    ("ogriyapti", "Og'riyapti", "Мне больно", "It hurts", 1),
    ("shifokor", "Shifokorni chaqiring", "Позовите врача", "Call the doctor", 1),
    ("nafas", "Nafas ololmayapman", "Мне трудно дышать", "I can't breathe", 1),
    ("yordam", "Yordam bering", "Помогите", "Help me", 1),
    ("hamshira", "Hamshirani chaqiring", "Позовите медсестру", "Call the nurse", 1),
    ("hojatxona", "Hojatxonaga bormoqchiman", "Мне нужно в туалет", "I need the toilet", 0),
    ("ochman", "Qornim och", "Я голоден", "I am hungry", 0),
    ("sovuq", "Sovuq qotyapman", "Мне холодно", "I am cold", 0),
    ("issiq", "Juda issiq", "Мне жарко", "I am hot", 0),
    ("charchadim", "Charchadim", "Я устал", "I am tired", 0),
    ("uxlash", "Uxlamoqchiman", "Я хочу спать", "I want to sleep", 0),
    ("dori", "Dorimni bering", "Дайте лекарство", "Give me my medicine", 0),
    ("yaxshi", "Men yaxshiman", "Я в порядке", "I am fine", 0),
    ("yomon", "O'zimni yomon his qilyapman", "Мне плохо", "I feel bad", 1),
    ("oila", "Oilamni chaqiring", "Позовите мою семью", "Call my family", 0),
    ("telefon", "Telefonimni bering", "Дайте мой телефон", "Give me my phone", 0),
    ("chiroq", "Chiroqni o'chiring", "Выключите свет", "Turn off the light", 0),
    ("deraza", "Derazani oching", "Откройте окно", "Open the window", 0),
    ("yostiq", "Yostiqni to'g'rilang", "Поправьте подушку", "Fix my pillow", 0),
    ("agdaring", "Meni ag'daring", "Переверните меня", "Turn me over", 0),
    ("takrorlang", "Qaytaring", "Повторите", "Please repeat", 0),
    ("tushunmadim", "Tushunmadim", "Я не понял", "I don't understand", 0),
    ("kuting", "Bir daqiqa kuting", "Подождите минуту", "Wait a minute", 0),
    ("soat", "Soat necha bo'ldi", "Который час", "What time is it", 0),
    ("xayr", "Xayr", "До свидания", "Goodbye", 0),
]

root = pathlib.Path(__file__).resolve().parents[1] / "phrases"
for li, lang in enumerate(["uz", "ru", "en"]):
    lines = [f"# Iboralar ({lang}). id barcha tillarda bir xil bo'lishi shart.", "phrases:"]
    for row in P:
        t = row[1 + li].replace('"', '\\"')
        lines.append(f'  - {{id: {row[0]}, text: "{t}", emergency: {str(bool(row[4])).lower()}}}')
    (root / f"{lang}.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("ok")
