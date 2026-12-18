"""Dati d'esempio nelle lingue del programma (prova del pacchetto e foto della scheda): persone, aziende e indirizzi
inventati, nessun numero di telefono."""

# clienti: nome, cognome, email, indirizzo, cap, città, provincia
# articoli: codice, descrizione, listino, rivenditore, giacenza
_CODICI = (("RUB-001", 89.0, 62.0, 14), ("RUB-002", 64.0, 44.8, 8), ("PIA-010", 320.0, 224.0, 3),
           ("BOX-120", 540.0, 378.0, 2), ("SAN-100", 210.0, 147.0, 5), ("SAN-101", 160.0, 112.0, 5),
           ("CAS-400", 135.0, 94.5, 0), ("PIA-020", 32.0, 22.4, 120), ("COL-005", 18.0, 12.6, 40),
           ("MAN-001", 35.0, 35.0, 0))

DATI = {
    "it": {
        "attivita": ("Idraulica Esempio di Paolo Neri", "Via Garibaldi 1", "80100", "Napoli", "NA",
                     "info@idraulicaesempio.it", "IT60X0542811101000000123456",
                     "Preventivo valido 30 giorni. Prezzi IVA esclusa."),
        "clienti": [
            ("Mario", "Rossi", "mario.rossi@esempio.it", "Via Roma 12", "80100", "Napoli", "NA"),
            ("Laura", "Bianchi", "laura@esempio.it", "Corso Italia 5", "00100", "Roma", "RM"),
            ("Edilizia Verde srl", "", "info@ediliziaverde.it", "Via dei Mille 40", "80121", "Napoli", "NA"),
            ("Giuseppe", "Esposito", "", "Via Toledo 200", "80134", "Napoli", "NA"),
            ("Anna", "Romano", "anna.romano@esempio.it", "Piazza Garibaldi 3", "20100", "Milano", "MI"),
            ("Bar Centrale", "", "barcentrale@esempio.it", "Via Chiaia 18", "80132", "Napoli", "NA")],
        "articoli": ["Rubinetto miscelatore cucina cromato", "Rubinetto lavabo monocomando",
                     "Piatto doccia 80x120 ardesia bianco", "Box doccia cristallo 6 mm 120 cm",
                     "Vaso sospeso con sedile rallentato", "Bidet sospeso", "Cassetta di scarico incasso",
                     "Piastrella gres 60x60 grigio (mq)", "Colla per piastrelle C2TE 25 kg", "Manodopera posa (ora)"],
        "note": "Consegna entro 15 giorni lavorativi.",
        "campi": (("Marca", "Aquaria"), ("Modello", "Serie 500"), ("Colore", "cromo"))},
    "en": {
        "attivita": ("Harper Plumbing & Bathrooms", "12 Mill Lane", "LS1 4AB", "Leeds", "",
                     "info@harperplumbing.example", "GB33BUKB20201555555555",
                     "Quote valid for 30 days. Prices exclude VAT."),
        "clienti": [
            ("Emily", "Carter", "emily.carter@mail.example", "8 Station Road", "LS6 2AB", "Leeds", ""),
            ("James", "Walker", "james@mail.example", "21 Park Avenue", "YO10 3CD", "York", ""),
            ("Greenfield Builders Ltd", "", "office@greenfield.example", "40 Canal Street", "LS10 1EF", "Leeds", ""),
            ("Oliver", "Hughes", "", "3 Chapel Hill", "HG1 4GH", "Harrogate", ""),
            ("Sophie", "Turner", "sophie.turner@mail.example", "15 Queen Street", "M2 5JK", "Manchester", ""),
            ("Corner Café", "", "hello@cornercafe.example", "18 Market Place", "LS1 6LM", "Leeds", "")],
        "articoli": ["Kitchen mixer tap, chrome", "Single-lever basin tap", "Shower tray 80x120 white slate",
                     "Shower enclosure 6 mm glass 120 cm", "Wall-hung toilet with soft-close seat",
                     "Wall-hung bidet", "Concealed cistern", "Porcelain tile 60x60 grey (sq m)",
                     "Tile adhesive C2TE 25 kg", "Fitting labour (hour)"],
        "note": "Delivery within 15 working days.",
        "campi": (("Brand", "Aquaria"), ("Model", "Series 500"), ("Colour", "chrome"))},
    "fr": {
        "attivita": ("Plomberie Morel", "12 rue des Lilas", "69003", "Lyon", "", "contact@plomberie-morel.example",
                     "FR1420041010050500013M02606", "Devis valable 30 jours. Prix hors TVA."),
        "clienti": [
            ("Claire", "Dubois", "claire.dubois@mail.example", "8 avenue de la Gare", "69006", "Lyon", ""),
            ("Julien", "Moreau", "julien@mail.example", "21 rue Victor Hugo", "38000", "Grenoble", ""),
            ("Bâtiment Vert SARL", "", "contact@batimentvert.example", "40 quai du Port", "69007", "Lyon", ""),
            ("Antoine", "Girard", "", "3 place de l'Église", "69100", "Villeurbanne", ""),
            ("Sophie", "Lambert", "sophie.lambert@mail.example", "15 rue de la Paix", "75002", "Paris", ""),
            ("Café du Centre", "", "bonjour@cafeducentre.example", "18 place du Marché", "69001", "Lyon", "")],
        "articoli": ["Mitigeur de cuisine chromé", "Mitigeur de lavabo", "Receveur de douche 80x120 ardoise blanc",
                     "Paroi de douche verre 6 mm 120 cm", "WC suspendu, abattant à frein de chute",
                     "Bidet suspendu", "Réservoir encastré", "Carrelage grès 60x60 gris (m²)",
                     "Colle à carrelage C2TE 25 kg", "Main-d'œuvre pose (heure)"],
        "note": "Livraison sous 15 jours ouvrés.",
        "campi": (("Marque", "Aquaria"), ("Modèle", "Série 500"), ("Couleur", "chrome"))},
    "es": {
        "attivita": ("Fontanería Ortega", "Calle Mayor 12", "46001", "Valencia", "", "info@fontaneriaortega.example",
                     "ES9121000418450200051332", "Presupuesto válido 30 días. Precios sin IVA."),
        "clienti": [
            ("Lucía", "Navarro", "lucia.navarro@mail.example", "Calle de la Paz 8", "46003", "Valencia", ""),
            ("Carlos", "Molina", "carlos@mail.example", "Avenida del Puerto 21", "46021", "Valencia", ""),
            ("Construcciones Verde S. L.", "", "info@construccionesverde.example", "Calle Colón 40", "46004",
             "Valencia", ""),
            ("Javier", "Serrano", "", "Plaza de la Iglesia 3", "46100", "Burjassot", ""),
            ("Elena", "Castro", "elena.castro@mail.example", "Calle de Alcalá 15", "28014", "Madrid", ""),
            ("Cafetería Central", "", "hola@cafeteriacentral.example", "Plaza del Mercado 18", "46001", "Valencia",
             "")],
        "articoli": ["Grifo monomando de cocina cromado", "Grifo monomando de lavabo",
                     "Plato de ducha 80x120 pizarra blanco", "Mampara de cristal 6 mm 120 cm",
                     "Inodoro suspendido con tapa amortiguada", "Bidé suspendido", "Cisterna empotrada",
                     "Baldosa porcelánica 60x60 gris (m²)", "Adhesivo para baldosas C2TE 25 kg",
                     "Mano de obra de instalación (hora)"],
        "note": "Entrega en 15 días laborables.",
        "campi": (("Marca", "Aquaria"), ("Modelo", "Serie 500"), ("Color", "cromo"))},
    "ru": {
        "attivita": ("Сантехника «Родник»", "ул. Садовая, 12", "190000", "Санкт-Петербург", "",
                     "info@rodnik.example", "", "Смета действительна 30 дней. Цены без НДС."),
        "clienti": [
            ("Анна", "Соколова", "anna.sokolova@mail.example", "ул. Лесная, 8", "190005", "Санкт-Петербург", ""),
            ("Дмитрий", "Орлов", "dmitry@mail.example", "пр. Мира, 21", "129090", "Москва", ""),
            ("ООО «Зелёный дом»", "", "office@zdom.example", "наб. Канала, 40", "190068", "Санкт-Петербург", ""),
            ("Сергей", "Волков", "", "ул. Полевая, 3", "188640", "Всеволожск", ""),
            ("Мария", "Лебедева", "maria.lebedeva@mail.example", "ул. Центральная, 15", "125009", "Москва", ""),
            ("Кафе «Уголок»", "", "hello@ugolok.example", "Рыночная пл., 18", "190031", "Санкт-Петербург", "")],
        "articoli": ["Смеситель для кухни, хром", "Смеситель для раковины", "Поддон душевой 80x120 белый",
                     "Душевая кабина, стекло 6 мм", "Унитаз подвесной с микролифтом", "Биде подвесное",
                     "Бачок скрытого монтажа", "Керамогранит 60x60 серый (м²)", "Клей для плитки C2TE 25 кг",
                     "Монтажные работы (час)"],
        "note": "Доставка в течение 15 рабочих дней.",
        "campi": (("Марка", "Aquaria"), ("Модель", "Серия 500"), ("Цвет", "хром"))},
    "zh": {
        "attivita": ("清泉卫浴安装", "花园路 12 号", "200001", "上海", "", "info@qingquan.example", "",
                     "报价单 30 天内有效。价格不含税。"),
        "clienti": [
            ("", "王丽", "wangli@mail.example", "中山路 8 号", "200002", "上海", ""),
            ("", "陈伟", "chenwei@mail.example", "人民路 21 号", "310001", "杭州", ""),
            ("绿原建筑有限公司", "", "office@lvyuan.example", "滨河路 40 号", "200010", "上海", ""),
            ("", "刘洋", "", "教堂街 3 号", "215000", "苏州", ""),
            ("", "张敏", "zhangmin@mail.example", "和平路 15 号", "100006", "北京", ""),
            ("街角咖啡馆", "", "hello@jiejiao.example", "市场路 18 号", "200003", "上海", "")],
        "articoli": ["厨房冷热水龙头（镀铬）", "单把面盆龙头", "石纹淋浴底盘 80x120 白色", "淋浴房 6 毫米玻璃 120 厘米",
                     "壁挂马桶（缓降盖板）", "壁挂净身盆", "隐藏式水箱", "瓷砖 60x60 灰色（平方米）",
                     "瓷砖胶 C2TE 25 公斤", "安装人工（小时）"],
        "note": "15 个工作日内交货。",
        "campi": (("品牌", "Aquaria"), ("型号", "500 系列"), ("颜色", "镀铬"))},
}


def articoli(lingua):
    """(codice, descrizione, listino, rivenditore, giacenza)"""
    return [(c, d, l, r, g) for (c, l, r, g), d in zip(_CODICI, DATI[lingua]["articoli"])]
