"""300 ta iborani 3 tilda yaratadi: python scripts/gen_phrases.py

Format: id | o'zbekcha | ruscha | inglizcha | shoshilinch(1/0)
Birinchi 30 tasi = 1-bosqich (tier 1), qolgan 270 tasi = 2-bosqich (tier 2).
Diqqat: phrases/*.yaml ni qayta yozadi.
"""
import pathlib

DATA = """
salom|Salom|Здравствуйте|Hello|0
rahmat|Rahmat|Спасибо|Thank you|0
ha|Ha|Да|Yes|0
yoq|Yo'q|Нет|No|0
suv|Menga suv bering|Дайте мне воды|Please give me water|0
ogriyapti|Og'riyapti|Мне больно|It hurts|1
shifokor|Shifokorni chaqiring|Позовите врача|Call the doctor|1
nafas|Nafas ololmayapman|Мне трудно дышать|I can't breathe|1
yordam|Yordam bering|Помогите|Help me|1
hamshira|Hamshirani chaqiring|Позовите медсестру|Call the nurse|1
hojatxona|Hojatxonaga bormoqchiman|Мне нужно в туалет|I need the toilet|0
ochman|Qornim och|Я голоден|I am hungry|0
sovuq|Sovuq qotyapman|Мне холодно|I am cold|0
issiq|Juda issiq|Мне жарко|I am hot|0
charchadim|Charchadim|Я устал|I am tired|0
uxlash|Uxlamoqchiman|Я хочу спать|I want to sleep|0
dori|Dorimni bering|Дайте лекарство|Give me my medicine|0
yaxshi|Men yaxshiman|Я в порядке|I am fine|0
yomon|O'zimni yomon his qilyapman|Мне плохо|I feel bad|1
oila|Oilamni chaqiring|Позовите мою семью|Call my family|0
telefon|Telefonimni bering|Дайте мой телефон|Give me my phone|0
chiroq|Chiroqni o'chiring|Выключите свет|Turn off the light|0
deraza|Derazani oching|Откройте окно|Open the window|0
yostiq|Yostiqni to'g'rilang|Поправьте подушку|Fix my pillow|0
agdaring|Meni ag'daring|Переверните меня|Turn me over|0
takrorlang|Qaytaring|Повторите|Please repeat|0
tushunmadim|Tushunmadim|Я не понял|I don't understand|0
kuting|Bir daqiqa kuting|Подождите минуту|Wait a minute|0
soat|Soat necha bo'ldi|Который час|What time is it|0
xayr|Xayr|До свидания|Goodbye|0
bosh_ogriq|Boshim og'riyapti|У меня болит голова|I have a headache|0
qorin_ogriq|Qornim og'riyapti|У меня болит живот|My stomach hurts|0
tomoq_ogriq|Tomog'im og'riyapti|У меня болит горло|My throat hurts|0
kokrak_ogriq|Ko'kragim og'riyapti|У меня болит грудь|My chest hurts|1
bel_ogriq|Belim og'riyapti|У меня болит спина|My back hurts|0
oyoq_ogriq|Oyog'im og'riyapti|У меня болит нога|My leg hurts|0
qol_ogriq|Qo'lim og'riyapti|У меня болит рука|My arm hurts|0
tish_ogriq|Tishim og'riyapti|У меня болит зуб|My tooth hurts|0
quloq_ogriq|Qulog'im og'riyapti|У меня болит ухо|My ear hurts|0
kuchli_ogriq|Og'riq juda kuchli|Боль очень сильная|The pain is very strong|1
ogriq_kamaydi|Og'riq kamaydi|Боль уменьшилась|The pain is less|0
ogriq_kuchaydi|Og'riq kuchaydi|Боль усилилась|The pain is worse|1
kongil_aynish|Ko'nglim aynayapti|Меня тошнит|I feel sick|0
qusmoqchiman|Qusmoqchiman|Меня сейчас вырвет|I am going to vomit|1
bosh_aylanish|Boshim aylanyapti|У меня кружится голова|I feel dizzy|0
isitma|Isitmam bor|У меня температура|I have a fever|0
titrayapman|Titrayapman|Меня знобит|I am shivering|0
terlayapman|Terlayapman|Я потею|I am sweating|0
qichishyapti|Qichishyapti|Чешется|It itches|0
achishyapti|Achishyapti|Жжёт|It burns|0
yurak|Yuragim tez uryapti|У меня быстро бьётся сердце|My heart is racing|1
bosim|Bosimimni o'lchang|Измерьте мне давление|Check my blood pressure|0
harorat|Haroratimni o'lchang|Измерьте мне температуру|Check my temperature|0
ogriq_dori|Og'riq qoldiruvchi bering|Дайте обезболивающее|Give me a painkiller|0
ukol|Ukol qilmang|Не делайте укол|No injection please|0
ukol_qachon|Ukol qachon qilinadi|Когда будет укол|When is the injection|0
tomchi|Tomchini tekshiring|Проверьте капельницу|Check the drip|0
trubka|Trubka bezovta qilyapti|Трубка мешает|The tube is bothering me|0
balgam|Balg'am bor|У меня мокрота|I have phlegm|0
tozalang|Balg'amni tortib oling|Отсосите мокроту|Please suction me|0
kislorod|Kislorod kerak|Нужен кислород|I need oxygen|1
yotal|Yo'talim bor|Я кашляю|I am coughing|0
bogilyapman|Bo'g'ilyapman|Я задыхаюсь|I am choking|1
qon|Qon ketyapti|Идёт кровь|I am bleeding|1
bogich|Bog'ichni almashtiring|Смените повязку|Change the bandage|0
yara|Yaram og'riyapti|Рана болит|The wound hurts|0
uyqu_dori|Uyqu dorisi bering|Дайте снотворное|Give me a sleeping pill|0
dori_ichdim|Dorimni ichdim|Я выпил лекарство|I took my medicine|0
dori_ichmadim|Dorimni ichmadim|Я не выпил лекарство|I did not take my medicine|0
allergiya|Menda allergiya bor|У меня аллергия|I have an allergy|0
nafas_qiyin|Nafas olish qiyin|Тяжело дышать|It is hard to breathe|1
holsizman|Holsizman|У меня нет сил|I feel weak|0
uyqusizlik|Uxlay olmadim|Я не смог уснуть|I could not sleep|0
tush|Yomon tush ko'rdim|Мне приснился плохой сон|I had a bad dream|0
analiz|Analiz natijasi qanday|Какие результаты анализов|What are the test results|0
operatsiya|Operatsiya qachon|Когда операция|When is the surgery|0
uyga_qachon|Uyga qachon chiqaman|Когда меня выпишут|When can I go home|0
shifokor_gapi|Shifokor bilan gaplashmoqchiman|Хочу поговорить с врачом|I want to talk to the doctor|0
tushuntiring|Tushuntirib bering|Объясните мне|Please explain|0
sekin_gapiring|Sekinroq gapiring|Говорите медленнее|Speak more slowly|0
baland_gapiring|Balandroq gapiring|Говорите громче|Speak louder|0
yozib_bering|Yozib bering|Напишите мне|Please write it down|0
ogriq_yoq|Og'riq yo'q|Боли нет|No pain|0
yaxshilandim|Yaxshilandim|Мне лучше|I feel better|0
yomonlashdim|Yomonlashdim|Мне хуже|I feel worse|1
hushimdan|Hushimdan ketyapman|Я теряю сознание|I am fainting|1
tez_yordam|Tez yordam chaqiring|Вызовите скорую|Call an ambulance|1
qorqyapman|Qo'rqyapman|Мне страшно|I am scared|0
xavotir|Xavotirdaman|Я беспокоюсь|I am worried|0
tinchlaning|Xavotir olmang|Не волнуйтесь|Don't worry|0
suv_iliq|Iliq suv bering|Дайте тёплую воду|Give me warm water|0
suv_sovuq|Sovuq suv bering|Дайте холодную воду|Give me cold water|0
choy|Choy ichmoqchiman|Я хочу чаю|I want tea|0
qahva|Qahva ichmoqchiman|Я хочу кофе|I want coffee|0
sut|Sut bering|Дайте молоко|Give me milk|0
sharbat|Sharbat bering|Дайте сок|Give me juice|0
ovqat|Ovqat yemoqchiman|Я хочу есть|I want to eat|0
yemayman|Ovqat yemayman|Я не буду есть|I will not eat|0
toydim|To'ydim|Я наелся|I am full|0
shorva|Sho'rva bering|Дайте суп|Give me soup|0
non|Non bering|Дайте хлеб|Give me bread|0
meva|Meva bering|Дайте фрукты|Give me fruit|0
olma|Olma bering|Дайте яблоко|Give me an apple|0
shirinlik|Shirinlik bering|Дайте сладкое|Give me something sweet|0
tuz|Tuz kam|Мало соли|Not enough salt|0
achchiq|Juda achchiq|Очень остро|Too spicy|0
issiq_ovqat|Ovqat juda issiq|Еда очень горячая|The food is too hot|0
sovuq_ovqat|Ovqat sovib qoldi|Еда остыла|The food is cold|0
qoshiq|Qoshiq bering|Дайте ложку|Give me a spoon|0
stakan|Stakan bering|Дайте стакан|Give me a glass|0
naycha|Naycha bering|Дайте трубочку|Give me a straw|0
yuvinish|Yuvinmoqchiman|Я хочу помыться|I want to wash|0
yuz_yuvish|Yuzimni yuving|Умойте мне лицо|Wash my face|0
tish_yuvish|Tishimni yuvmoqchiman|Хочу почистить зубы|I want to brush my teeth|0
soch|Sochimni tarang|Причешите меня|Comb my hair|0
kiyim|Kiyimimni almashtiring|Смените мне одежду|Change my clothes|0
choyshab|Choyshabni almashtiring|Смените постельное бельё|Change the sheets|0
adyol|Adyol bering|Дайте одеяло|Give me a blanket|0
adyol_ol|Adyolni oling|Уберите одеяло|Take the blanket away|0
otirish|O'tirmoqchiman|Я хочу сесть|I want to sit up|0
yotish|Yotmoqchiman|Я хочу лечь|I want to lie down|0
turish|Turmoqchiman|Я хочу встать|I want to stand up|0
yurish|Yurmoqchiman|Я хочу пройтись|I want to walk|0
boshni_kotar|Boshimni ko'taring|Поднимите изголовье|Raise my head|0
boshni_pastlat|Boshimni pastlating|Опустите изголовье|Lower my head|0
kozoynak|Ko'zoynagimni bering|Дайте мои очки|Give me my glasses|0
eshitish|Eshitish apparatimni bering|Дайте слуховой аппарат|Give me my hearing aid|0
tish_protez|Tish protezimni bering|Дайте мой зубной протез|Give me my dentures|0
salfetka|Salfetka bering|Дайте салфетку|Give me a tissue|0
sochiq|Sochiq bering|Дайте полотенце|Give me a towel|0
xursandman|Xursandman|Я рад|I am happy|0
xafaman|Xafaman|Мне грустно|I am sad|0
zerikdim|Zerikdim|Мне скучно|I am bored|0
asabiy|Asabiylashyapman|Я нервничаю|I am nervous|0
jahlim|Jahlim chiqdi|Я злюсь|I am angry|0
yolgiz|Yolg'iz qoldim|Мне одиноко|I feel lonely|0
sogindim|Sog'indim|Я соскучился|I miss you|0
yaxshi_koraman|Sizni yaxshi ko'raman|Я вас люблю|I love you|0
kechirasiz|Kechirasiz|Извините|Excuse me|0
uzr|Uzr so'rayman|Прошу прощения|I am sorry|0
minnatdor|Sizdan minnatdorman|Я вам благодарен|I am grateful to you|0
katta_rahmat|Katta rahmat|Большое спасибо|Thank you very much|0
marhamat|Marhamat|Не за что|You are welcome|0
iltimos|Iltimos|Пожалуйста|Please|0
yaxshi_dam|Yaxshi dam oling|Хорошего отдыха|Have a good rest|0
xayrli_tong|Xayrli tong|Доброе утро|Good morning|0
xayrli_kun|Xayrli kun|Добрый день|Good afternoon|0
xayrli_kech|Xayrli kech|Добрый вечер|Good evening|0
xayrli_tun|Xayrli tun|Спокойной ночи|Good night|0
qalaysiz|Qalaysiz|Как вы|How are you|0
yaxshimisiz|Yaxshimisiz|У вас всё хорошо|Are you well|0
tabriklayman|Tabriklayman|Поздравляю|Congratulations|0
omad|Omad tilayman|Удачи|Good luck|0
tinch_qoying|Meni tinch qo'ying|Оставьте меня в покое|Leave me alone|0
yonimda|Yonimda qoling|Останьтесь со мной|Stay with me|0
ona|Onamni chaqiring|Позовите мою маму|Call my mother|0
ota|Otamni chaqiring|Позовите моего отца|Call my father|0
turmush|Turmush o'rtog'imni chaqiring|Позовите мужа или жену|Call my spouse|0
farzand|Farzandimni chaqiring|Позовите моего ребёнка|Call my child|0
ogil|O'g'limni chaqiring|Позовите моего сына|Call my son|0
qiz|Qizimni chaqiring|Позовите мою дочь|Call my daughter|0
aka|Akamni chaqiring|Позовите моего брата|Call my brother|0
opa|Opamni chaqiring|Позовите мою сестру|Call my sister|0
dost|Do'stimni chaqiring|Позовите моего друга|Call my friend|0
mehmon|Mehmon keldimi|Ко мне пришли гости|Do I have visitors|0
kim_keldi|Kim keldi|Кто пришёл|Who came|0
kirsin|Kirsin|Пусть войдёт|Let them in|0
kirmasin|Hozir kirmasin|Пусть пока не входит|Not now please|0
qongiroq|Qo'ng'iroq qiling|Позвоните|Make a call|0
uyga_qongiroq|Uyga qo'ng'iroq qiling|Позвоните домой|Call home|0
xabar|Xabar yuboring|Отправьте сообщение|Send a message|0
bolalar|Bolalar qanday|Как дети|How are the children|0
uydagilar|Uydagilar yaxshimi|Дома всё хорошо|Is everyone at home fine|0
salom_ayting|Ularga salom ayting|Передайте им привет|Say hello to them|0
kutaman_sizni|Sizni kutaman|Я буду ждать вас|I will wait for you|0
ha_albatta|Ha, albatta|Да, конечно|Yes, of course|0
kerakmas_yoq|Yo'q, kerak emas|Нет, не нужно|No, not needed|0
bilmayman|Bilmayman|Я не знаю|I don't know|0
bilaman|Bilaman|Я знаю|I know|0
tushundim|Tushundim|Я понял|I understand|0
roziman|Roziman|Я согласен|I agree|0
rozi_emas|Rozi emasman|Я не согласен|I disagree|0
balki|Balki|Может быть|Maybe|0
togri|To'g'ri|Правильно|That is right|0
notogri|Noto'g'ri|Неправильно|That is wrong|0
kerak|Kerak|Нужно|I need it|0
kerak_emas|Kerak emas|Не нужно|I don't need it|0
yana|Yana bering|Ещё, пожалуйста|More please|0
yetarli|Yetarli|Достаточно|That is enough|0
toxtang|To'xtang|Остановитесь|Stop|0
davom|Davom eting|Продолжайте|Continue|0
keyinroq|Keyinroq|Позже|Later|0
hozir|Hozir|Сейчас|Now|0
tezroq|Tezroq|Быстрее|Faster|0
sekinroq|Sekinroq|Медленнее|Slower|0
kutaman|Kutaman|Я подожду|I will wait|0
eshitmadim|Eshitmadim|Я не расслышал|I did not hear|0
korinmayapti|Ko'rinmayapti|Не видно|I can't see|0
gapira_olmayman|Men gapira olmayman|Я не могу говорить|I cannot speak|0
labimga_qarang|Labimga qarang|Смотрите на мои губы|Look at my lips|0
harfma_harf|Harfma-harf aytaman|Я скажу по буквам|I will spell it|0
boshqa_soz|Boshqa so'z|Другое слово|Another word|0
bu_emas|Yo'q, bu emas|Нет, не это|No, not that|0
ha_shu|Ha, shu|Да, это|Yes, that one|0
muhim|Bu muhim|Это важно|This is important|0
shoshilinch|Bu shoshilinch|Это срочно|This is urgent|1
savolim|Savolim bor|У меня есть вопрос|I have a question|0
aytmoqchiman|Bir narsa aytmoqchiman|Я хочу кое-что сказать|I want to say something|0
oylab_koray|O'ylab ko'ray|Дайте подумать|Let me think|0
joyida|Hammasi joyida|Всё в порядке|Everything is fine|0
bugun|Bugun|Сегодня|Today|0
ertaga|Ertaga|Завтра|Tomorrow|0
kecha|Kecha|Вчера|Yesterday|0
ertalab|Ertalab|Утром|In the morning|0
kechqurun|Kechqurun|Вечером|In the evening|0
tunda|Tunda|Ночью|At night|0
bir|Bir|Один|One|0
ikki|Ikki|Два|Two|0
uch|Uch|Три|Three|0
tort|To'rt|Четыре|Four|0
besh|Besh|Пять|Five|0
olti|Olti|Шесть|Six|0
yetti|Yetti|Семь|Seven|0
sakkiz|Sakkiz|Восемь|Eight|0
toqqiz|To'qqiz|Девять|Nine|0
on|O'n|Десять|Ten|0
besh_daqiqa|Besh daqiqa|Пять минут|Five minutes|0
bir_soat|Bir soat|Один час|One hour|0
qanday_kun|Bugun qanday kun|Какой сегодня день|What day is it today|0
sana|Bugun nechanchi sana|Какое сегодня число|What is the date today|0
qachon|Qachon|Когда|When|0
uzoq|Uzoq vaqt|Долго|A long time|0
tez_orada|Tez orada|Скоро|Soon|0
har_kuni|Har kuni|Каждый день|Every day|0
hech_qachon|Hech qachon|Никогда|Never|0
tv_yoq|Televizorni yoqing|Включите телевизор|Turn on the TV|0
tv_ochir|Televizorni o'chiring|Выключите телевизор|Turn off the TV|0
ovoz_past|Ovozini pasaytiring|Сделайте тише|Turn it down|0
ovoz_baland|Ovozini balandlating|Сделайте громче|Turn it up|0
chiroq_yoq|Chiroqni yoqing|Включите свет|Turn on the light|0
deraza_yop|Derazani yoping|Закройте окно|Close the window|0
eshik_och|Eshikni oching|Откройте дверь|Open the door|0
eshik_yop|Eshikni yoping|Закройте дверь|Close the door|0
parda_yop|Pardani torting|Задёрните шторы|Close the curtains|0
parda_och|Pardani oching|Откройте шторы|Open the curtains|0
konditsioner|Konditsionerni yoqing|Включите кондиционер|Turn on the air conditioner|0
isitgich|Isitgichni yoqing|Включите обогреватель|Turn on the heater|0
shovqin|Juda shovqin|Очень шумно|It is too noisy|0
jimjit|Jimjitlik kerak|Нужна тишина|I need quiet|0
musiqa|Musiqa qo'ying|Включите музыку|Play some music|0
quron|Qur'on qo'ying|Включите Коран|Play the Quran|0
namoz|Namoz o'qimoqchiman|Я хочу помолиться|I want to pray|0
kitob|Kitob o'qib bering|Почитайте мне книгу|Read me a book|0
yangilik|Yangiliklarni ayting|Расскажите новости|Tell me the news|0
zaryad|Telefonni zaryadga qo'ying|Поставьте телефон на зарядку|Charge my phone|0
tashqari|Tashqariga chiqmoqchiman|Хочу выйти на улицу|I want to go outside|0
aravacha|Aravachaga o'tqazing|Посадите меня в коляску|Put me in the wheelchair|0
hovli|Hovliga olib chiqing|Выведите меня во двор|Take me to the yard|0
uyga|Uyga ketmoqchiman|Я хочу домой|I want to go home|0
shamollat|Xonani shamollating|Проветрите комнату|Air the room|0
nima|Nima|Что|What|0
kim|Kim|Кто|Who|0
qayerda|Qayerda|Где|Where|0
nega|Nega|Почему|Why|0
qanday|Qanday|Как|How|0
qancha|Qancha|Сколько|How much|0
nima_boldi|Nima bo'ldi|Что случилось|What happened|0
qayerdaman|Men qayerdaman|Где я|Where am I|0
ahvolim|Ahvolim qanday|Как моё состояние|How is my condition|0
nima_qilyapsiz|Nima qilyapsiz|Что вы делаете|What are you doing|0
ismingiz|Ismingiz nima|Как вас зовут|What is your name|0
mening_ismim|Mening ismim|Меня зовут|My name is|0
narxi|Bu qancha turadi|Сколько это стоит|How much does it cost|0
raqamingiz|Telefon raqamingiz qanday|Какой у вас номер телефона|What is your phone number|0
kim_shifokor|Mening shifokorim kim|Кто мой врач|Who is my doctor|0
qanday_dori|Bu qanday dori|Что это за лекарство|What medicine is this|0
qancha_qoldi|Qancha vaqt qoldi|Сколько осталось|How much longer|0
mumkinmi|Mumkinmi|Можно|May I|0
yordam_kerakmi|Yordam kerakmi|Нужна помощь|Do you need help|0
qaytasizmi|Qaytib kelasizmi|Вы вернётесь|Will you come back|0
koz_ogriq|Ko'zim og'riyapti|У меня болят глаза|My eyes hurt|0
chuqur_nafas|Chuqur nafas olay|Дайте глубоко вздохнуть|Let me take a deep breath|0
yotolmayman|Yotolmayapman|Не могу лежать|I can't lie down|0
qimirlay_olmayman|Qimirlay olmayapman|Не могу пошевелиться|I can't move|1
qol_uvushdi|Qo'lim uvushdi|Рука онемела|My hand is numb|0
oyoq_uvushdi|Oyog'im uvushdi|Нога онемела|My leg is numb|0
shishdi|Shishib ketdi|Опухло|It is swollen|0
ogiz_quruq|Og'zim qurib qoldi|У меня сухо во рту|My mouth is dry|0
lab_quruq|Labim qurib qoldi|Губы пересохли|My lips are dry|0
krem|Krem surting|Нанесите крем|Apply some cream|0
massaj|Massaj qiling|Сделайте массаж|Give me a massage|0
grelka|Grelka bering|Дайте грелку|Give me a hot water bottle|0
muz|Muz qo'ying|Приложите лёд|Put some ice on it|0
kok_choy|Ko'k choy bering|Дайте зелёный чай|Give me green tea|0
asal|Asal bering|Дайте мёд|Give me honey|0
dush|Dush qabul qilmoqchiman|Хочу принять душ|I want to take a shower|0
soqol|Soqolimni oling|Побрейте меня|Shave me|0
tirnoq|Tirnog'imni oling|Подстригите ногти|Cut my nails|0
tagliq|Tagligimni almashtiring|Смените подгузник|Change my diaper|0
utka|Utka bering|Дайте судно|Give me the bedpan|0
"""

rows = [ln.split("|") for ln in DATA.strip().splitlines()]
ids = [r[0] for r in rows]
assert len(ids) == len(set(ids)), "takroriy id bor"
assert all(len(r) == 5 for r in rows), "format xato"
root = pathlib.Path(__file__).resolve().parents[1] / "phrases"
for li, lang in enumerate(["uz", "ru", "en"]):
    out = [f"# Iboralar ({lang}), {len(rows)} ta. id barcha tillarda bir xil. tier 1 = 1-bosqich.",
           "phrases:"]
    for n, r in enumerate(rows):
        t = r[1 + li].replace('"', '\\"')
        out.append(f'  - {{id: {r[0]}, text: "{t}", emergency: {"true" if r[4] == "1" else "false"}, '
                   f'tier: {1 if n < 30 else 2}}}')
    (root / f"{lang}.yaml").write_text("\n".join(out) + "\n", encoding="utf-8")
print("ok", len(rows))
