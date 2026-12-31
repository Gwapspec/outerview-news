"""The news job's rules on made-up stories: python3 -I test_gkg.py (exit 1 on the first failure)."""
import importlib.util, json, os, sys, tempfile
spec = importlib.util.spec_from_file_location('gkg', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gkg.py'))
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
ok = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or (c or sys.exit(1))
# outlet countries
ok(g.outlet_country('www.bbc.co.uk') == 'UK', 'bbc.co.uk is UK (FIPS)')
ok(g.outlet_country('lemonde.fr') == 'FR', 'lemonde.fr is FR')
ok(g.outlet_country('someone.wordpress.com') == '', 'a blog on a shared host has no country')
ok(g.outlet_country('medium.com') == '', 'a shared host has no country')
ok(g.outlet_country('not-a-real-outlet-xyz.example') == '', 'unknown stays unknown')
ok(g.outlet_country('noticias.sapo.pt') == g.outlet_country('sapo.pt') != '', 'a subdomain takes its parent')
ok(g.outlet_country('') == '' and g.outlet_country(None) == '', 'empty is unknown')
# UTF-8 read as Windows-1252 ("mojibake"): repaired where the whole headline comes back clean, else as it was
ok(g.tidy('Estiman que aumente PensiÃ³n del Bienestar a $6,700 en 2027') == 'Estiman que aumente Pensión del Bienestar a $6,700 en 2027', 'PensiÃ³n is Pensión')
ok(g.tidy('Investment, Inclusion Key to Nigeriaâ€™s National Security') == 'Investment, Inclusion Key to Nigeria’s National Security', 'Nigeriaâ€™s is Nigeria’s')
ok(g.tidy('Â¿Oaxaca para turistas y no para oaxaqueÃ±os? Rentas y alimentos') == '¿Oaxaca para turistas y no para oaxaqueños? Rentas y alimentos', 'Â¿ and Ã± are ¿ and ñ')
ok(g.tidy('Prepara EU regalito navideÃ±o para Mexico ðŸŽ¦') == 'Prepara EU regalito navideño para Mexico 🎦', 'a broken picture sign is mended too')
ok(g.tidy('EntregÃ³ UACH plazas de internado mÃ©dico para 2027 ðŸ"¸') == 'Entregó UACH plazas de internado médico para 2027', 'a picture sign with a flattened quote mark (📸 or 🔸?) is dropped, the letters mended')
ok(g.tidy('Clima en Chihuahua ðŸ"¸') == 'Clima en Chihuahua', 'such a sign alone is dropped')
ok(g.tidy('Clima en Chihuahua ðŸ“¸') == 'Clima en Chihuahua 📸', 'a whole one (its curly mark kept) is mended, not dropped')
ok(g.tidy('Robos en Los \u00c3\u0081ngeles aumentan') == 'Robos en Los Ángeles aumentan', 'Los Ãngeles (with its hidden byte) is Los Ángeles')
ok(g.tidy('Confirma Tepjf reparto de pluris y â€˜bateaâ€™ a la oposiciÃ') == 'Confirma Tepjf reparto de pluris y ‘batea’ a la oposici', 'a line cut inside a letter loses only the half letter')
ok(g.tidy('Nada mudou no país do IRÃ') == 'Nada mudou no país do IRÃ', 'a Portuguese line ending in Ã stays')
ok(g.tidy('Surge in diesel imports disturbing \u00e2\u20ac" Yusuf - Blueprint Newspapers Limited') == 'Surge in diesel imports disturbing \u2014 Yusuf - Blueprint Newspapers Limited', 'a misread dash whose quote mark was flattened is a dash')
ok(g.tidy('2027:\u00c2 Kwara people tasted PDP, APC, know which is better \u00e2\u20ac" Saraki - Blueprint') == '2027: Kwara people tasted PDP, APC, know which is better \u2014 Saraki - Blueprint', 'and a misread no-break space in the same line is a space')
ok(g.tidy('Ex-\u00c2 says "yes" to the deal') == 'Ex-\u00c2 says "yes" to the deal', 'a plain quote with no misread dash is left as it is')
ok(g.tidy('OPERAÇÃO WINDSOR: FICCO mira núcleo de facção criminosa') == 'OPERAÇÃO WINDSOR: FICCO mira núcleo de facção criminosa', 'Portuguese capitals stay')
ok(g.tidy('O IRÃ VOLTA A AMEAÇAR ATACAR AS BASES') == 'O IRÃ VOLTA A AMEAÇAR ATACAR AS BASES', 'IRÃ stays')
ok(g.tidy('東京で地震 — Ã© is not touched where the line is not all one fault') == '東京で地震 — Ã© is not touched where the line is not all one fault', 'a mixed line stays as it was')
rows = g.finish([{'u': 'https://x.mx/1', 'd': 'x.mx', 't': 'Identifican a mujer que muriÃ³ en la Junta', 'pl': 'Los RÃ\u00ados'}])
ok(rows[0]['t'] == 'Identifican a mujer que murió en la Junta', 'a kept row is mended when its file is written again')
# headline keys
ok(g.title_key('النفط يواصل مكاسبه.. برنت يرتفع 3 دولارات') != g.title_key('بيت التمويل يقرع جرس 3 إدراج'), 'two Arabic headlines with the same digit are two stories')
ok(g.title_key('Vote: Senate PASSES bill!') == g.title_key('vote senate passes bill'), 'case and marks do not matter')
ok(g.title_key('三个关键词解读前10个月') != g.title_key('前10个月我国外贸进出口数据'), 'two Chinese headlines are two stories')
# carry: n counts outlets, not copies; links in step
a = {'u': 'https://a.com/1', 'd': 'a.com', 't': 'T'}
g.carry(a, {'u': 'https://a.com/2', 'd': 'a.com'})
ok(a.get('n', 1) == 1 and a['ds'] == ['a.com'], 'the same outlet twice is one outlet')
g.carry(a, {'u': 'https://lemonde.fr/x', 'd': 'lemonde.fr'})
ok(a['n'] == 2 and a['us'] == ['https://a.com/1', 'https://lemonde.fr/x'], 'a second outlet is counted and linked')
old = {'u': 'https://a.com/1', 'd': 'a.com', 'ds': ['a.com', 'b.com', 'c.com'], 'n': 3, 't': 'T'}
g.carry(old, {'u': 'https://bbc.co.uk/x', 'd': 'bbc.co.uk'})
ok(old['us'] == ['https://a.com/1', '', '', 'https://bbc.co.uk/x'] and old['n'] == 4, 'a row from before links: old outlets have no link, new ones do')
for i in range(60): g.carry(old, {'u': 'https://o%d.com/x' % i, 'd': 'o%d.com' % i})
ok(len(old['ds']) == g.OUTLETS == len(old['us']) and old['n'] == 64, 'names stop at OUTLETS, the count goes on')
g.finish([old, a, {'u': 'u', 'd': 'not-a-real-outlet-xyz.example', 't': 'x'}])
ok(len(old['dc']) == len(old['ds']) and old['dc'][3] == 'UK', 'countries in step with names')
ok(a['dc'] == [g.outlet_country('a.com'), 'FR'], 'dc for a two-outlet row')
# write_topic end to end
d = tempfile.mkdtemp()
mk = lambda u, dom, t, ts='20991231000000': {'u': u, 'd': dom, 't': t, 'la': 1, 'lo': 1, 'pl': 'X', 'cc': 'US', 'ct': '3', 'ts': ts, 'lg': 'eng', 'im': '', 'tn': 0, 'pg': ['vote', 'law'], 'mc': 'US'}
st = [mk('https://nytimes.com/1', 'nytimes.com', 'Senate passes the budget bill after a long night'), mk('https://lemonde.fr/1', 'lemonde.fr', 'Senate passes the budget bill after a long night'), mk('https://x.wordpress.com/1', 'x.wordpress.com', 'Senate passes the budget bill after a long night'), mk('https://nytimes.com/2', 'nytimes.com', 'A different headline about the election count')]
g.write_politics(d, st, '20000101000000')
g.write_politics(d, [mk('https://bbc.co.uk/9', 'bbc.co.uk', 'Senate passes the budget bill after a long night')], '20000101000000')
rows = json.load(open(os.path.join(d, 'politics.json'), encoding='utf-8'))['s']
big = next(r for r in rows if 'ds' in r)
ok(big['n'] == 4 and big['ds'] == ['nytimes.com', 'lemonde.fr', 'x.wordpress.com', 'bbc.co.uk'] and big['dc'] == ['US', 'FR', '', 'UK'] and len(big['us']) == 4, 'a second run adds to the first: 4 outlets, 3 countries, one unknown')
one = next(r for r in rows if 'ds' not in r)
ok(one.get('dc') == ['US'] and 'us' not in one, 'a one-outlet row carries its outlet country')
# country files
c = tempfile.mkdtemp()
row = lambda u, t, cc='FR', mc=None, n=1, ts='20991231000000', lg='fra', **more: dict({'u': u, 'd': u.split('/')[2], 't': t, 'la': 1, 'lo': 1, 'pl': 'X', 'cc': cc, 'ct': '3', 'ts': ts, 'lg': lg, 'im': '', 'tn': 0, 'n': n}, **({'mc': mc} if mc else {}), **more)
put = lambda name, rows: json.dump({'s': rows}, open(os.path.join(c, name), 'w', encoding='utf-8'))
put('40_0.json', [row('https://a.fr/%d' % i, 'Une histoire de France numero %d bien distincte' % i, mc='FR', n=i + 1) for i in range(15)]
    + [row('https://lemonde.fr/copy', 'Une histoire de France numero 14 bien distincte', mc='FR', n=40),
       row('https://b.com/us', 'A story that opens in Paris about America', mc='US', lg='eng'),
       row('https://c.fr/old', 'Une vieille histoire de la semaine derniere', mc='FR', ts='20000101000000'),
       row('https://d.de/1', 'Eine Geschichte aus der Zeit vor dem Landeszeichen', cc='GM', lg='deu'),
       row('https://e.com/1', 'A story placed nowhere in particular at all', cc='', lg='eng')])
put('politics.json', [row('https://a.fr/3', 'Une histoire de France numero 3 bien distincte', mc='FR', pg=['vote']), row('https://p.fr/1', 'Le parlement vote le budget de la nation', mc='FR', pg=['law']), row('https://p.com/2', 'A vote in Paris about Washington', mc='US', lg='eng', pg=['vote'])])
put('money.json', [row('https://m.fr/1', 'La banque centrale garde son taux directeur', mc='FR', mg=['rate'])])
open(os.path.join(c, 'state.json'), 'w').write('{}')
os.makedirs(os.path.join(c, 'country')); open(os.path.join(c, 'country', 'ZZ.json'), 'w').write('{}')
n, total = g.write_countries(c, '20500101000000')
fr = json.load(open(os.path.join(c, 'country', 'FR.json'), encoding='utf-8'))
ok(len(fr['top']) == g.COUNTRY_TOP and fr['top'][0]['u'] == 'https://lemonde.fr/copy' and fr['top'][0]['n'] == 40, 'top: the twelve most carried, one row per headline, the bigger copy kept')
ok(all(s['u'] != 'https://b.com/us' and s['u'] != 'https://c.fr/old' for s in fr['top']), 'top: no story that names another country most, none older than a day')
ok([s['u'] for s in fr['politics']] == ['https://a.fr/3', 'https://p.fr/1'] and [s['u'] for s in fr['money']] == ['https://m.fr/1'], 'politics and money: the rows at home only')
ok(fr['cc'] == 'FR' and fr['source'] == 'GDELT' and 'dc' in fr['top'][0], 'the file names its country and source; top rows carry outlet countries')
ok(os.path.exists(os.path.join(c, 'country', 'GM.json')) and not os.path.exists(os.path.join(c, 'country', 'US.json')), 'a row from before mc counts by its first city; a country only named from abroad gets no file')
ok(not os.path.exists(os.path.join(c, 'country', 'ZZ.json')), 'a country that went quiet loses its file')
idx = json.load(open(os.path.join(c, 'country', 'index.json'), encoding='utf-8'))['c']
ok(n == 2 and set(idx) == {'FR', 'GM'} and idx['GM'] == {'deu': 1}, 'the index lists the countries with a file')
ok(idx['FR'] == {'fra': 14} and total == 15, 'the index counts a story once across the three lists (12 top, of which one is in politics, plus 2)')
os.makedirs(os.path.join(c, 'x'), exist_ok=True)
ok(sorted(n_ for n_ in os.listdir(c) if n_.endswith('.json') and n_ not in g.NOT_TILES) == ['40_0.json'], 'the country folder is not taken for a tile')
# a country's own outlets first
h = tempfile.mkdtemp()
json.dump({'s': [row('https://bbc.co.uk/royal', 'A prince speaks about French wildlife at an awards night', mc='FR', n=33, lg='eng'),
                 row('https://lemonde.fr/calais', 'Calais un salarie meurt apres une chute dans un entrepot', mc='FR', n=9, ds=['lemonde.fr'] + ['o%d.fr' % i for i in range(8)]),
                 row('https://a.fr/x', 'Une histoire sans pays connu pour son site', mc='FR', n=20),
                 row('https://nytimes.com/p', 'Paris court rules on the pension reform appeal', mc='FR', n=3, lg='eng', ds=['nytimes.com', 'lemonde.fr'])]},
          open(os.path.join(h, '40_0.json'), 'w', encoding='utf-8'))
g.write_countries(h, '20500101000000')
top = [s['u'] for s in json.load(open(os.path.join(h, 'country', 'FR.json'), encoding='utf-8'))['top']]
ok(top == ['https://lemonde.fr/calais', 'https://nytimes.com/p', 'https://bbc.co.uk/royal', 'https://a.fr/x'], "top: stories an outlet based in the country carries come first, then the most carried")
ok(g.home_carried({'d': 'lemonde.fr'}, 'FR') and not g.home_carried({'d': 'bbc.co.uk'}, 'FR') and not g.home_carried({'d': 'a.fr'}, 'FR'), 'home: by the outlet list; an outlet not on it has no country')
# token-shaped links (2026-11-13: GitHub's push protection refused a headline link and the news stopped)
ok(bool(g.TOKENISH.search('https://example.pt/noticias/li' + 'p_AbCdEf1234567890xyz')), 'a link shaped like a Lichess token is caught')
ok(bool(g.TOKENISH.search('https://x.com/ghp_' + 'a' * 36)), 'a link shaped like a GitHub token is caught')
ok(not g.TOKENISH.search('https://www.reuters.com/world/asia-pacific/philip_morris-results-2026-11-13/'), 'an ordinary link is kept')
ok(not g.TOKENISH.search('Philippines: skip_the_queue at Manila airport, AIzawl talks'), 'an ordinary headline is kept')
# a paid feature is not news (world-view docs/TRUE-USE.md, the morning read of 2026-12-11)
ok(g.paid({'u': 'https://www.covnews.com/online_features/seasonal/how-to-prevent-falls/article_1b2c.html'}), 'a link under /online_features/ is a paid feature')
ok(g.paid({'u': '', 'us': ['https://a.com/online_features/travel/x.html', 'https://b.com/online_features/travel/y.html', 'https://c.com/news/z']}), 'so is a row most of whose outlets ran it there')
ok(not g.paid({'u': 'https://www.wowt.com/2026/12/10/eisenkot-wins-vote/', 'us': ['https://www.wowt.com/2026/12/10/eisenkot-wins-vote/', 'https://b.com/online_features/x']}), 'a news story one outlet filed there is kept')
ok(not g.paid({'u': 'https://example.com/features/online-banking-outage'}) and not g.paid({'u': ''}), 'an ordinary link is kept, and a row with no link')
# lottery tips are not news: named for a city, they were pinned to it (2026-12-20)
ok(g.paid({'u': 'https://example.com/a', 't': 'Prediksi Syair Tokyo Hari Ini Minggu 20 Desember 2026'}) and g.paid({'u': 'https://example.com/b', 't': '101touchfm | Bandar Togel Terpercaya 2026: Panduan Memilih'}), 'a page of lottery tips is dropped by its title')
ok(not g.paid({'u': 'https://example.com/c', 't': 'Prediksi Skor Arema vs Persib Sore Ini: Maung Bandung Diunggulkan'}) and not g.paid({'u': 'https://example.com/d', 't': 'Hujan Merata Mengintai Jakarta! Ini Prediksi Cuaca BMKG untuk Minggu Sore'}) and not g.paid({'u': 'https://example.com/e', 't': 'Syair Melayu dibacakan di Festival Sastra Jakarta'}), 'a score forecast, a weather forecast and a poem are kept')
# a listed company's filing, posted as a headline (2026-12-29: 152 of them stood on Shanghai): its share's short name, its number, a colon
for x in ['华联股份(000882):召开2027年第一次临时股东会的通知- CFi.CN 中财网', '[HK]中国海外宏洋集团(00081):持续关连交易 - 重续框架协议- CFi.CN 中财网', '*ST利源(002501):详式权益变动报告书- CFi.CN 中财网', '深证100ETF融通 (159219): 基金产品资料概要更新- CFi.CN 中财网', '[担保]中洲控股(000042):为子公司融资提供担保- CFi.CN 中财网']:
    ok(g.not_news(x), 'a filing is not news: ' + x[:30])
for x in ['马斯克辟谣英伟达芯片特供 SpaceX AI布局受关注- CFi.CN 中财网', '贵州茅台（600519）股价大涨，市值重回两万亿元', '上海土拍迎来翘尾行情，全年成交总额近1400亿', 'Shanghai Electric (601727.SS) rolls out 25MW offshore wind turbine: report', 'Road closed (12345): drivers told to wait', 'Tesla (TSLA): what to know before the bell']:
    ok(not g.not_news(x), 'news about a company is kept: ' + x[:30])
# a horoscope and an escort's advertisement are not news (2026-12-25: they opened Los Angeles and Dubai)
for x in ['Video: HORÓSCOPO CAPRICORNIO 2027 PREDICCIONES 2027 Soralla de los Ángeles trome', 'Horoscope du 25 décembre: vos prévisions', 'Гороскоп на завтра: что ждет все знаки Зодиака', '4 Zodiac Signs Receive Well-Deserved Abundance & Luck On December 25', 'حظك اليوم الجمعة 25 ديسمبر 2026: توقعات الأبراج', '聖誕節3星座運勢旺翻', 'Evening Hospitality and Private Companion Etiquette in Dubai Marina and Downtown #Dubai']:
    ok(g.paid({'u': 'https://example.com/h', 't': x}), 'no news by its title: ' + x[:44])
for x in ['Stalin taunts TN CM over 3 files, says no astrologer, auspicious time needed to open policy files', 'Police close escort service in Leeds after raids', 'Zodiac killer cipher solved after 51 years', 'Fire crews escort residents home in Dubai Marina', 'Companion planting: how to keep pests off your tomatoes', 'New telescope finds a comet in the constellation of Leo']:
    ok(not g.paid({'u': 'https://example.com/n', 't': x}), 'news is kept: ' + x[:44])
# the headline in its own language (world-view docs/TRUE-PLACE.md, 2026-12-25)
def hc(title, lang, home):
    r = g.headline_city(title, lang, home)
    return r and r[0]
for title, lang, home, want in [
        ('Napoli, neonata muore dopo un parto travagliato', 'ita', 'IT', 'Naples'),
        ('Un ancien médecin breton condamné pour viols retrouvé à Lille après deux ans de cavale', 'fra', 'FR', 'Lille'),
        ('Emcali: cortes y trabajos en Cali este 25 de diciembre', 'spa', 'CO', 'Cali'),
        ('Defesa Civil emite alerta vermelho para tempestades em Ponta Grossa', 'por', 'BR', 'Ponta Grossa'),
        ('A46 bei Neuss: Auto steht in Flammen', 'deu', 'GM', 'Neuss'),
        ('В Омске за 850 млн рублей построят комплекс', 'rus', 'RS', 'Omsk'),
        ('Шквалистый ветер опрокинул четыре «Газели» под Махачкалой', 'rus', 'RS', 'Makhachkala'),
        ('深圳冲出一家电子材料IPO', 'zho', 'CH', 'Shenzhen'),
        ('تعز.. حين يصبح الحصار والقتل سؤالاً', 'ara', 'YM', 'Taiz'),
        ('Two held with banned thread in Ludhiana', 'eng', 'IN', 'Ludhiana')]:
    ok(hc(title, lang, home) == want, 'the headline says where: ' + want)
for title, lang, home, why in [
        ('Исчезновение семьи Усольцевых в Красноярском крае', 'rus', 'RS', 'a region is not its city'),
        ('Natal sem água: moradores denunciam falta de abastecimento', 'por', 'BR', 'Natal is Christmas'),
        ('Milhares celebram Natal em Belém após anos de guerra', 'por', 'BR', 'Belém is Bethlehem too'),
        ('Brote de influenza en San Luis Potosí', 'spa', 'US', 'San Luis Potosi is not St. Louis'),
        ('Asegura FGE en Buenavista motocicleta y droga', 'spa', 'MX', 'fifty towns are called Buenavista'),
        ('Celulares en las cárceles de alta seguridad', 'spa', 'BL', 'a word that holds a name is not the name'),
        ('Napoli, neonata muore dopo un parto', 'ita', 'SP', 'a city abroad needs more than the headline'),
        ('Hay alerta por el clima en todo el país', 'spa', 'PE', 'clima does not name Lima'),
        ('Fernando Mendoza habla de su futuro', 'spa', 'AR', 'a surname says no place'),
        ('Napoli, neonata muore dopo un parto', 'ita', '', 'a paper of no known country says none')]:
    ok(hc(title, lang, home) is None, why)
CH = "1#China#CH#CH##35#105#CH#40;4#Beijing, Beijing, China#CH#CH22##39.929#116.388#-1898541#2500"
ok(g.best_location('4#Jingdong, Guangdong, China#CH#CH30##23.5#116.2#-1#10;4#Jingdong, Guangdong, China#CH#CH30##23.5#116.2#-1#80;4#Jingdong, Guangdong, China#CH#CH30##23.5#116.2#-1#300;' + CH, '刘强东出手那一刻，有没有想起孙宏斌的悲剧', 'CH', 'zho')['type'] == '1', 'JD.com is no village in Guangdong: the story sits on China')
ok(g.best_location('4#Guan Cun, Guangdong, China#CH#CH30##23.5#116.2#-1#10;4#Guan Cun, Guangdong, China#CH#CH30##23.5#116.2#-1#50;1#Vietnam#VM#VM##16#106#VM#900', '广角镜头销量排行榜 出行轻装上阵', 'CH', 'zho') is None, 'nor is an advert for lenses news of Vietnam')
ok(g.best_location('4#Parma, Punjab, Pakistan#PK#PK04##31#72#-2#10;4#Parma, Punjab, Pakistan#PK#PK04##31#72#-2#90;1#Pakistan#PK#PK##30#70#PK#95', "Parma, donna nuda e ferita abbandonata davanti all'ospedale: è giallo", 'IT', 'ita')['name'] == 'Parma', 'Parma is in Italy when an Italian paper opens with it')
ok(g.best_location('', 'Napoli, neonata muore dopo un parto travagliato', 'IT', 'ita')['name'] == 'Naples', 'a story GDELT gave no place has the one its headline says')
ok(g.best_location('4#Cayma, Arequipa, Peru#PE#PE04##-16.38#-71.55#-3#10;4#Cayma, Arequipa, Peru#PE#PE04##-16.38#-71.55#-3#60', 'Arequipa: gastó 117 mil soles en campaña', 'PE', 'spa')['name'].startswith('Cayma'), 'a district of the city the headline names keeps its own pin')
pf = tempfile.mkdtemp()
json.dump({'s': [row('https://a.com/online_features/seasonal/falls.html', 'How to prevent falls this holiday season and beyond', n=50, ds=['a.com'] + ['p%d.com' % i for i in range(39)], us=['https://a.com/online_features/seasonal/falls.html'] + ['https://p%d.com/online_features/seasonal/falls_%d.html' % (i, i) for i in range(39)]),
                 row('https://n.com/news/vote', 'Parliament votes in a new prime minister', n=4, ds=['n.com', 'm.com', 'k.com', 'j.com'], us=['https://n.com/news/vote', 'https://m.com/world/vote-2', 'https://k.com/a/vote-3', 'https://j.com/b/vote-4'])]},
          open(os.path.join(pf, '30_30.json'), 'w', encoding='utf-8'))
kept_rows = [s for s in json.load(open(os.path.join(pf, '30_30.json'), encoding='utf-8'))['s'] if not g.paid(s)]
ok([s['u'] for s in kept_rows] == ['https://n.com/news/vote'], 'a tile keeps the news and drops the feature fifty papers printed')
# the search file (world-view docs/NEWS-SEARCH.md, row 75)
f = tempfile.mkdtemp()
json.dump({'s': [row('https://a.com/1', 'Nvidia shares fall', n=3, ds=['a.com', 'b.com', 'c.com']), row('https://a.com/2', 'A cat show in Leeds', n=1)]}, open(os.path.join(f, '50_0.json'), 'w', encoding='utf-8'))
json.dump({'s': [row('https://z.com/9', 'NVIDIA shares FALL!', n=7, ds=['z.com'] + ['s%d.com' % i for i in range(6)]), row('https://p.com/1', 'Old story', n=4, ts='20000101000000')]}, open(os.path.join(f, 'politics.json'), 'w', encoding='utf-8'))
os.makedirs(os.path.join(f, 'country')); json.dump({'top': [row('https://fr.fr/1', 'Une seule source', n=1)]}, open(os.path.join(f, 'country', 'FR.json'), 'w', encoding='utf-8'))
ok(g.write_find(f, '20260101000000') == 2, 'search file: one row per headline, two outlets or more from the tiles, every country row, nothing old')
d = json.load(open(os.path.join(f, 'find', 'news.json'), encoding='utf-8'))
rows = [dict(zip(d['row'], r)) for r in d['s']]
ok(rows[0]['u'] == 'https://z.com/9' and rows[0]['n'] == 7 and rows[1]['t'] == 'Une seule source', 'search file: the most carried copy of a headline is kept, the most carried first')
ok(rows[0]['nl'] == 7 and rows[1]['nl'] == 1, 'search file: separate links beside the outlets (1 for one outlet)')
ok(os.path.isdir(os.path.join(f, 'find')) and 'find.json' not in os.listdir(f), 'search file: in its own folder, never taken for a tile')
# kind and owner of each outlet (world-view docs/WHO-CARRIED.md, row 79)
kf = os.path.join(tempfile.mkdtemp(), 'kinds.tsv')
open(kf, 'w', encoding='utf-8').write('# site\tkind\towner\titem\tday\nlemonde.fr\tpaper\tGroupe Le Monde\tQ12461\t2026-11-22\nbbc.co.uk\ttv\t\tQ9531\t2026-11-22\nunknown.org\t\t\t\t2026-11-22\n')
g.KINDS_FILE, g._kinds = kf, None
r = {'u': 'https://lemonde.fr/1', 'd': 'lemonde.fr', 't': 'T', 'n': 3, 'ds': ['lemonde.fr', 'www.bbc.co.uk', 'x.com'], 'us': ['https://lemonde.fr/1', 'https://bbc.co.uk/2', 'https://x.com/3']}
g.finish([r])
ok(r['dk'] == ['paper', 'tv', ''] and r['do'] == ['Groupe Le Monde', '', ''], 'kind and owner in step with names; www. does not matter; unknown is empty')
one = {'u': 'https://lemonde.fr/1', 'd': 'lemonde.fr', 't': 'T', 'dk': ['paper'], 'do': ['Groupe Le Monde']}
g.finish([one])
ok('dk' not in one and 'do' not in one, 'a row one outlet carried has no kind lists')
nob = {'u': 'https://x.com/1', 'd': 'x.com', 't': 'T', 'n': 2, 'ds': ['x.com', 'unknown.org'], 'us': ['https://x.com/1', 'https://unknown.org/1'], 'dk': ['tv', '']}
g.finish([nob])
ok('dk' not in nob and 'do' not in nob, 'no kind known: both lists left off, an old one removed')
own = {'u': 'https://bbc.co.uk/1', 'd': 'bbc.co.uk', 't': 'T', 'n': 2, 'ds': ['bbc.co.uk', 'x.com'], 'us': ['https://bbc.co.uk/1', 'https://x.com/1']}
g.finish([own])
ok(own['dk'] == ['tv', ''] and 'do' not in own, 'a kind without an owner: dk only')
g.KINDS_FILE, g._kinds = None, None
# separate links (world-view docs/WHO-CARRIED.md, row 79, module 2)
ok(g.link_path('https://www.a.com/News/National/24745123.story/') == '/news/national/24745123.story' and g.link_path('https://a.com/') == '' and g.link_path('https://a.com/news') == '', 'a link path: no site, no trailing slash, lower case; a section page is none')
ok(g.link_path('https://a.com/story.php?id=991') == '/story.php?id=991', 'the query is part of the path')
chain = {'u': 'https://a.co.uk/news/national/24745123.x/', 'd': 'a.co.uk', 't': 'T', 'ts': '20991231000000'}
for i in range(9):
    g.carry(chain, {'u': 'https://c%d.co.uk/news/national/24745123.x/' % i, 'd': 'c%d.co.uk' % i})
g.carry(chain, {'u': 'https://own.com/a-story-of-its-own', 'd': 'own.com'})
g.carry(chain, {'u': 'https://home.com/', 'd': 'home.com'})
ok(chain['n'] == 12 and g.separate(chain) == 3, 'one article on 10 sites is one link: 12 outlets, 3 separate links (a home page counts as its site)')
big = {'u': 'https://a.com/one/article/1', 'd': 'a.com', 't': 'T', 'ts': '20991231000000'}
for i in range(1, g.OUTLETS):
    g.carry(big, {'u': 'https://x%d.com/one/article/1' % i, 'd': 'x%d.com' % i})
for i in range(30):
    g.carry(big, {'u': 'https://y%d.com/one/article/1' % i, 'd': 'y%d.com' % i})
ok(big['n'] == 70 and g.separate(big) == 1 and 'px' not in big, 'past the list, a copy of a listed article adds no link')
for i in range(5):
    g.carry(big, {'u': 'https://z%d.com/own-story-%d' % (i, i), 'd': 'z%d.com' % i})
g.carry(big, {'u': 'https://z9.com/own-story-0', 'd': 'z9.com'})
ok(big['n'] == 76 and g.separate(big) == 6 and len(big['px']) == 5, 'past the list, new links are counted once each')
g.finish([big])
ok(big['nl'] == 6 and len(big['px']) == 5, 'finish writes nl and keeps px')
solo = {'u': 'https://a.com/x/y/z/1', 'd': 'a.com', 't': 'T', 'nl': 4, 'px': ['ab']}
g.finish([solo])
ok('nl' not in solo and 'px' not in solo and g.separate(solo) == 1, 'a story one outlet carried has no nl and counts 1')
ok(g.most_carried({'n': 155, 'ts': '1', 'ds': ['a', 'b'], 'us': ['https://a/same/path/1', 'https://b/same/path/1']}) < g.most_carried({'n': 3, 'ts': '0', 'ds': ['a', 'b', 'c'], 'us': ['https://a/p/one-1', 'https://b/p/two-2', 'https://c/p/three-3']}), 'three separate links outrank one article on 155 sites')
print('all good')
# the pin by evidence (2026-11-23, world-view docs/CORE-PASS.md): a city is the pin only when the text supports it
LOC = lambda typ, name, cc, lat, lng, fid, off: f'{typ}#{name}#{cc}#{cc}00##{lat}#{lng}#{fid}#{off}'
hamlet = ';'.join([LOC(1, 'Brazil', 'BR', -10, -55, 'BR', 40), LOC(4, 'Tres Lagoas, Para, Brazil', 'BR', -1.23, -47.65, '-123', 900)])
p = g.best_location(hamlet, 'Adolescente morre após ser atingida por moto aquática')
ok(p['type'] == '1' and p['name'] == 'Brazil' and 'pm' not in p, 'a town mentioned once, late, not in the headline, not one of our cities: the country is the pin')
named = g.best_location(hamlet, 'Três Lagoas: adolescente morre após acidente')
ok(named['type'] == '4' and named.get('ph') == 1 and named.get('pm') == 1, 'the headline names it (accents aside): the town is the pin, marked named')
twice = ';'.join([LOC(1, 'Japan', 'JA', 36, 138, 'JA', 10), LOC(4, 'Kitakata, Fukushima, Japan', 'JA', 37.65, 139.87, '-555', 120), LOC(4, 'Kitakata, Fukushima, Japan', 'JA', 37.65, 139.87, '-555', 800)])
ok(g.best_location(twice, '押田岳が事務所の先輩にキス').get('pm') == 2, 'mentioned twice, the first time early: kept, with its mentions')
kana = twice.replace('Kitakata', 'Kanagawa')
ok(g.best_location(kana, '押田岳が事務所の先輩にキス')['type'] == '1', 'since 2026-12-21 GDELT\'s "Kanagawa" in Fukushima is the prefecture read as a town: Japan is the pin')
known = LOC(4, 'Yokohama, Kanagawa, Japan', 'JA', 35.44, 139.64, '-1', 2000)
ok(g.best_location(known, 'x')['name'].startswith('Yokohama'), 'one of our cities, mentioned once and late: kept (GDELT JA is ISO JP)')
first = ';'.join([LOC(4, 'Berkeley County, South Carolina, United States', 'US', 33.2, -80.0, '-9', 50), LOC(4, 'Charleston, South Carolina, United States', 'US', 32.78, -79.93, '-8', 400)])
ok(g.best_location(first, 'Home Depot plans new Charleston area store')['name'].startswith('Charleston'), 'the city in the headline beats the first city named')
ok(g.best_location(LOC(1, 'France', 'FR', 46, 2, 'FR', 10), 'x')['type'] == '1', 'a story with only a country keeps the country')
state = ';'.join([LOC(5, 'Gauteng, South Africa', 'SF', -26, 28, 'G', 30), LOC(4, 'Mogale, Gauteng, South Africa', 'SF', -26.1, 27.8, '-77', 1500)])
ok(g.best_location(state, 'Mogale City rivals agree on one thing')['name'].startswith('Mogale'), 'a weak town named in the headline is kept')
ok(g.best_location(state, 'Rivals agree on one thing')['type'] == '5', 'with no country named, the state is the pin')
# Namesakes (2026-11-24, world-view docs/CORE-PASS.md module 2's finding): "one of our cities" means within 100 km of it.
sbc = ';'.join([LOC(1, 'Brazil', 'BR', -10, -55, 'BR', 5), LOC(4, 'Sao Bernardo, Para, Brazil', 'BR', -1.05, -47.2, '-100', 30)])
p = g.best_location(sbc, 'Previsão do tempo hoje para São Bernardo do Campo (SP): sol com muitas nuvens')
ok(p['name'] == 'São Bernardo do Campo' and abs(p['lat'] + 23.694) < 0.01 and p.get('ph') == 1 and p['cc'] == 'BR', 'the headline names São Bernardo do Campo; GDELT\'s "Sao Bernardo" in Pará is corrected to our city')
coast = LOC(4, 'Santarem, Para, Brazil', 'BR', -0.95, -46.983, '-101', 40)
p = g.best_location(coast, 'Incêndio em Santarém atinge barcos')
ok(p['name'] == 'Santarém' and abs(p['lat'] + 2.43) < 0.05, 'a coastal "Santarem" 900 km from ours: ours is the pin')
p = g.best_location(coast, 'Barcos pegam fogo no porto')
ok(p['type'] == '1' or p['name'] != 'Santarém', 'the same namesake with no name in the headline is not one of our cities: no pin there')
pdx = LOC(4, 'Portland, Oregon, United States', 'US', 45.52, -122.68, '-1', 40)
p = g.best_location(pdx, 'Portland council votes on the budget')
ok(p['name'].startswith('Portland') and abs(p['lat'] - 45.52) < 0.01, 'GDELT\'s Portland is near ours: kept as GDELT placed it')
ohio = LOC(4, 'Springfield, Ohio, United States', 'US', 39.92, -83.81, '-3', 40)
p = g.best_location(ohio, 'Springfield mayor resigns')
ok(p['name'].startswith('Springfield') and abs(p['lat'] - 39.92) < 0.01, 'two of ours are called Springfield: GDELT\'s Ohio one stays, nothing is invented')
ldn = LOC(4, 'London, London, City of, United Kingdom', 'UK', 51.5, -0.12, '-2', 100)
p = g.best_location(ldn, 'UK inflation reading surprises the markets')
ok(p['name'].startswith('London'), 'a word that is also a city ("reading") never becomes a pin on its own')
print('namesakes good')

# A city abroad needs a second witness (world-view docs/TRUE-USE.md, 2026-12-09). The rows are GDELT's own, read
# 2026-12-09: a town's paper in New York on Lisbon in Portugal, a first name on Alexandria in Egypt.
lis = ';'.join([LOC(4, 'Lisbon, Lisboa, Portugal', 'PO', 38.717, -9.133, '-2167973', 6), LOC(4, 'Lisbon, Lisboa, Portugal', 'PO', 38.717, -9.133, '-2167973', 79)])
head = 'Lisbon Church to Offer "Blue Christmas" Service'
p = g.best_location(lis, head)
ok(p['name'].startswith('Lisbon') and p.get('ph') == 1, 'with no outlet country known the old rule stands: the city the headline names')
ok(g.best_location(lis, head, 'PO')['name'].startswith('Lisbon'), 'an outlet at home needs no witness: Lisbon stays')
ok(g.best_location(lis, head, 'US') is None, 'a paper in the United States, a text that names nothing else in Portugal: no place, the story is not kept')
told = lis + ';' + LOC(1, 'Portugal', 'PO', 39.5, -8, 'PO', 300)
p = g.best_location(told, 'Lisbon funicular crash: what we know', 'UK')
ok(p['name'].startswith('Lisbon') and p.get('ph') == 1, 'the text names Portugal too: a paper abroad keeps Lisbon')
near = lis + ';' + LOC(4, 'Sintra, Lisboa, Portugal', 'PO', 38.8, -9.38, '-2174', 400)
ok(g.best_location(near, 'Lisbon funicular crash: what we know', 'UK')['name'].startswith('Lisbon'), 'another place in Portugal is a witness as well')
aoc = ';'.join([LOC(2, 'New Yorker, United States', 'US', 42.15, -74.94, 'NY', 854), LOC(4, 'Alexandria, Al Iskandariyah, Egypt', 'EG', 31.2, 29.92, '-290263', 20), LOC(2, 'New York, United States', 'US', 42.15, -74.94, 'NY', 52), LOC(2, 'New York, United States', 'US', 42.15, -74.94, 'NY', 1251), LOC(2, 'Vermont, United States', 'US', 44.04, -72.7, 'VT', 436)])
p = g.best_location(aoc, 'Alexandria Ocasio-Cortez says she will run for Senate in 2028 to replace Schumer', 'US')
ok(p['cc'] == 'US' and p['type'] == '2' and 'ph' not in p, 'a first name is not Alexandria in Egypt: the story sits on New York, which the text names')
p = g.best_location(aoc, 'Alexandria Ocasio-Cortez to run for US Senate in 2028', 'EI')
ok(p['cc'] == 'US', 'the same from a paper in Ireland: still not Egypt')
west = ';'.join([LOC(2, 'Maine, United States', 'US', 45.2, -69.2, 'ME', 46), LOC(4, 'Paris, France (General), France', 'FR', 48.87, 2.33, '-1456928', 10), LOC(4, 'Paris, France (General), France', 'FR', 48.87, 2.33, '-1456928', 199), LOC(3, 'West Paris, Maine, United States', 'US', 44.32, -70.57, '577893', 10), LOC(3, 'West Paris, Maine, United States', 'US', 44.32, -70.57, '577893', 199)])
p = g.best_location(west, 'West Paris Water District ordered to replace aging water storage reservoir', 'US')
ok(p['name'].startswith('West Paris') and p['cc'] == 'US', 'West Paris in Maine, not Paris in France')
weak = ';'.join([LOC(1, 'Germany', 'GM', 51, 9, 'GM', 30), LOC(4, 'London, London, City of, United Kingdom', 'UK', 51.5, -0.12, '-2', 2000)])
p = g.best_location(weak, 'A far-right party will lead a German state', 'AS')
ok(p['type'] == '1' and p['cc'] == 'GM', 'a weak city abroad with no witness is not what a story falls back on either')
print('second witness good')

# A region is not a town of its name (2026-12-21, world-view docs/TRUE-PLACE.md): GDELT read the Peruvian region
# La Libertad as a town of that name beside Lima; Guangdong as a town in Jilin. The rows are GDELT's own, read that day.
ok(g.region_namesake('La Libertad, Lima, Peru', 'PE', -11.966, -77.054), 'La Libertad beside Lima is the region read as a town')
ok(g.region_namesake('Guangdong, Jilin, China', 'CN', 43.9, 125.3), 'Guangdong in Jilin is the province read as a town')
ok(not g.region_namesake('Trujillo, La Libertad, Peru', 'PE', -8.116, -79.03), 'a town not named after a region is not judged')
ok(not g.region_namesake('Pernambuco, Estado De Pernambuco, Brazil', 'BR', -8.38, -37.86), 'a town in the region it is named after is not judged')
ok(not g.region_namesake('Ladakh, Jammu And Kashmir, India', 'IN', 34.17, 77.58), 'a region drawn after GDELT\'s map (Ladakh, 2019): the town is among Ladakh\'s towns, not judged')
ok(not g.region_namesake('Homa Bay, Nyanza, Kenya', 'KE', -0.53, 34.45), 'a region name we cannot read (Nyanza) is not judged')
ok(not g.region_namesake('Aqaba, Al Aqabah, Jordan', 'JO', 29.53, 35.0), 'a region spelled two ways is not judged')
ok(not g.region_namesake('La Libertad, Peru', 'PE', -11.966, -77.054), 'with no region of its own in the name: not judged')
lib = ';'.join([LOC(4, 'La Libertad, Lima, Peru', 'PE', -11.966, -77.054, '-3695781', 20), LOC(4, 'La Libertad, Lima, Peru', 'PE', -11.966, -77.054, '-3695781', 200), LOC(1, 'Peru', 'PE', -10, -76, 'PE', 400)])
p = g.best_location(lib, 'Keiko Fujimori supervisó acciones contra el dengue en La Libertad', 'PE')
ok(p['type'] == '1' and p['name'] == 'Peru', 'a story about the region La Libertad sits on Peru, not beside Lima')
ok(g.best_location(LOC(4, 'La Libertad, Lima, Peru', 'PE', -11.966, -77.054, '-3695781', 20), 'Chavimochic III: tras diez años, reanudarán obras', 'PE') is None, 'with nothing else named it has no place and is not kept')
tru = lib + ';' + LOC(4, 'Trujillo, La Libertad, Peru', 'PE', -8.116, -79.03, '-3691175', 300)
ok(g.best_location(tru, 'Obras en La Libertad', 'PE')['name'].startswith('Trujillo'), 'a town the text names in the region stands in for it')
lima = LOC(4, 'Lima, Lima, Peru', 'PE', -12.043, -77.028, '-3936456', 20)
ok(g.best_location(lima, 'Lima: obras en el centro', 'PE')['name'].startswith('Lima'), 'Lima itself, one of our cities, stays')
d = tempfile.mkdtemp()
row = lambda pl, la, lo, t: {'u': 'https://x.pe/' + t, 'd': 'x.pe', 't': t, 'la': la, 'lo': lo, 'pl': pl, 'cc': 'PE', 'ct': '4', 'ts': '20991231000000', 'lg': 'spa', 'im': '', 'tn': 0}
json.dump({'tile': '-20_-80', 's': [row('La Libertad, Lima, Peru', -11.966, -77.054, 'a'), row('Lima, Lima, Peru', -12.043, -77.028, 'b'), dict(row('Peru', -10, -76, 'c'), ct='1')]}, open(os.path.join(d, '-20_-80.json'), 'w', encoding='utf-8'))
st = {'done': []}
g.regions_once(d, st)
kept = [s['t'] for s in json.load(open(os.path.join(d, '-20_-80.json'), encoding='utf-8'))['s']]
ok(kept == ['b', 'c'] and st.get('regions_judged'), 'once: a kept row on a region read as a town is dropped, the rest stay, state remembers')
print('regions good')
# A US town is in the state the story says (2026-12-31): the Rose Parade stood on Pasadena in Texas in 60 papers.
CA2 = '2#California, United States#US#USCA##36.17#-119.746#CA#3585;2#California, United States#US#USCA##36.17#-119.746#CA#4038'
PTX = lambda *offs: ';'.join('3#Pasadena, Texas, United States#US#USTX#TX201#29.6911#-95.2091#1343631#%d' % o for o in offs)
TX1 = '2#Texas, United States#US#USTX##31.106#-97.6475#TX#485'
ROSE = CA2 + ';' + PTX(261, 1530, 1677, 1935) + ';' + TX1  # as GDELT read variety.com and the AP's story
r = g.best_location(ROSE, "Powerful storm forces unprecedented postponement of California's Rose Parade", 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States' and abs(r['lat'] - 34.148) < 0.01 and r['type'] == '3', "California's Rose Parade is in Pasadena, California: " + r['name'])
r = g.best_location(ROSE, "Pasadena's Rose Parade postponed as storm batters California", 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States' and r.get('ph') == 1, 'and our Pasadena, in Texas, does not take it back when the headline names the town')
r = g.best_location(ROSE, 'Rose Parade postponed in Pasadena as storm batters California', 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States', 'nor when the headline says "in Pasadena"')
LATE = PTX(10, 200, 400, 600, 800, 1000, 1200, 1400) + ';3#Los Angeles, California, United States#US#USCA#CA037#34.05#-118.24#1662328#50;3#Los Angeles, California, United States#US#USCA#CA037#34.05#-118.24#1662328#900;3#Los Angeles, California, United States#US#USCA#CA037#34.05#-118.24#1662328#1500;' + TX1 + ';3#City Of Pasadena, California, United States#US#USCA#CA037#34.1598#-118.139#2411379#2225'
r = g.best_location(LATE, 'Rose Parade postponed until Saturday', 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States', 'with no state in the headline the text says it: California and its places four times, Texas once: ' + r['name'])
r = g.best_location(ROSE + ';4#Winnipeg, Manitoba, Canada#CA#CA03##49.88#-97.17#-575268#2500;4#Winnipeg, Manitoba, Canada#CA#CA03##49.88#-97.17#-575268#2600;1#Canada#CA#CA##60#-96#CA#2700', "Powerful storm forces unprecedented postponement of California's Rose Parade – Winnipeg Free Press", 'CA', 'eng')
ok(r['name'] == 'Pasadena, California, United States', 'the town the state placed weighs as one of ours: the paper\'s own city in its name does not take the story: ' + r['name'])
r = g.best_location('2#New York, United States#US#USNY##42.1#-74.9#NY#900;' + CA2 + ';2#California, United States#US#USCA##36.17#-119.746#CA#2000;' + PTX(1200) + ';' + TX1, 'Rose Parade is postponed as storms pound California', 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States', 'named once and late it is still the pin, not the first state the text lists: ' + r['name'])
r = g.best_location(PTX(10, 200, 400, 600) + ';' + CA2 + ';' + TX1, "New Year's Day Rose Parade postponed for first time in history", 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States', 'California twice against Texas once, the town four times: the text says it without the headline: ' + r['name'])
r = g.best_location(PTX(10, 200, 400, 600) + ';2#California, United States#US#USCA##36.17#-119.746#CA#3585;' + TX1, "New Year's Day Rose Parade postponed for first time in history", 'US', 'eng')
ok(r['name'].startswith('Pasadena, Texas'), 'once against once is not enough: left as GDELT read it')
r = g.best_location(PTX(10, 200, 400, 600, 800, 1000, 1200, 1400) + ';3#City Of Pasadena, Texas, United States#US#USTX#TX201#29.69#-95.2#2411380#2225;3#Los Angeles, California, United States#US#USCA#CA037#34.05#-118.24#1662328#50;2#California, United States#US#USCA##36.17#-119.746#CA#3585;' + TX1, 'Rose Parade Postponed Due To Severe Weather | News Talk 1090 WKBZ-AM', 'US', 'eng')
ok(r['name'] == 'Pasadena, California, United States', '"City Of Pasadena, Texas" is the same reading, not a second witness for Texas: ' + r['name'])
GA = ';'.join(['2#Georgia, United States#US#USGA##32.9#-83.6#GA#%d' % o for o in (100, 300, 500, 700)] + ['3#Valdosta, Georgia, United States#US#USGA#GA185#30.83#-83.28#356555#%d' % o for o in (200, 900)] + ['3#Rome, Georgia, United States#US#USGA#GA115#34.26#-85.16#356504#400', '3#Gainesville, Florida, United States#US#USFL#FL001#29.6516#-82.3248#282874#1200', '2#Florida, United States#US#USFL##27.8#-81.7#FL#1250', '1#American#US#US##39.8#-98.5#US#50', '1#American#US#US##39.8#-98.5#US#600', '1#American#US#US##39.8#-98.5#US#800'])
r = g.best_location(GA, "Shorter's Conrad Hussey Named AFCA Second-Team All-American", 'US', 'eng')
ok(not r['name'].startswith('Gainesville'), 'a Gainesville named once in a story full of Georgia is not sent to Georgia by the text alone: ' + r['name'])
FIRE = PTX(10, 300, 900) + ';3#Houston, Texas, United States#US#USTX#TX201#29.76#-95.36#1380948#60;3#Houston, Texas, United States#US#USTX#TX201#29.76#-95.36#1380948#700;' + TX1 + ';2#California, United States#US#USCA##36.17#-119.746#CA#1200'
r = g.best_location(FIRE, 'Refinery fire in Pasadena forces thousands indoors', 'US', 'eng')
ok(r['name'].startswith('Pasadena, Texas'), "Pasadena's own refinery fire stays in Texas")
r = g.best_location(FIRE, 'California company blamed for Pasadena refinery fire', 'US', 'eng')
ok(r['name'].startswith('Pasadena, Texas'), 'and when the headline names California in passing: Houston and Texas outnumber it in the text')
GLEN = ';'.join(['3#Glendale, Arizona, United States#US#USAZ#AZ013#33.5387#-112.186#5797#%d' % o for o in (20, 400, 800)] + ['3#Phoenix, Arizona, United States#US#USAZ#AZ013#33.45#-112.07#44784#100', '3#Phoenix, Arizona, United States#US#USAZ#AZ013#33.45#-112.07#44784#600', '2#Arizona, United States#US#USAZ##33.7#-111.4#AZ#300', '2#California, United States#US#USCA##36.17#-119.746#CA#150'])
r = g.best_location(GLEN, 'California man dies in Glendale crash', 'US', 'eng')
ok(r['name'].startswith('Glendale, Arizona'), 'a California man who dies in Glendale, Arizona dies there: Phoenix and Arizona stand by it')
KC = ';'.join(['3#Kansas City, Kansas, United States#US#USKS#KS209#39.114#-94.627#478635#%d' % o for o in (20, 400)] + ['2#Missouri, United States#US#USMO##38.4#-92.5#MO#100', '2#Florida, United States#US#USFL##27.8#-81.7#FL#200'])
r = g.best_location(KC, "Missouri man's death during Florida vacation ruled a homicide", 'US', 'eng')
ok(r['name'].startswith('Kansas City, Kansas'), 'a headline with two states says neither')
DC = ';'.join(['3#Washington, District of Columbia, United States#US#USDC#DC001#38.895#-77.036#531871#%d' % o for o in (20, 400, 800)] + ['2#Utah, United States#US#USUT##39.3#-111.6#UT#%d' % o for o in (50, 150, 250, 350, 450)])
r = g.best_location(DC, 'Utah beats Washington 110-100 behind Markkanen', 'US', 'eng')
ok(r['name'].startswith('Washington, District'), 'the capital never moves: a Washington is in Utah too')
CLE = ';'.join(['3#Cleveland, Ohio, United States#US#USOH#OH035#41.4995#-81.6954#1066654#%d' % o for o in (20, 400, 800)] + ['2#Tennessee, United States#US#USTN##35.7#-86.6#TN#%d' % o for o in (50, 150, 250, 350, 450)])
r = g.best_location(CLE, 'Tennessee Titans beat Cleveland Browns on a late field goal', 'US', 'eng')
ok(r['name'].startswith('Cleveland, Ohio'), 'the Titans play Cleveland in Ohio: a namesake an eighth its size is not it')
r = g.best_location(CLE, 'Tennessee man arrested in Cleveland after chase', 'US', 'eng')
ok(r['name'].startswith('Cleveland, Ohio'), 'and so a Tennessee town of that name stays where GDELT read it (not judged)')
PCA = ';'.join('3#Pasadena, California, United States#US#USCA#CA037#34.1478#-118.1445#1664888#%d' % o for o in (20, 400))
r = g.best_location(PCA, 'Pasadena cancels its parade for the first time', 'US', 'eng')
ok(r['name'].startswith('Pasadena, California') and abs(r['lat'] - 34.148) < 0.01, 'GDELT read Pasadena, California: our Pasadena, in Texas, is not it misread')
r = g.best_location(PCA, 'Parade cancelled in Pasadena for the first time', 'US', 'eng')
ok(r['name'].startswith('Pasadena, California'), 'nor does "in Pasadena" send it to Texas')
ok(g.best_location('', 'Parade cancelled in Pasadena for the first time', 'US', 'eng') is None, 'with no place from GDELT "in Pasadena" does not say which: no place')
CTN = ';'.join('3#Cleveland, Tennessee, United States#US#USTN#TN011#35.1595#-84.8766#1280705#%d' % o for o in (20, 400))
r = g.best_location(CTN, 'Man shot in Cleveland overnight, police say', 'US', 'eng')
ok(r['name'].startswith('Cleveland, Tennessee'), 'GDELT read Cleveland, Tennessee: "in Cleveland" does not send it to Ohio')
r = g.best_location('', 'Man shot in Cleveland overnight, police say', 'US', 'eng')
ok(r and r['name'] == 'Cleveland', 'with no place from GDELT "in Cleveland" is still Ohio\'s: eight times the size')
MN = '3#Olmsted County, Minnesota, United States#US#USMN#MN109#44.0#-92.4#659500#100;2#Minnesota, United States#US#USMN##45.7#-93.9#MN#200;2#Minnesota, United States#US#USMN##45.7#-93.9#MN#300'
r = g.best_location(MN, 'Three Fires Set Early Wednesday In Rochester, Suspect Arrested', 'US', 'eng')
ok(r['name'] == 'Rochester, Minnesota, United States' and abs(r['lat'] - 44.02) < 0.1 and r.get('ph') == 1, '"In Rochester" with a text that names Minnesota alone is Rochester, Minnesota, not ours in New York: ' + r['name'])
r = g.best_location('2#Virginia, United States#US#USVA##37.7#-78.2#VA#100', 'PHOTOS: Demonstrators in Richmond protest the attack', 'US', 'eng')
ok(r['name'] == 'Richmond, Virginia, United States' and abs(r['lat'] - 37.55) < 0.05, 'and "in Richmond" with Virginia is ours, by its state: ' + r['name'])
r = g.best_location('2#Virginia, United States#US#USVA##37.7#-78.2#VA#100;2#California, United States#US#USCA##36.17#-119.746#CA#300', 'PHOTOS: Demonstrators in Richmond protest the attack', 'US', 'eng')
ok(r['type'] == '2', 'with Virginia and California both named nobody says which Richmond: the story sits on a state: ' + r['name'])
r = g.best_location('1#United States#US#US##39.8#-98.5#US#100', 'Capitol Police arrest suspect in Jackson shooting death', 'US', 'eng')
ok(r['type'] == '1', '"in Jackson" with no state named is Mississippi\'s or Tennessee\'s: the story sits on the country: ' + r['name'])
CENT = ';'.join(['3#Centerville, Idaho, United States#US#USID#ID015#43.9127#-115.892#396264#%d' % o for o in (640, 726, 1595)] + ['2#Idaho, United States#US#USID##44.2#-114.5#ID#828', '2#Idaho, United States#US#USID##44.2#-114.5#ID#1649', '3#Salt Lake City, Utah, United States#US#USUT#UT035#40.76#-111.89#1454997#450'] + ['2#Utah, United States#US#USUT##40.1#-111.8#UT#%d' % o for o in (4, 562, 594, 680)])
r = g.best_location(CENT, 'Search Ongoing For Missing Utah Man: Car Located Near Trailhead', 'US', 'eng')
ok(not r['name'].startswith('Centerville, Utah'), 'a Utah man says where he is from; GDELT chose the hamlet in Idaho and the text names Idaho besides: not moved: ' + r['name'])
ok(g.headline_state('Search Ongoing For Missing Utah Man') is None and g.headline_state("Guardrail spears car, injuring Massachusetts driver's leg") is None, 'a man or a driver from a state does not say where')
ok(g.headline_state("California's Rose Parade postponed") == 'CA', "California's is California")
ok(g.headline_state('Storm batters Southern California | The Texas Tribune') == 'CA', 'the paper\'s own name after the bar is not read')
ok(g.headline_state('Chiefs win in Kansas City', 'kansas city') is None, 'Kansas City does not say Kansas')
ok(g.headline_state('West Virginia governor signs bill') == 'WV', 'West Virginia is not Virginia')
ok(g.headline_state('Arkansas floods worsen') == 'AR' and g.headline_state('Kansas floods worsen') == 'KS', 'Arkansas is not Kansas')
ok(g.headline_state('New York Times names Rochester restaurant') is None and g.headline_state('Tennessee Titans sign kicker') is None, 'a paper or a team says no state')
ok(g.headline_state('New York braces for snow') == 'NY', 'New York alone does')
ok(g.headline_state('Washington sends aid to Aurora') is None, 'Washington is the capital more often: not read as the state')
ok(g.headline_state('Texas and Oklahoma brace for ice') is None, 'two states: neither')
ok(g.headline_state('Storm batters the coast') is None, 'none named')
print('states good')
