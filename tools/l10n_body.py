# -*- coding: utf-8 -*-
"""Russian / Persian localisation of product detail bodies (v12).

Why this module exists
----------------------
The detail pages of the extended catalogue (1491 SKUs) were rendered from the
*crawled* English payload only:

    prod["prose"]   -> list of ("p" | "h" | "li", english text)
    prod["tables"]  -> list of [[header cells], [row label, value, ...], ...]

`build_products.build_detail`, `build_jmsd.jbuild_detail` and
`build_v8.build_detail` fed those two structures straight into
`BP.prose_html()` / `BP.tables_html()` for **every** language, so the Russian
and Persian pages carried an English body.  That is a hard problem for
regional indexing and for GEO answer engines.

This module replaces the crawled prose with *generated* localised prose and
localises the crawled spec tables:

  * prose  -> built from per-category parameterised templates + the facts that
              were extracted from the crawled payload (model, form factor, CPU,
              memory, drive bays, GPU, ports, PSU, warranty, ...).  Nothing is
              machine translated at runtime and no page is hard coded.
  * tables -> the parameter names are translated through a glossary, the values
              are kept when they are language neutral (model names, standards,
              units) and translated through a phrase glossary otherwise.

Every Russian and Persian string of the site body lives in this file, so the
terminology can be revised in one place.

Public API
----------
    localized_body(lang, prod)  -> {"prose": [...], "tables": [...], "facts": {...}}
    translate_label(lang, text)  -> str | None
    translate_value(lang, text)  -> str | None
    spec_units_note(lang)        -> str
"""

import re

import site_content as C
import catalog_facts as CF

LANGS = ("ru", "fa")


# =====================================================================
# 1. Terminology
# =====================================================================
# 1a. Tokens that must never be translated: standards, form factors, model
#     families, vendor names, units.  They are recognised by "the original
#     token contained an upper case letter", the lists below only add the
#     lower case variants.
TECH_TOKENS = {
    "nvme", "sas", "sata", "ssd", "hdd", "raid", "pcie", "pci", "usb", "vga",
    "hdmi", "dp", "displayport", "sfp", "sfp+", "sfp28", "qsfp", "qsfp+",
    "qsfp28", "qsfp-dd", "osfp", "rj45", "rj11", "lc", "sc", "mp", "mpo",
    "mtp", "dac", "aoc", "sr", "lr", "er", "dr", "fr", "lr4", "sr4", "fr4",
    "ecc", "rdimm", "lrdimm", "udimm", "dimm", "tdp", "psu", "vrm", "bmc",
    "ipmi", "ac", "dc", "vac", "hvdc", "c", "w", "v", "a", "mm", "cm", "m",
    "tb", "gb", "mb", "kb", "mhz", "ghz", "mt/s", "gbps", "gbit/s", "poe",
    "qos", "vlan", "lacp", "bgp", "ospf", "rip", "vpn", "tcp", "udp", "http",
    "https", "snmp", "ldap", "radius", "tacacs", "m.2", "u.2", "u.3", "e1.s",
    "e3.s", "lff", "sff", "cff", "x16", "x8", "x4", "gen", "ghz", "pdu",
    "ip", "dns", "ntp", "sata3", "sata2", "pcie3", "pcie4", "pcie5", "boot",
    "uefi", "bios", "ipmi2", "gpu", "fpga", "asic", "edc", "pcie5",
    "express", "directx", "opengl", "vulkan", "ddr", "ddr2", "ddr3", "ddr4",
    "ddr5", "gdpr", "lga", "socket", "rj11", "usb3", "usb2", "sfp1", "mini",
    "ieee", "ansi", "tia", "cat5", "cat7", "cat8", "om1", "om2", "om3", "om4",
    "om5", "os2", "mpo12", "mpo24", "lc duplex", "sc duplex", "olt", "onu",
    "pon", "gpon", "epon", "xpon", "isdb", "asic", "sata3", "sff-8071",
    "sff-8431", "sff-8472", "qsfp-dd", "osfp2", "lpo", "dsp", "cdr", "fec",
    "rdm", "awg", "dci", "srlg", "pflp", "ber", "dbaud", "dbm", "mw",
}

# 1b. Parameter names (exact phrases, lower case, colon stripped).
#     "ru" uses the noun that a technician expects to see in a spec sheet.
LABEL = {
    "ru": {
        "products status": "Статус товара",
        "type": "Тип",
        "memory": "Оперативная память",
        "processor type": "Тип процессора",
        "private mold": "Собственная разработка",
        "form factor": "Форм-фактор",
        "form factor/height": "Форм-фактор / высота",
        "processor": "Процессор",
        "power supply": "Блок питания",
        "product name": "Наименование товара",
        "processor main frequency": "Тактовая частота процессора",
        "warranty": "Гарантия",
        "warranty(year)": "Гарантия (лет)",
        "place of origin": "Страна происхождения",
        "port": "Порт",
        "brand name": "Бренд",
        "model number": "Номер модели",
        "model": "Модель",
        "cpu": "Процессор",
        "weight": "Вес",
        "drive bays": "Отсеки для дисков",
        "operating system": "Операционная система",
        "hard drive": "Накопитель",
        "package": "Упаковка",
        "item": "Позиция",
        "storage controller": "Контроллер системы хранения",
        "storage controllers": "Контроллеры системы хранения",
        "application": "Область применения",
        "memory type": "Тип памяти",
        "interface type": "Тип интерфейса",
        "size": "Размер",
        "optical drive type": "Тип оптического привода",
        "feature": "Функциональные возможности",
        "dimensions": "Габаритные размеры",
        "ram": "Оперативная память",
        "chipset": "Чипсет",
        "hard drive type": "Тип накопителя",
        "processor manufacture": "Производитель процессора",
        "series": "Серия",
        "graphics card brand": "Бренд видеокарты",
        "graphics card type": "Тип видеокарты",
        "plugs type": "Тип вилки",
        "body material": "Материал корпуса",
        "panel type": "Тип панели",
        "keyboard language": "Раскладка клавиатуры",
        "storage": "Хранилище",
        "raid": "RAID",
        "expansion slots": "Слоты расширения",
        "power supplies": "Блоки питания",
        "item condition": "Состояние товара",
        "raid controller": "Контроллер RAID",
        "embedded management": "Встроенное управление",
        "bezel": "Рамка",
        "processor speed": "Скорость процессора",
        "power": "Мощность",
        "our services": "Наши услуги",
        "support full customization": "Полная кастомизация",
        "remote warranty available": "Удалённая гарантия",
        "provide complete solutions": "Комплексные решения",
        "embedded nic": "Встроенный сетевой адаптер",
        "fans": "Вентиляторы",
        "brand": "Бренд",
        "network controller": "Сетевой контроллер",
        "operating temperature": "Рабочая температура",
        "processors": "Процессоры",
        "raid support": "Поддержка RAID",
        "system management": "Управление системой",
        "memory slots": "Слоты памяти",
        "gpu options": "Опции GPU",
        "video memory type": "Тип видеопамяти",
        "interface": "Интерфейс",
        "cooling options": "Варианты охлаждения",
        "network options": "Сетевые опции",
        "chip process": "Технологический процесс",
        "pcie": "Шина PCIe",
        "ports": "Порты",
        "management": "Управление",
        "power supply type": "Тип блока питания",
        "maximum memory": "Максимальный объём памяти",
        "hdd": "Жёсткий диск",
        "capacity": "Ёмкость",
        "ssd": "Твердотельный накопитель",
        "network": "Сеть",
        "security": "Безопасность",
        "drive supported": "Поддерживаемые накопители",
        "frequency": "Частота",
        "cpu frequency": "Частота процессора",
        "gpu": "GPU",
        "processor number": "Количество процессоров",
        "chassis": "Корпус",
        "processor cache": "Кэш процессора",
        "dimension": "Габаритные размеры",
        "rack size": "Размер стойки",
        "screen size": "Размер экрана",
        "memory capacity": "Объём памяти",
        "hard disk": "Жёсткий диск",
        "virtualization technology support": "Поддержка виртуализации",
        "display ratio": "Соотношение сторон дисплея",
        "power/wattage": "Мощность",
        "heat dissipation": "Теплоотвод",
        "voltage": "Напряжение",
        "processor family": "Семейство процессоров",
        "processor core": "Ядра процессора",
        "display resolution": "Разрешение дисплея",
        "socket type": "Тип сокета",
        "mobility": "Мобильность",
        "video memory capacity": "Объём видеопамяти",
        "thickness": "Толщина",
        "64-bit support": "Поддержка 64-разрядных вычислений",
        "processor brand": "Бренд процессора",
        "l3 cache capacity": "Объём кэша L3",
        "drive bay": "Отсек для диска",
        "os": "Операционная система",
        "wlan": "Беспроводная сеть",
        "controllers": "Контроллеры",
        "internal storage": "Внутреннее хранилище",
        "condition": "Состояние",
        "l2 cache": "Кэш L2",
        "max raw capacity": "Максимальная сырая ёмкость",
        "type of products": "Тип товара",
        "support": "Поддержка",
        "design": "Конструкция",
        "usage": "Область использования",
        "output": "Выход",
        "input": "Вход",
        "speed": "Скорость",
        "distance": "Дальность",
        "length": "Длина",
        "color": "Цвет",
        "material": "Материал",
        "number of ports": "Количество портов",
        "number of ports": "Количество портов",
        "port number": "Количество портов",
        "switching capacity": "Коммутирующая ёмкость",
        "transmission distance": "Дальность передачи",
        "transmission rate": "Скорость передачи",
        "insertion loss": "Вносимые потери",
        "return loss": "Обратные потери",
        "wavelength": "Длина волны",
        "tx power": "Мощность передатчика",
        "rx sensitivity": "Чувствительность приёмника",
        "connector type": "Тип разъёма",
        "fiber type": "Тип оптического волокна",
        "supported protocols": "Поддерживаемые протоколы",
        "certification": "Сертификация",
        "operating humidity": "Рабочая влажность",
        "resolution": "Разрешение",
        "sensor": "Сенсор",
        "lens": "Объектив",
        "night vision": "Ночное видение",
        "channels": "Каналы",
        "recording": "Запись",
        "poe": "Питание по Ethernet",
        "network port": "Сетевой порт",
        "vlan": "VLAN",
        "firewall": "Межсетевой экран",
        "session": "Сессии",
        "throughput": "Пропускная способность",
        "users": "Пользователи",
        "capacity of sessions": "Количество сессий",
        "license": "Лицензия",
        "subscription": "Подписка",
        "drive type": "Тип привода",
        "library": "Библиотека",
        "slots": "Слоты",
        "cartridges": "Кассеты",
        "tape drive": "Ленточный привод",
        "raw capacity": "Сырая ёмкость",
        "usable capacity": "Полезная ёмкость",
        "disk type": "Тип дисков",
        "controller type": "Тип контроллера",
        "file system": "Файловая система",
        "protocol": "Протокол",
        "compatibility": "Совместимость",
        "compatible with": "Совместим с",
        "accessories": "Аксессуары",
        "workstation": "Рабочая станция",
        "tower": "Напольный корпус",
        "rack": "Стойка",
        "all-in-one": "Моноблок",
        "desktop": "Настольный корпус",
        "mini": "Мини-корпус",
        "micro": "Микро-корпус",
        "keyboard": "Клавиатура",
        "mouse": "Мышь",
        "monitor": "Монитор",
        "adapter": "Адаптер",
        "controller card": "Контроллер",
        "backplane": "Задняя панель",
        "fan": "Вентилятор",
        "heatsink": "Радиатор",
        "cable": "Кабель",
        "connector": "Разъём",
        "rail kit": "Комплект направляющих",
        "screw": "Винты",
        "bracket": "Кронштейн",
        "memory module": "Модуль памяти",
        "dimm": "DIMM",
        "ssd module": "Модуль SSD",
        "processor module": "Модуль процессора",
        "cpu kit": "Комплект процессоров",
        "heatsink kit": "Комплект радиаторов",
        "cage": "Корзина для дисков",
        "backplane kit": "Комплект задней панели",
        "lpc": "Модуль LPC",
        "ris": "Модуль Riser",
        "gpu accelerator": "Ускоритель GPU",
        "network card": "Сетевая карта",
        "network interface card": "Сетевая карта",
        "hba card": "HBA-карта",
        "raid card": "RAID-карта",
        "fiber card": "Фибер-карта",
        "wireless card": "Беспроводная карта",
        "frame": "Рама",
        "chassis type": "Тип корпуса",
        "drive type support": "Поддерживаемые типы накопителей",
        "supported os": "Поддерживаемые ОС",
        "cache": "Кэш",
        "battery": "Батарея",
        "battery life": "Время работы от батареи",
        "power consumption": "Энергопотребление",
        "standby time": "Время работы в режиме ожидания",
        "talk time": "Время разговора",
        "waterproof": "Водозащита",
        "night vision distance": "Дальность ночного видения",
        "view angle": "Угол обзора",
        "compression": "Сжатие",
        "bit rate": "Битрейт",
        "frame rate": "Частота кадров",
        "storage type": "Тип накопителя",
        "poe budget": "Бюджет PoE",
        "switching": "Коммутация",
        "stack": "Стек",
        "cluster": "Кластер",
        "redundancy": "Резервирование",
        "hot swap": "Горячая замена",
        "full duplex": "Дуплекс",
        "auto negotiation": "Автосогласование",
        "fanless": "Безвентиляторный",
        "rack mount": "Монтаж в стойку",
        "desktop type": "Тип корпуса",
        "poe port": "Порт PoE",
        "uplink": "Аплинк",
        "downlink": "Даунлинк",
        "antenna": "Антенна",
        "frequency range": "Диапазон частот",
        "signal": "Сигнал",
        "camera type": "Тип камеры",
        "night vision type": "Тип ночного видения",
        "storage capacity": "Ёмкость накопителя",
        "kit": "Комплект",
        "lens size": "Размер объектива",
        "mount type": "Тип крепления",
        "mount": "Крепление",
        "power adapter": "Блок питания",
        "warranty period": "Срок гарантии",
        "delivery time": "Срок поставки",
        "payment terms": "Условия оплаты",
        "supply ability": "Объём поставок",
        "minimum order quantity": "Минимальный объём заказа",
        "place of origin": "Страна происхождения",
        "products": "Товары",
        "material of product": "Материал изделия",
        "style": "Стиль",
        "feature": "Особенности",
        "main material": "Основной материал",
        "shape": "Форма",
        "usage scenario": "Сценарий применения",
        "warranty service": "Гарантийное обслуживание",
        "function": "Функция",
        "voltage rating": "Номинальное напряжение",
        "current rating": "Номинальный ток",
        "battery life": "Ресурс аккумулятора",
        "overload protection": "Защита от перегрузки",
        "short circuit protection": "Защита от короткого замыкания",
        "oem": "OEM",
        "odm": "ODM",
        "customization": "Кастомизация",
        "services": "Услуги",
        "warranty terms": "Условия гарантии",
        "delivery": "Поставка",
        "lead time": "Срок изготовления",
        "packing": "Упаковка",
        "shipping": "Отгрузка",
        "payment": "Оплата",
        "sample": "Образец",
        "moq": "Минимальный заказ",
        "certified": "Сертифицирован",
        "in stock": "В наличии",
        "hot sale": "Хит продаж",
        "new product": "Новая позиция",
        "our service": "Наш сервис",
        "one year warranty": "Гарантия 1 год",
        "three years warranty": "Гарантия 3 года",
        "free shipping": "Бесплатная доставка",
        "fast delivery": "Быстрая отгрузка",
        "best price": "Лучшая цена",
        "high quality": "Высокое качество",
        "sample order": "Пробный заказ",
        "professional": "Профессиональное",
        "manufacturer": "Производитель",
        "supplier": "Поставщик",
        "distributor": "Дистрибьютор",
        "wholesale": "Опт",
    },
    "fa": {
        "products status": "وضعیت کالا",
        "type": "نوع",
        "memory": "حافظه",
        "processor type": "نوع پردازنده",
        "private mold": "طراحی اختصاصی",
        "form factor": "فرم‌فاکتور",
        "form factor/height": "فرم‌فاکتور / ارتفاع",
        "processor": "پردازنده",
        "power supply": "منبع تغذیه",
        "product name": "نام محصول",
        "processor main frequency": "فرکانس اصلی پردازنده",
        "warranty": "گارانتی",
        "warranty(year)": "گارانتی (سال)",
        "place of origin": "کشور سازنده",
        "port": "پورت",
        "brand name": "برند",
        "model number": "شماره مدل",
        "model": "مدل",
        "cpu": "پردازنده",
        "weight": "وزن",
        "drive bays": "جایگاه درایو",
        "operating system": "سیستم‌عامل",
        "hard drive": "درایو",
        "package": "بسته‌بندی",
        "item": "مورد",
        "storage controller": "کنترلر ذخیره‌سازی",
        "storage controllers": "کنترلرهای ذخیره‌سازی",
        "application": "کاربرد",
        "memory type": "نوع حافظه",
        "interface type": "نوع رابط",
        "size": "اندازه",
        "optical drive type": "نوع درایو نوری",
        "feature": "ویژگی‌ها",
        "dimensions": "ابعاد",
        "ram": "حافظه",
        "chipset": "چیپ‌ست",
        "hard drive type": "نوع درایو",
        "processor manufacture": "سازنده پردازنده",
        "series": "سری",
        "graphics card brand": "برند کارت گرافیک",
        "graphics card type": "نوع کارت گرافیک",
        "plugs type": "نوع پلاگ",
        "body material": "جنس بدنه",
        "panel type": "نوع پنل",
        "keyboard language": "زبان صفحه‌کلید",
        "storage": "ذخیره‌سازی",
        "raid": "RAID",
        "expansion slots": "اسلات‌های توسعه",
        "power supplies": "منابع تغذیه",
        "item condition": "وضعیت کالا",
        "raid controller": "کنترلر RAID",
        "embedded management": "مدیریت یکپارچه",
        "bezel": "قاب",
        "processor speed": "سرعت پردازنده",
        "power": "توان",
        "our services": "خدمات ما",
        "support full customization": "سفارشی‌سازی کامل",
        "remote warranty available": "گارانتی از راه دور",
        "provide complete solutions": "راه‌حل‌های کامل",
        "embedded nic": "کارت شبکه یکپارچه",
        "fans": "فن‌ها",
        "brand": "برند",
        "network controller": "کنترلر شبکه",
        "operating temperature": "دمای کاری",
        "processors": "پردازنده‌ها",
        "raid support": "پشتیبانی از RAID",
        "system management": "مدیریت سیستم",
        "memory slots": "اسلات‌های حافظه",
        "gpu options": "گزینه‌های GPU",
        "video memory type": "نوع حافظه گرافیکی",
        "interface": "رابط",
        "cooling options": "گزینه‌های خنک‌کاری",
        "network options": "گزینه‌های شبکه",
        "chip process": "فرایند ساخت",
        "pcie": "باس PCIe",
        "ports": "پورت‌ها",
        "management": "مدیریت",
        "power supply type": "نوع منبع تغذیه",
        "maximum memory": "حداکثر حافظه",
        "hdd": "هارد دیسک",
        "capacity": "ظرفیت",
        "ssd": "SSD",
        "network": "شبکه",
        "security": "امنیت",
        "drive supported": "درایوهای پشتیبانی‌شده",
        "frequency": "فرکانس",
        "cpu frequency": "فرکانس پردازنده",
        "gpu": "GPU",
        "processor number": "تعداد پردازنده",
        "chassis": "شاسی",
        "processor cache": "کش پردازنده",
        "dimension": "ابعاد",
        "rack size": " اندازه رک",
        "screen size": "اندازه نمایشگر",
        "memory capacity": "ظرفیت حافظه",
        "hard disk": "هارد دیسک",
        "virtualization technology support": "پشتیبانی از مجازی‌سازی",
        "display ratio": "نسبت تصویر",
        "power/wattage": "توان",
        "heat dissipation": "دفع حرارت",
        "voltage": "ولتاژ",
        "processor family": "خانواده پردازنده",
        "processor core": "هسته پردازنده",
        "display resolution": "رزولوشن نمایشگر",
        "socket type": "نوع سوکت",
        "mobility": "قابلیت جابه‌جایی",
        "video memory capacity": "ظرفیت حافظه گرافیکی",
        "thickness": "ضخامت",
        "64-bit support": "پشتیبانی ۶۴ بیتی",
        "processor brand": "برند پردازنده",
        "l3 cache capacity": "ظرفیت کش L3",
        "drive bay": "جایگاه درایو",
        "os": "سیستم‌عامل",
        "wlan": "WLAN",
        "controllers": "کنترلرها",
        "internal storage": "ذخیره‌سازی داخلی",
        "condition": "وضعیت",
        "l2 cache": "کش L2",
        "max raw capacity": "حداکثر ظرفیت خام",
        "type of products": "نوع کالا",
        "support": "پشتیبانی",
        "design": "طراحی",
        "usage": "کاربرد",
        "output": "خروجی",
        "input": "ورودی",
        "speed": "سرعت",
        "distance": "برد",
        "length": "طول",
        "color": "رنگ",
        "material": "متریال",
        "number of ports": "تعداد پورت",
        "port number": "تعداد پورت",
        "switching capacity": "ظرفیت سوییچینگ",
        "transmission distance": "برد انتقال",
        "transmission rate": "نرخ انتقال",
        "insertion loss": "افت دامنه",
        "return loss": "افت بازتاب",
        "wavelength": "طول موج",
        "tx power": "توان فرستنده",
        "rx sensitivity": "حساسیت گیرنده",
        "connector type": "نوع کانکتور",
        "fiber type": "نوع فیبر نوری",
        "supported protocols": "پروتکل‌های پشتیبانی‌شده",
        "certification": "گواهی‌نامه",
        "operating humidity": "رطوبت کاری",
        "resolution": "رزولوشن",
        "sensor": "سنسور",
        "lens": "لنز",
        "night vision": "دید در شب",
        "channels": "کانال",
        "recording": "ضبط",
        "poe": "تغذیه روی Ethernet",
        "network port": "پورت شبکه",
        "vlan": "VLAN",
        "firewall": "فایروال",
        "session": "نشست",
        "throughput": "توان عبوری",
        "users": "کاربر",
        "capacity of sessions": "تعداد نشست",
        "license": "مجوز",
        "subscription": "اشتراک",
        "drive type": "نوع درایو",
        "library": "کتابخانه",
        "slots": "اسلات",
        "cartridges": "نوار مغناطیسی",
        "tape drive": "درایو نوار مغناطیسی",
        "raw capacity": "ظرفیت خام",
        "usable capacity": "ظرفیت قابل استفاده",
        "disk type": "نوع دیسک",
        "controller type": "نوع کنترلر",
        "file system": "فایل‌سیستم",
        "protocol": "پروتکل",
        "compatibility": "سازگاری",
        "compatible with": "سازگار با",
        "accessories": "لوازم جانبی",
        "workstation": "ایستگاه کاری",
        "tower": "کیس ایستاده",
        "rack": "رک",
        "all-in-one": "آل‌این‌وان",
        "desktop": "کیس رومیزی",
        "mini": "کیس مینی",
        "micro": "کیس میکرو",
        "keyboard": "صفحه‌کلید",
        "mouse": "ماوس",
        "monitor": "مانیتور",
        "adapter": "آداپتور",
        "controller card": "کارت کنترلر",
        "backplane": "بک‌پلن",
        "fan": "فن",
        "heatsink": "هیت‌سینک",
        "cable": "کابل",
        "connector": "کانکتور",
        "rail kit": "کیت ریل",
        "screw": "پیچ",
        "bracket": "براکت",
        "memory module": "ماژول حافظه",
        "dimm": "DIMM",
        "ssd module": "ماژول SSD",
        "processor module": "ماژول پردازنده",
        "cpu kit": "کیت پردازنده",
        "heatsink kit": "کیت هیت‌سینک",
        "cage": "کیج درایو",
        "backplane kit": "کیت بک‌پلن",
        "lpc": "ماژول LPC",
        "ris": "ماژول Riser",
        "gpu accelerator": "شتاب‌دهنده GPU",
        "network card": "کارت شبکه",
        "network interface card": "کارت شبکه",
        "hba card": "کارت HBA",
        "raid card": "کارت RAID",
        "fiber card": "کارت فیبر",
        "wireless card": "کارت بی‌سیم",
        "frame": "فریم",
        "chassis type": "نوع شاسی",
        "drive type support": "نوع درایوهای پشتیبانی‌شده",
        "supported os": "سیستم‌عامل‌های پشتیبانی‌شده",
        "cache": "کش",
        "battery": "باتری",
        "battery life": "عمر باتری",
        "power consumption": "مصرف برق",
        "standby time": "زمان آماده‌به‌کار",
        "talk time": "زمان مکالمه",
        "waterproof": "مقاوم در برابر آب",
        "night vision distance": "برد دید در شب",
        "view angle": "زاویه دید",
        "compression": "فشرده‌سازی",
        "bit rate": "نرخ بیت",
        "frame rate": "نرخ فریم",
        "storage type": "نوع ذخیره‌سازی",
        "poe budget": "بودجه PoE",
        "switching": "سوییچینگ",
        "stack": "استک",
        "cluster": "کلاستر",
        "redundancy": "افزونگی",
        "hot swap": "تعویض گرم",
        "full duplex": "دوطرفه کامل",
        "auto negotiation": "مذاکره خودکار",
        "fanless": "بدون فن",
        "rack mount": "نصب در رک",
        "desktop type": "نوع کیس",
        "poe port": "پورت PoE",
        "uplink": "آپ‌لینک",
        "downlink": "داون‌لینک",
        "antenna": "آنتن",
        "frequency range": "بازه فرکانسی",
        "signal": "سیگنال",
        "camera type": "نوع دوربین",
        "night vision type": "نوع دید در شب",
        "storage capacity": "ظرفیت ذخیره‌سازی",
        "kit": "کیت",
        "lens size": "اندازه لنز",
        "mount type": "نوع نصب",
        "mount": "پایه",
        "power adapter": "آداپتور تغذیه",
        "warranty period": "مدت گارانتی",
        "delivery time": "زمان تحویل",
        "payment terms": "شرایط پرداخت",
        "supply ability": "توان تأمین",
        "minimum order quantity": "حداقل مقدار سفارش",
        "products": "کالاها",
        "material of product": "متریال محصول",
        "style": "سبک",
        "main material": "متریال اصلی",
        "shape": "شکل",
        "usage scenario": "سناریوی کاربرد",
        "warranty service": "خدمات گارانتی",
        "function": "کارکرد",
        "voltage rating": "ولتاژ نامی",
        "current rating": "جریان نامی",
        "overload protection": "حفاظت در برابر اضافه‌بار",
        "short circuit protection": "حفاظت در برابر اتصال کوتاه",
        "oem": "OEM",
        "odm": "ODM",
        "customization": "سفارشی‌سازی",
        "services": "خدمات",
        "warranty terms": "شرایط گارانتی",
        "delivery": "تحویل",
        "lead time": "زمان ساخت",
        "packing": "بسته‌بندی",
        "shipping": "ارسال",
        "payment": "پرداخت",
        "sample": "نمونه",
        "moq": "حداقل سفارش",
        "certified": "گواهی‌شده",
        "in stock": "موجود",
        "hot sale": "پرفروش",
        "new product": "محصول جدید",
        "our service": "خدمات ما",
        "one year warranty": "گارانتی یک‌ساله",
        "three years warranty": "گارانتی سه‌ساله",
        "free shipping": "ارسال رایگان",
        "fast delivery": "تحویل سریع",
        "best price": "بهترین قیمت",
        "high quality": "کیفیت بالا",
        "sample order": "سفارش نمونه",
        "professional": "حرفه‌ای",
        "manufacturer": "تولیدکننده",
        "supplier": "تأمین‌کننده",
        "distributor": "توزیع‌کننده",
        "wholesale": "عمده",
    },
}

# 1c. Head nouns — used to compose a label that is not in LABEL.
#     "ru" is the nominative noun used as a table parameter name.
HEAD = {
    "brand": ("Бренд", "برند"),
    "type": ("Тип", "نوع"),
    "model": ("Модель", "مدل"),
    "name": ("Название", "نام"),
    "number": ("Номер", "شماره"),
    "material": ("Материал", "متریال"),
    "language": ("Язык", "زبان"),
    "system": ("Система", "سیستم"),
    "size": ("Размер", "اندازه"),
    "capacity": ("Ёмкость", "ظرفیت"),
    "weight": ("Вес", "وزن"),
    "dimensions": ("Габаритные размеры", "ابعاد"),
    "dimension": ("Габаритные размеры", "ابعاد"),
    "color": ("Цвет", "رنگ"),
    "power": ("Мощность", "توان"),
    "warranty": ("Гарантия", "گارانتی"),
    "origin": ("Страна происхождения", "کشور سازنده"),
    "application": ("Область применения", "کاربرد"),
    "condition": ("Состояние", "وضعیت"),
    "package": ("Упаковка", "بسته‌بندی"),
    "series": ("Серия", "سری"),
    "feature": ("Функциональные возможности", "ویژگی‌ها"),
    "features": ("Функциональные возможности", "ویژگی‌ها"),
    "interface": ("Интерфейс", "رابط"),
    "port": ("Порт", "پورت"),
    "ports": ("Порты", "پورت‌ها"),
    "slot": ("Слот", "اسلات"),
    "slots": ("Слоты", "اسلات‌ها"),
    "support": ("Поддержка", "پشتیبانی"),
    "controller": ("Контроллер", "کنترلر"),
    "controllers": ("Контроллеры", "کنترلرها"),
    "drive": ("Накопитель", "درایو"),
    "drives": ("Накопители", "درایوها"),
    "disk": ("Диск", "دیسک"),
    "memory": ("Память", "حافظه"),
    "processor": ("Процессор", "پردازنده"),
    "processors": ("Процессоры", "پردازنده‌ها"),
    "cpu": ("Процессор", "پردازنده"),
    "frequency": ("Частота", "فرکانس"),
    "speed": ("Скорость", "سرعت"),
    "temperature": ("Температура", "دما"),
    "voltage": ("Напряжение", "ولتاژ"),
    "current": ("Ток", "جریان"),
    "chassis": ("Корпус", "شاسی"),
    "screen": ("Экран", "صفحه‌نمایش"),
    "resolution": ("Разрешение", "رزولوشن"),
    "camera": ("Камера", "دوربین"),
    "lens": ("Объектив", "لنز"),
    "module": ("Модуль", "ماژول"),
    "transceiver": ("Трансивер", "ترانسیور"),
    "connector": ("Разъём", "کانکتور"),
    "wavelength": ("Длина волны", "طول موج"),
    "distance": ("Дальность", "برد"),
    "cable": ("Кабель", "کابل"),
    "switch": ("Коммутатор", "سوییچ"),
    "management": ("Управление", "مدیریت"),
    "software": ("Программное обеспечение", "نرم‌افزار"),
    "operating system": ("Операционная система", "سیستم‌عامل"),
    "cooling": ("Охлаждение", "خنک‌کاری"),
    "storage": ("Хранилище", "ذخیره‌سازی"),
    "array": ("Массив", "آرایه"),
    "expansion": ("Расширение", "توسعه"),
    "security": ("Безопасность", "امنیت"),
    "options": ("Опции", "گزینه‌ها"),
    "option": ("Опция", "گزینه"),
    "standard": ("Стандарт", "استاندارد"),
    "protocol": ("Протокол", "پروتکل"),
    "license": ("Лицензия", "مجوز"),
    "service": ("Сервисное обслуживание", "خدمات"),
    "delivery time": ("Срок поставки", "زمان تحویل"),
    "payment terms": ("Условия оплаты", "شرایط پرداخت"),
    "supply ability": ("Объём поставок", "توان تأمین"),
    "minimum order quantity": ("Минимальный объём заказа", "حداقل مقدار سفارش"),
    "product name": ("Наименование товара", "نام محصول"),
    "products status": ("Статус товара", "وضعیت کالا"),
    "private mold": ("Собственная разработка", "طراحی اختصاصی"),
    "form factor": ("Форм-фактор", "فرم‌فاکتور"),
    "processor type": ("Тип процессора", "نوع پردازنده"),
    "processor main frequency": ("Тактовая частота процессора", "فرکانس اصلی پردازنده"),
    "processor manufacture": ("Производитель процессора", "سازنده پردازنده"),
    "processor brand": ("Бренд процессора", "برند پردازنده"),
    "processor family": ("Семейство процессоров", "خانواده پردازنده"),
    "processor core": ("Ядра процессора", "هسته پردازنده"),
    "processor cache": ("Кэш процессора", "کش پردازنده"),
    "processor speed": ("Скорость процессора", "سرعت پردازنده"),
    "processor number": ("Количество процессоров", "تعداد پردازنده"),
    "cpu frequency": ("Частота процессора", "فرکانس پردازنده"),
    "memory type": ("Тип памяти", "نوع حافظه"),
    "memory slots": ("Слоты памяти", "اسلات‌های حافظه"),
    "memory capacity": ("Объём памяти", "ظرفیت حافظه"),
    "maximum memory": ("Максимальный объём памяти", "حداکثر حافظه"),
    "hard drive": ("Накопитель", "درایو"),
    "hard drive type": ("Тип накопителя", "نوع درایو"),
    "hard disk": ("Жёсткий диск", "هارد دیسک"),
    "drive bays": ("Отсеки для дисков", "جایگاه درایو"),
    "drive bay": ("Отсек для диска", "جایگاه درایو"),
    "storage controller": ("Контроллер системы хранения", "کنترلر ذخیره‌سازی"),
    "raid controller": ("Контроллер RAID", "کنترلر RAID"),
    "interface type": ("Тип интерфейса", "نوع رابط"),
    "optical drive type": ("Тип оптического привода", "نوع درایو نوری"),
    "graphics card": ("Видеокарта", "کارت گرافیک"),
    "graphics card type": ("Тип видеокарты", "نوع کارت گرافیک"),
    "graphics card brand": ("Бренд видеокарты", "برند کارت گرافیک"),
    "video memory": ("Видеопамять", "حافظه گرافیکی"),
    "video memory type": ("Тип видеопамяти", "نوع حافظه گرافیکی"),
    "video memory capacity": ("Объём видеопамяти", "ظرفیت حافظه گرافیکی"),
    "keyboard language": ("Раскладка клавиатуры", "زبان صفحه‌کلید"),
    "body material": ("Материал корпуса", "جنس بدنه"),
    "panel type": ("Тип панели", "نوع پنل"),
    "plugs type": ("Тип вилки", "نوع پلاگ"),
    "power supply": ("Блок питания", "منبع تغذیه"),
    "power supplies": ("Блоки питания", "منابع تغذیه"),
    "power supply type": ("Тип блока питания", "نوع منبع تغذیه"),
    "expansion slots": ("Слоты расширения", "اسلات‌های توسعه"),
    "embedded management": ("Встроенное управление", "مدیریت یکپارچه"),
    "embedded nic": ("Встроенный сетевой адаптер", "کارت شبکه یکپارچه"),
    "network controller": ("Сетевой контроллер", "کنترلر شبکه"),
    "network options": ("Сетевые опции", "گزینه‌های شبکه"),
    "gpu options": ("Опции GPU", "گزینه‌های GPU"),
    "cooling options": ("Варианты охлаждения", "گزینه‌های خنک‌کاری"),
    "operating temperature": ("Рабочая температура", "دمای کاری"),
    "system management": ("Управление системой", "مدیریت سیستم"),
        "raid support": ("Поддержка RAID", "پشتیبانی از RAID"),
    "virtualization technology support": ("Поддержка виртуализации", "پشتیبانی از مجازی‌سازی"),
    "64-bit support": ("Поддержка 64-разрядных вычислений", "پشتیبانی ۶۴ بیتی"),
    "drive supported": ("Поддерживаемые накопители", "درایوهای پشتیبانی‌شده"),
    "internal storage": ("Внутреннее хранилище", "ذخیره‌سازی داخلی"),
    "screen size": ("Размер экрана", "اندازه نمایشگر"),
    "display resolution": ("Разрешение дисплея", "رزولوشن نمایشگر"),
    "display ratio": ("Соотношение сторон дисплея", "نسبت تصویر"),
    "socket type": ("Тип сокета", "نوع سوکت"),
    "l2 cache": ("Кэш L2", "کش L2"),
    "l3 cache capacity": ("Объём кэша L3", "ظرفیت کش L3"),
    "max raw capacity": ("Максимальная сырая ёмкость", "حداکثر ظرفیت خام"),
    "rack size": ("Размер стойки", "اندازه رک"),
    "switching capacity": ("Коммутирующая ёмкость", "ظرفیت سوییچینگ"),
    "transmission distance": ("Дальность передачи", "برد انتقال"),
    "insertion loss": ("Вносимые потери", "افت دامنه"),
    "return loss": ("Обратные потери", "افت بازتاب"),
    "wavelength": ("Длина волны", "طول موج"),
    "connector type": ("Тип разъёма", "نوع کانکتور"),
    "fiber type": ("Тип оптического волокна", "نوع فیبر نوری"),
    "supported protocols": ("Поддерживаемые протоколы", "پروتکل‌های پشتیبانی‌شده"),
    "certification": ("Сертификация", "گواهی‌نامه"),
    "operating humidity": ("Рабочая влажность", "رطوبت کاری"),
    "night vision": ("Ночное видение", "دید در شب"),
    "channels": ("Каналы", "کانال"),
    "firewall": ("Межсетевой экран", "فایروال"),
    "throughput": ("Пропускная способность", "توان عبوری"),
    "users": ("Пользователи", "کاربر"),
    "license": ("Лицензия", "مجوز"),
    "tape drive": ("Ленточный привод", "درایو نوار مغناطیسی"),
    "library": ("Библиотека", "کتابخانه"),
    "cartridges": ("Кассеты", "نوار مغناطیسی"),
    "file system": ("Файловая система", "فایل‌سیستم"),
    "controller type": ("Тип контроллера", "نوع کنترلر"),
    "compatibility": ("Совместимость", "سازگاری"),
    "monitor": ("Монитор", "مانیتور"),
    "keyboard": ("Клавиатура", "صفحه‌کلید"),
    "mouse": ("Мышь", "ماوس"),
    "adapter": ("Адаптер", "آداپتور"),
    "backplane": ("Задняя панель", "بک‌پلن"),
    "heatsink": ("Радиатор", "هیت‌سینک"),
    "cage": ("Корзина для дисков", "کیج درایو"),
    "rail kit": ("Комплект направляющих", "کیت ریل"),
    "screw": ("Винты", "پیچ"),
    "bracket": ("Кронштейн", "براکت"),
    "memory module": ("Модуль памяти", "ماژول حافظه"),
    "battery": ("Батарея", "باتری"),
    "battery life": ("Ресурс аккумулятора", "عمر باتری"),
    "power consumption": ("Энергопотребление", "مصرف برق"),
    "sensor": ("Сенсор", "سنسور"),
    "lens": ("Объектив", "لنز"),
    "poe": ("Питание по Ethernet", "تغذیه روی Ethernet"),
    "vlan": ("VLAN", "VLAN"),
    "stack": ("Стек", "استک"),
    "cluster": ("Кластер", "کلاستر"),
    "redundancy": ("Резервирование", "افزونگی"),
    "hot swap": ("Горячая замена", "تعویض گرم"),
    "uplink": ("Аплинк", "آپ‌لینک"),
    "antenna": ("Антенна", "آنتن"),
    "frequency range": ("Диапазон частот", "بازه فرکانسی"),
    "camera type": ("Тип камеры", "نوع دوربین"),
    "mount": ("Крепление", "پایه"),
    "view angle": ("Угол обзора", "زاویه دید"),
    "frame rate": ("Частота кадров", "نرخ فریم"),
    "bit rate": ("Битрейт", "نرخ بیت"),
    "kit": ("Комплект", "کیت"),
    "accessories": ("Аксессуары", "لوازم جانبی"),
    "warranty period": ("Срок гарантии", "مدت گارانتی"),
    "delivery time": ("Срок поставки", "زمان تحویل"),
    "payment terms": ("Условия оплаты", "شرایط پرداخت"),
    "supply ability": ("Объём поставок", "توان تأمین"),
    "minimum order quantity": ("Минимальный объём заказа", "حداقل مقدار سفارش"),
    "services": ("Услуги", "خدمات"),
    "manufacturer": ("Производитель", "تولیدکننده"),
    "supplier": ("Поставщик", "تأمین‌کننده"),
    "warranty service": ("Гарантийное обслуживание", "خدمات گارانتی"),
    "material of product": ("Материал изделия", "متریال محصول"),
    "usage scenario": ("Сценарий применения", "سناریوی کاربرد"),
    "waterproof": ("Водозащита", "مقاوم در برابر آب"),
    "night vision distance": ("Дальность ночного видения", "برد دید در شب"),
    "storage capacity": ("Ёмкость накопителя", "ظرفیت ذخیره‌سازی"),
}

# 1d. Modifiers — the qualifier in front of a head noun.
#     "ru" is the genitive form used after the head noun.
MOD = {
    "graphics card": ("видеокарты", "کارت گرافیک"),
    "video memory": ("видеопамяти", "حافظه گرافیکی"),
    "optical drive": ("оптического привода", "درایو نوری"),
    "hard drive": ("накопителя", "درایو"),
    "hard disk": ("жёсткого диска", "هارد دیسک"),
    "power supply": ("блок питания", "منبع تغذیه"),
    "power supplies": ("блоки питания", "منابع تغذیه"),
    "processor": ("процессора", "پردازنده"),
    "processors": ("процессоров", "پردازنده‌ها"),
    "memory": ("памяти", "حافظه"),
    "keyboard": ("клавиатуры", "صفحه‌کلید"),
    "panel": ("панели", "پنل"),
    "body": ("корпуса", "بدنه"),
    "network": ("сети", "شبکه"),
    "system": ("системы", "سیستم"),
    "display": ("дисплея", "نمایشگر"),
    "screen": ("экрана", "صفحه‌نمایش"),
    "chip": ("чипа", "تراشه"),
    "rack": ("стойки", "رک"),
    "storage": ("системы хранения", "ذخیره‌سازی"),
    "server": ("сервера", "سرور"),
    "workstation": ("рабочей станции", "ایستگاه کاری"),
    "camera": ("камеры", "دوربین"),
    "lens": ("объектива", "لنز"),
    "fiber": ("оптического волокна", "فیبر نوری"),
    "cable": ("кабеля", "کابل"),
    "switch": ("коммутатора", "سوییچ"),
    "port": ("порта", "پورت"),
    "slot": ("слота", "اسلات"),
    "raid": ("RAID", "RAID"),
    "gpu": ("GPU", "GPU"),
    "network controller": ("сетевого контроллера", "کنترلر شبکه"),
    "graphics": ("графической подсистемы", "گرافیکی"),
    "processor main": ("основной частоты процессора", "فرکانس اصلی پردازنده"),
    "max raw": ("максимальной сырой ёмкости", "حداکثر ظرفیت خام"),
    "maximum": ("максимального объёма", "حداکثر"),
    "drive": ("накопителя", "درایو"),
    "video": ("видео", "ویدیو"),
    "internal": ("внутреннего", "داخلی"),
    "external": ("внешнего", "خارجی"),
    "operating": ("рабочего", "کاری"),
    "input": ("входного", "ورودی"),
    "output": ("выходного", "خروجی"),
    "full": ("полной", "کامل"),
    "double": ("двойной", "دوگانه"),
    "high": ("высокопроизводительной", "پرسرعت"),
    "wireless": ("беспроводной", "بی‌سیم"),
    "fiber optic": ("оптической", "فیبر نوری"),
    "optical": ("оптической", "نوری"),
    "thermal": ("термальной", "حرارتی"),
    "liquid": ("жидкостной", "مایع"),
    "all flash": ("полностью флеш", "تمام‌فلش"),
    "enterprise": ("корпоративного", "سازمانی"),
    "water cooled": ("жидкостного охлаждения", "خنک‌کاری مایع"),
    "air cooled": ("воздушного охлаждения", "خنک‌کاری هوایی"),
    "direct attached": ("прямого подключения", "اتصال مستقیم"),
    "network attached": ("сетевого доступа", "دسترسی شبکه‌ای"),
    "tower": ("напольного корпуса", "ایستاده"),
    "rack mount": ("стойкового", "رک‌مونت"),
    "sff": ("SFF", "SFF"),
    "lff": ("LFF", "LFF"),
    "cff": ("CFF", "CFF"),
    "u": ("U", "U"),
    "sata": ("SATA", "SATA"),
    "nvme": ("NVMe", "NVMe"),
    "sas": ("SAS", "SAS"),
    "pcie": ("PCIe", "PCIe"),
    "usb": ("USB", "USB"),
    "ethernet": ("Ethernet", "Ethernet"),
    "fibre": ("оптического", "فیبر"),
    "optical module": ("оптического модуля", "ماژول نوری"),
    "transceiver": ("трансивера", "ترانسیور"),
    "passive": ("пассивного", "پسیو"),
    "active": ("активного", "اکتیو"),
    "breakout": ("разветвления", "بریک‌اوت"),
    "high speed": ("высокоскоростного", "پرسرعت"),
    "copper": ("медного", "مسی"),
    "shielded": ("экранированного", "شیلددار"),
    "unshielded": ("неэкранированного", "بدون شیلد"),
    "cat6": ("категории 6", "دسته ۶"),
    "cat6a": ("категории 6A", "دسته 6A"),
    "cat5e": ("категории 5e", "دسته 5e"),
    "fiber patch": ("оптического патч-корда", "پچ‌کورد نوری"),
    "copper patch": ("медного патч-корда", "پچ‌کورد مسی"),
    "patch": ("патч-корда", "پچ‌کورد"),
    "patch panel": ("патч-панели", "پچ‌پنل"),
    "keystone": ("модуля разъёма", "کیستون جک"),
    "managed": ("управляемый", "مدیریت‌شده"),
    "unmanaged": ("неуправляемый", "غیرمدیریتی"),
    "layer 3": ("третьего уровня", "لایه ۳"),
    "layer 2": ("второго уровня", "لایه ۲"),
    "poe": ("PoE", "PoE"),
    "indoor": ("внутреннего", "داخلی"),
    "outdoor": ("наружного", "خارجی"),
    "dome": ("куполообразная", "دام"),
    "bullet": ("цилиндрическая", "بولت"),
    "turret": ("турретная", "تورت"),
    "ptz": ("PTZ", "PTZ"),
    "fixed": ("стационарная", "ثابت"),
    "color": ("цветная", "رنگی"),
    "night": ("ночное", "شب"),
    "ir": ("ИК", "مادون‌قرمز"),
    "thermal imaging": ("тепловизионная", "تصویربرداری حرارتی"),
    "network": ("сетевая", "شبکه‌ای"),
    "digital": ("цифровая", "دیجیتال"),
    "analog": ("аналоговая", "آنالوگ"),
    "wireless": ("беспроводная", "بی‌سیم"),
    "lcd": ("LCD", "LCD"),
    "led": ("LED", "LED"),
    "oled": ("OLED", "OLED"),
    "touch": ("сенсорный", "لمسی"),
    "wide angle": ("широкоугольная", "واید"),
    "telephoto": ("телеобъектив", "تله‌فوتو"),
    "varifocal": ("с переменным фокусным расстоянием", "زوم متغیر"),
    "turret type": ("турретного типа", "تورت"),
    "recording": ("записи", "ضبط"),
    "video": ("видео", "ویدیو"),
    "audio": ("аудио", "صدا"),
    "alarm": ("тревоги", "هشدار"),
    "smart": ("умная", "هوشمند"),
    "hdd": ("жёсткого диска", "هارد دیسک"),
    "ssd": ("твердотельного накопителя", "SSD"),
    "nvme ssd": ("SSD NVMe", "SSD NVMe"),
    "sata ssd": ("SSD SATA", "SSD SATA"),
    "enterprise ssd": ("корпоративного SSD", "سازمانی SSD"),
    "server ssd": ("серверного SSD", "سرور SSD"),
    "backup": ("резервного копирования", "پشتیبان‌گیری"),
    "enterprise hard drive": ("корпоративного жёсткого диска", "هارد دیسک سازمانی"),
    "hot swap drive": ("горячей замены", "تعویض گرم"),
    "liquid cooling": ("жидкостного охлаждения", "خنک‌کاری مایع"),
    "air cooling": ("воздушного охлаждения", "خنک‌کاری هوایی"),
    "dual": ("двойной", "دوگانه"),
    "single": ("одинарный", "تک"),
    "redundant": ("резервированный", "افزونه"),
    "hot swap": ("горячей замены", "تعویض گرم"),
    "rack server": ("стойкового сервера", "سرور رک"),
    "tower server": ("напольного сервера", "سرور ایستاده"),
    "blade server": ("блейд-сервера", "سرور تیغه‌ای"),
    "integrated": ("встроенный", "یکپارچه"),
    "external": ("внешний", "خارجی"),
    "internal": ("внутренний", "داخلی"),
    "genuine": ("оригинальный", "اورجینال"),
    "original": ("оригинальный", "اورجینال"),
    "replacement": ("запасной", "جایگزین"),
    "compatible": ("совместимый", "سازگار"),
    "spare": ("запасной", "یدکی"),
}

# 1e. Whole values that have a standard localised form.
VALUE = {
    "ru": {
        "1u rack server": "Стойковый сервер 1U",
        "2u rack server": "Стойковый сервер 2U",
        "3u rack server": "Стойковый сервер 3U",
        "4u rack server": "Стойковый сервер 4U",
        "rack server": "Стойковый сервер",
        "tower server": "Напольный сервер",
        "rackmount": "Стойковый",
        "rack mount": "Стойковый",
        "1u": "1U",
        "2u": "2U",
        "3u": "3U",
        "4u": "4U",
        "all-in-one pc": "Моноблок",
        "desktop pc": "Настольный ПК",
        "tower pc": "Напольный ПК",
        "graphic card": "Видеокарта",
        "gpu card": "Видеокарта",
        "storage array": "Массив системы хранения",
        "disk array": "Дисковый массив",
        "server chassis": "Корпус сервера",
        "passive": "Пассивный",
        "active": "Активный",
        "single-mode fiber": "Одномодовое волокно",
        "multi-mode fiber": "Многомодовое волокно",
        "lc": "LC",
        "sc": "SC",
        "mp": "MP",
        "om3": "OM3",
        "om4": "OM4",
        "os2": "OS2",
        "smf": "Одномодовое волокно",
        "mmf": "Многомодовое волокно",
        "dac cable": "Кабель DAC",
        "aoc cable": "Кабель AOC",
        "duplex lc": "Duplex LC",
        "sr": "SR",
        "lr": "LR",
        "er": "ER",
        "dr": "DR",
        "fr": "FR",
        "stock": "В наличии",
        "in stock": "В наличии",
        "new": "Новый",
        "new product": "Новый товар",
        "used": "Б/У",
        "refurbished": "Восстановленный",
        "yes": "Да",
        "no": "Нет",
        "none": "Нет",
        "n/a": "—",
        "na": "—",
        "rack": "Стойка",
        "tower": "Напольный корпус",
        "desktop": "Настольный корпус",
        "metal": "Металл",
        "plastic": "Пластик",
        "for business": "Для бизнеса",
        "for home": "Для дома",
        "english": "Английская",
        "chinese": "Китайский",
        "server": "Сервер",
        "camera": "Камера",
        "dedicated card": "Дискретная видеокарта",
        "integrated card": "Встроенная видеокарта",
        "shared card": "Общая видеопамять",
        "china": "Китай",
        "beijing, china": "Пекин, Китай",
        "shanghai, china": "Шанхай, Китай",
        "shenzhen, china": "Шэньчжэнь, Китай",
        "tianjin": "Тяньцзинь",
        "guangdong": "Гуандун",
        "zhejiang": "Чжэцзян",
        "jiangsu": "Цзянсу",
        "shandong": "Шаньдун",
        "beijing": "Пекин",
        "shanghai": "Шанхай",
        "shenzhen": "Шэньчжэнь",
        "china (mainland)": "Китай (материковый)",
        "origina": "Оригинал",
        "original": "Оригинал",
        "brand new": "Новый",
        "value": "Значение",
        "item": "Позиция",
        "gold": "Gold",
        "silver": "Silver",
        "bronze": "Bronze",
        "platinum": "Platinum",
        "titanium": "Titanium",
        "internal": "Внутренний",
        "external": "Внешний",
        "both": "Оба",
        "support": "Поддерживается",
        "yes (support)": "Поддерживается",
        "not support": "Не поддерживается",
        "optional": "Опция",
        "include": "Включено",
        "included": "Включено",
        "exclude": "Не включено",
        "excluded": "Не включено",
        "free": "Бесплатно",
        "sale": "Акция",
        "hot sale": "Хит продаж",
        "bestseller": "Хит продаж",
        "recommend": "Рекомендуем",
        "one year": "1 год",
        "two years": "2 года",
        "three years": "3 года",
        "five years": "5 лет",
        "1 year": "1 год",
        "2 year": "2 года",
        "3 year": "3 года",
        "3 years warranty": "Гарантия 3 года",
        "1 year warranty": "Гарантия 1 год",
        "warranty 1 year": "Гарантия 1 год",
        "warranty 3 years": "Гарантия 3 года",
        "lifetime warranty": "Пожизненная гарантия",
        "unlimited": "Неограниченно",
        "yes/no": "Да/нет",
        "full/half": "Полная/частичная",
        "other": "Прочее",
        "all": "Все",
        "single": "Один",
        "dual": "Двойной",
        "built-in": "Встроенный",
        "integrated": "Встроенный",
        "external device": "Внешнее устройство",
        "ip camera": "IP-камера",
        "network camera": "Сетевая камера",
        "indoor use": "Для помещений",
        "outdoor use": "Для улицы",
        "poe camera": "PoE-камера",
        "nvr": "Видеорегистратор",
        "dvr": "Видеорегистратор",
        "led": "LED",
        "lcd": "LCD",
        "oled": "OLED",
        "hd": "HD",
        "full hd": "Full HD",
        "4k": "4K",
        "8k": "8K",
        "vga": "VGA",
        "hdmi": "HDMI",
        "usb": "USB",
        "sata": "SATA",
        "sas": "SAS",
        "nvme": "NVMe",
        "ssd": "SSD",
        "hdd": "HDD",
        "raid 0": "RAID 0",
        "raid 1": "RAID 1",
        "raid 5": "RAID 5",
        "raid 6": "RAID 6",
        "raid 10": "RAID 10",
        "red": "Красный",
        "black": "Чёрный",
        "white": "Белый",
        "grey": "Серый",
        "gray": "Серый",
        "blue": "Синий",
        "green": "Зелёный",
        "12 months": "12 месяцев",
        "24 months": "24 месяца",
        "36 months": "36 месяцев",
    },
    "fa": {
        "1u rack server": "سرور رک ۱U",
        "2u rack server": "سرور رک ۲U",
        "3u rack server": "سرور رک ۳U",
        "4u rack server": "سرور رک ۴U",
        "rack server": "سرور رک",
        "tower server": "سرور ایستاده",
        "rackmount": "رک‌مونت",
        "rack mount": "رک‌مونت",
        "1u": "۱U",
        "2u": "۲U",
        "3u": "۳U",
        "4u": "۴U",
        "all-in-one pc": "آل‌این‌وان",
        "desktop pc": "کامپیوتر رومیزی",
        "tower pc": "کامپیوتر ایستاده",
        "graphic card": "کارت گرافیک",
        "gpu card": "کارت گرافیک",
        "storage array": "آرایه ذخیره‌سازی",
        "disk array": "آرایه دیسک",
        "server chassis": "شاسی سرور",
        "passive": "پسیو",
        "active": "اکتیو",
        "single-mode fiber": "فیبر تک‌مد",
        "multi-mode fiber": "فیبر چندمد",
        "lc": "LC",
        "sc": "SC",
        "mp": "MP",
        "om3": "OM3",
        "om4": "OM4",
        "os2": "OS2",
        "smf": "فیبر تک‌مد",
        "mmf": "فیبر چندمد",
        "dac cable": "کابل DAC",
        "aoc cable": "کابل AOC",
        "duplex lc": "Duplex LC",
        "sr": "SR",
        "lr": "LR",
        "er": "ER",
        "dr": "DR",
        "fr": "FR",
        "stock": "موجود",
        "in stock": "موجود",
        "new": "جدید",
        "new product": "محصول جدید",
        "used": "کارکرده",
        "refurbished": "بازسازی‌شده",
        "yes": "بله",
        "no": "خیر",
        "none": "ندارد",
        "n/a": "—",
        "na": "—",
        "rack": "رک",
        "tower": "کیس ایستاده",
        "desktop": "کیس رومیزی",
        "metal": "فلزی",
        "plastic": "پلاستیکی",
        "for business": "برای کسب‌وکار",
        "for home": "برای خانه",
        "english": "انگلیسی",
        "chinese": "چینی",
        "server": "سرور",
        "camera": "دوربین",
        "dedicated card": "کارت گرافیک مجزا",
        "integrated card": "کارت گرافیت یکپارچه",
        "shared card": "حافظه گرافیکی اشتراکی",
        "china": "چین",
        "beijing, china": "پکن، چین",
        "shanghai, china": "شانگهای، چین",
        "shenzhen, china": "شن‌جن، چین",
        "tianjin": "تیانجین",
        "guangdong": "گوانگ‌دونگ",
        "zhejiang": " Zhejiang".strip(),
        "jiangsu": "جیانگسو",
        "shandong": "شاندونگ",
        "beijing": "پکن",
        "shanghai": "شانگهای",
        "shenzhen": "شن‌جن",
        "china (mainland)": "چین (سرزمین اصلی)",
        "origina": "اورجینال",
        "original": "اورجینال",
        "brand new": "نو و پلمب‌دار",
        "value": "مقدار",
        "item": "مورد",
        "gold": "Gold",
        "silver": "Silver",
        "bronze": "Bronze",
        "platinum": "Platinum",
        "titanium": "Titanium",
        "internal": "داخلی",
        "external": "خارجی",
        "both": "هر دو",
        "support": "پشتیبانی می‌شود",
        "optional": "اختیاری",
        "include": "شامل می‌شود",
        "included": "شامل می‌شود",
        "exclude": "شامل نمی‌شود",
        "excluded": "شامل نمی‌شود",
        "free": "رایگان",
        "sale": "تخفیف",
        "hot sale": "پرفروش",
        "bestseller": "پرفروش",
        "recommend": "پیشنهاد ما",
        "one year": "۱ سال",
        "two years": "۲ سال",
        "three years": "۳ سال",
        "five years": "۵ سال",
        "1 year": "۱ سال",
        "2 year": "۲ سال",
        "3 year": "۳ سال",
        "3 years warranty": "گارانتی ۳ ساله",
        "1 year warranty": "گارانتی ۱ ساله",
        "warranty 1 year": "گارانتی ۱ ساله",
        "warranty 3 years": "گارانتی ۳ ساله",
        "lifetime warranty": "گارانتی مادام‌العمر",
        "unlimited": "نامحدود",
        "yes/no": "بله/خیر",
        "full/half": "کامل/نیمه",
        "other": "سایر",
        "all": "همه",
        "single": "تک",
        "dual": "دوگانه",
        "built-in": "داخلی",
        "integrated": "یکپارچه",
        "external device": "دستگاه خارجی",
        "ip camera": "دوربین IP",
        "network camera": "دوربین شبکه",
        "indoor use": "داخلی",
        "outdoor use": "بیرونی",
        "poe camera": "دوربین PoE",
        "nvr": "دوربین ضبط دیجیتال",
        "dvr": "دوربین ضبط دیجیتال",
        "led": "LED",
        "lcd": "LCD",
        "oled": "OLED",
        "hd": "HD",
        "full hd": "Full HD",
        "4k": "4K",
        "8k": "8K",
        "vga": "VGA",
        "hdmi": "HDMI",
        "usb": "USB",
        "sata": "SATA",
        "sas": "SAS",
        "nvme": "NVMe",
        "ssd": "SSD",
        "hdd": "HDD",
        "raid 0": "RAID 0",
        "raid 1": "RAID 1",
        "raid 5": "RAID 5",
        "raid 6": "RAID 6",
        "raid 10": "RAID 10",
        "red": "قرمز",
        "black": "مشکی",
        "white": "سفید",
        "grey": "خاکستری",
        "gray": "خاکستری",
        "blue": "آبی",
        "green": "سبز",
        "12 months": "۱۲ ماه",
        "24 months": "۲۴ ماه",
        "36 months": "۳۶ ماه",
    },
}

# 1f. Token level translation — used to localise long technical values.
#     Keys are lower case English tokens, values are (ru, fa).
TOKEN = {
    "up": ("до", "تا"),
    "to": ("до", "تا"),
    "max": ("макс.", "حداکثر"),
    "min": ("мин.", "حداقل"),
    "and": ("и", "و"),
    "or": ("или", "یا"),
    "with": ("с", "با"),
    "without": ("без", "بدون"),
    "for": ("для", "برای"),
    "of": ("", ""),
    "the": ("", ""),
    "a": ("", ""),
    "an": ("", ""),
    "and/or": ("и/или", "و/یا"),
    "in": ("в", "در"),
    "on": ("на", "روی"),
    "at": ("при", "در"),
    "from": ("от", "از"),
    "per": ("на", "بر"),
    "by": ("по", "بر اساس"),
    "only": ("только", "فقط"),
    "not": ("не", "بدون"),
    "no": ("нет", "خیر"),
    "yes": ("да", "بله"),
    "support": ("поддержка", "پشتیبانی"),
    "supports": ("поддерживается", "پشتیبانی می‌شود"),
    "supported": ("поддерживается", "پشتیبانی می‌شود"),
    "include": ("включает", "شامل"),
    "includes": ("включает", "شامل"),
    "included": ("включено", "شامل می‌شود"),
    "optional": ("опция", "اختیاری"),
    "available": ("доступно", "در دسترس"),
    "external": ("внешний", "خارجی"),
    "internal": ("внутренний", "داخلی"),
    "front": ("передняя панель", "پنل جلو"),
    "rear": ("задняя панель", "پنل عقب"),
    "slot": ("слот", "اسلات"),
    "slots": ("слотов", "اسلات"),
    "port": ("порт", "پورت"),
    "ports": ("портов", "پورت"),
    "drive": ("накопитель", "درایو"),
    "drives": ("накопителей", "درایو"),
    "disk": ("диск", "دیسک"),
    "disks": ("дисков", "دیسک"),
    "memory": ("память", "حافظه"),
    "processor": ("процессор", "پردازنده"),
    "processors": ("процессоров", "پردازنده"),
    "cpu": ("процессор", "پردازنده"),
    "core": ("ядро", "هسته"),
    "cores": ("ядер", "هسته"),
    "watt": ("Вт", "وات"),
    "watts": ("Вт", "وات"),
    "w": ("Вт", "وات"),
    "v": ("В", "ولت"),
    "volt": ("В", "ولت"),
    "current": ("ток", "جریان"),
    "input": ("вход", "ورودی"),
    "output": ("выход", "خروجی"),
    "power": ("мощность", "توان"),
    "supply": ("питание", "تغذیه"),
    "hot": ("горячая", "گرم"),
    "swap": ("замена", "تعویض"),
    "redundant": ("резервированный", "با افزونگی"),
    "non": ("не", "غیر"),
    "non-redundant": ("без резервирования", "بدون افزونگی"),
    "redundancy": ("резервирование", "افزونگی"),
    "efficient": ("КПД", "بازده"),
    "efficiency": ("КПД", "بازده"),
    "inch": ("дюйм", "اینچ"),
    "inches": ("дюймов", "اینچ"),
    "mm": ("мм", "میلی‌متر"),
    "cm": ("см", "سانتی‌متر"),
    "height": ("высота", "ارتفاع"),
    "width": ("ширина", "عرض"),
    "depth": ("глубина", "عمق"),
    "weight": ("вес", "وزن"),
    "dimension": ("габариты", "ابعاد"),
    "dimensions": ("габариты", "ابعاد"),
    "size": ("размер", "اندازه"),
    "capacity": ("ёмкость", "ظرفیت"),
    "speed": ("скорость", "سرعت"),
    "frequency": ("частота", "فرکانس"),
    "type": ("тип", "نوع"),
    "interface": ("интерфейс", "رابط"),
    "standard": ("стандарт", "استاندارد"),
    "version": ("версия", "نسخه"),
    "generation": ("поколение", "نسل"),
    "scalable": ("Scalable", "Scalable"),
    "platinum": ("Platinum", "Platinum"),
    "gold": ("Gold", "Gold"),
    "series": ("серии", "سری"),
    "generation.": ("поколения", "نسل"),
    "installed": ("установлено", "نصب‌شده"),
    "modules": ("модулей", "ماژول"),
    "module": ("модуль", "ماژول"),
    "registered": ("registered", "registered"),
    "non-ecc": ("без ECC", "بدون ECC"),
    "ecc": ("ECC", "ECC"),
    "rdimm": ("RDIMM", "RDIMM"),
    "lrdimm": ("LRDIMM", "LRDIMM"),
    "udimm": ("UDIMM", "UDIMM"),
    "dimm": ("DIMM", "DIMM"),
    "dimms": ("DIMM", "DIMM"),
    "bus": ("шина", "باس"),
    "pcie": ("PCIe", "PCIe"),
    "pci": ("PCI", "PCI"),
    "gen": ("Gen", "Gen"),
    "channel": ("канал", "کانال"),
    "channels": ("каналов", "کانال"),
    "lan": ("LAN", "LAN"),
    "usb": ("USB", "USB"),
    "displayport": ("DisplayPort", "DisplayPort"),
    "hdmi": ("HDMI", "HDMI"),
    "vga": ("VGA", "VGA"),
    "serial": ("последовательный", "سریال"),
    "connector": ("разъём", "کانکتور"),
    "audio": ("аудио", "صدا"),
    "mic": ("микрофон", "میکروفون"),
    "headphone": ("наушники", "هدفون"),
    "keyboard": ("клавиатура", "صفحه‌کلید"),
    "mouse": ("мышь", "ماوس"),
    "universal": ("универсальный", "универсальный"),
    "card": ("карта", "کارت"),
    "reader": ("считыватель", "خواننده"),
    "slot.": ("слот", "اسلات"),
    "wireless": ("беспроводной", "بی‌سیم"),
    "wi-fi": ("Wi-Fi", "Wi-Fi"),
    "bluetooth": ("Bluetooth", "Bluetooth"),
    "ethernet": ("Ethernet", "Ethernet"),
    "network": ("сеть", "شبکه"),
    "management": ("управление", "مدیریت"),
    "management.": ("управление", "مدیریت"),
    "monitor": ("монитор", "مانیتور"),
    "tpm": ("TPM", "TPM"),
    "secure": ("безопасность", "امنیت"),
    "boot": ("загрузка", "بوت"),
    "mode": ("режим", "حالت"),
    "operating": ("рабочий", "کاری"),
    "system": ("система", "سیستم"),
    "software": ("ПО", "نرم‌افزار"),
    "storage": ("хранилище", "ذخیره‌سازی"),
    "controller": ("контроллер", "کنترلر"),
    "controllers": ("контроллеров", "کنترلر"),
    "array": ("массив", "آرایه"),
    "bays": ("отсеков", "جایگاه"),
    "bay": ("отсек", "جایگاه"),
    "sata": ("SATA", "SATA"),
    "sas": ("SAS", "SAS"),
    "nvme": ("NVMe", "NVMe"),
    "ssd": ("SSD", "SSD"),
    "ssds": ("SSD", "SSD"),
    "hdd": ("HDD", "HDD"),
    "raid": ("RAID", "RAID"),
    "hot-swap": ("горячей замены", "تعویض گرم"),
    "sff": ("SFF", "SFF"),
    "lff": ("LFF", "LFF"),
    "x16": ("x16", "x16"),
    "x8": ("x8", "x8"),
    "x4": ("x4", "x4"),
    "m.2": ("M.2", "M.2"),
    "u.2": ("U.2", "U.2"),
    "u.3": ("U.3", "U.3"),
    "tpm2": ("TPM 2.0", "TPM 2.0"),
    "ac": ("AC", "AC"),
    "dc": ("DC", "DC"),
    "vac": ("VAC", "VAC"),
    "hvdc": ("HVDC", "HVDC"),
    "phase": "фаза",
    "single": ("однофазный", "تک‌فاز"),
    "20-240": ("100–240", "100–240"),
    "100": ("100", "100"),
    "240": ("240", "240"),
    "47": ("47", "47"),
    "63": ("63", "63"),
    "hz": ("Гц", "هرتز"),
    "±": ("±", "±"),
    "%": ("%", "%"),
    "requires": ("требуется", "نیاز دارد"),
    "recommended": ("рекомендуется", "توصیه می‌شود"),
    "temperature": ("температура", "دما"),
    "humidity": ("влажность", "رطوبت"),
    "operating.": ("рабочий", "کاری"),
    "±10%": ("±10 %", "±۱۰٪"),
    "boot.": ("загрузка", "بوت"),
    "flash": ("флеш", "فلش"),
    "backplane": ("задняя панель", "بک‌پلن"),
    "raid.": ("RAID", "RAID"),
    "tier": ("уровень", "لایه"),
    "enterprise": ("корпоративный", "سازمانی"),
    "value": ("значение", "مقدار"),
    "smart": ("умный", "هوشمند"),
    "cache": ("кэш", "کش"),
    "buffer": ("буфер", "بافر"),
    "protection": ("защита", "حفاظت"),
    "encryption": ("шифрование", "رمزنگاری"),
    "redundant.": ("резервированный", "با افزونگی"),
    "tower": ("напольный", "ایستاده"),
    "rack": ("стойковый", "رک"),
    "server": ("сервер", "سرور"),
    "workstation": ("рабочая станция", "ایستگاه کاری"),
    "switch": ("коммутатор", "سوییچ"),
    "transceiver": ("трансивер", "ترانسیور"),
    "module.": ("модуль", "ماژول"),
    "cable": ("кабель", "کابل"),
    "fiber": ("оптическое волокно", "فیبر نوری"),
    "single-mode": ("однорежимный", "تک‌مد"),
    "multi-mode": ("многорежимный", "چندمد"),
    "mode": ("режим", "مد"),
    "reach": ("дальность", "برد"),
    "wavelength": ("длина волны", "طول موج"),
    "connector.": ("разъём", "کانکتور"),
    "lc": ("LC", "LC"),
    "sc": ("SC", "SC"),
    "dom": ("DOM", "DOM"),
    "smf": ("SMF", "SMF"),
    "mmf": ("MMF", "MMF"),
    "duplex": ("дуплекс", "دوطرفه"),
    "breakout": ("разветвления", "بریک‌اوت"),
    "aoc": ("AOC", "AOC"),
    "dac": ("DAC", "DAC"),
    "passive": ("пассивный", "پسیو"),
    "active": ("активный", "اکتیو"),
    "length": ("длина", "طول"),
    "m": ("м", "متر"),
    "camera": ("камера", "دوربین"),
    "lens": ("объектив", "لنز"),
    "resolution": ("разрешение", "رزولوشن"),
    "sensor": ("сенсор", "سنسور"),
    "night": ("ночное", "شب"),
    "vision": ("видение", "دید"),
    "ip": ("IP", "IP"),
    "poe": ("PoE", "PoE"),
    "nvr": ("NVR", "NVR"),
    "hd": ("HD", "HD"),
    "channels.": ("каналов", "کانال"),
    "recording": ("запись", "ضبط"),
    "video": ("видео", "ویدیو"),
    "switching": ("коммутирующая", "سوییچینگ"),
    "capacity.": ("ёмкость", "ظرفیت"),
    "uplink": ("аплинк", "آپ‌لینک"),
    "stackable": ("стекируемый", "استک‌پذیر"),
    "vlan": ("VLAN", "VLAN"),
    "fanless": ("безвентиляторный", "بدون فن"),
    "rack-mount": ("стойковый", "رک‌مونت"),
    "library": ("библиотека", "کتابخانه"),
    "tape": ("лента", "نوار مغناطیسی"),
    "cartridge": ("кассета", "نوار مغناطیسی"),
    "drives.": ("приводов", "درایو"),
    "slots.": ("слотов", "اسلات"),
    "frame": ("рама", "فریم"),
    "rackmount": ("стойковый", "رک‌مونت"),
    "rail": ("направляющая", "ریل"),
    "kit": ("комплект", "کیت"),
    "heatsink": ("радиатор", "هیت‌سینک"),
    "cage": ("корзина", "کیج"),
    "connector.": ("разъём", "کانکتور"),
    "cable.": ("кабель", "کابل"),
    "adapter": ("адаптер", "آداپتور"),
    "bracket": ("кронштейн", "براکت"),
    "screw": ("винт", "پیچ"),
    "lamp": ("индикатор", "لامپ"),
    "status": ("статус", "وضعیت"),
    "reset": ("сброс", "ریست"),
    "power.": ("питание", "تغذیه"),
    "on/off": ("вкл/выкл", "روشن/خاموش"),
    "off": ("выкл", "خاموش"),
    "on": ("вкл", "روشن"),
    "power supply": ("блок питания", "منبع تغذیه"),
    "power supplies": ("блоки питания", "منابع تغذیه"),
    "hot swap": ("горячей замены", "تعویض گرم"),
    "hot-swap": ("горячей замены", "تعویض گرم"),
    "hot swappable": ("с горячей заменой", "با تعویض گرم"),
    "up to": ("до", "تا"),
    "maximum": ("максимум", "حداکثر"),
    "minimum": ("минимуم", "حداقل"),
    "standard": ("стандартный", "استاندارد"),
    "storage bays": ("отсеков для накопителей", "جایگاه درایو"),
    "in the chassis": ("в корпусе", "در شاسی"),
    "onboard": ("встроенный", "یکپارچه"),
    "array controller": ("контроллер массива", "کنترلر آرایه"),
    "based on": ("на основе", "بر پایه"),
    "special slot": ("специальный слот", "اسلات ویژه"),
    "contiguous": ("непрерывный", "پیوسته"),
    "supporting": ("поддерживающий", "پشتیبانی‌شده"),
    "using": ("с использованием", "با استفاده از"),
    "dimm slots": ("слотов DIMM", "اسلات DIMM"),
    "contained in the chassis": ("встроен в корпус", "درون شاسی تعبیه شده"),
    "up to 2": ("до 2", "تا ۲"),
    "optional": ("опция", "اختیاری"),
    "external": ("внешний", "خارجی"),
    "front bezel": ("передняя рамка", "قاب جلو"),
    "rear bezel": ("задняя рамка", "قاب عقب"),
    "drive bays": ("отсеков для дисков", "جایگاه درایو"),
    "drive bay": ("отсек для диска", "جایگاه درایو"),
    "power cord": ("кабель питания", "کابل برق"),
    "inlet": ("вход", "ورودی"),
    "outlet": ("выход", "خروجی"),
    "plug": ("вилка", "پلاگ"),
    "trays": ("лотков", "سینی"),
    "tray": ("лоток", "سینی"),
    "caddies": ("кассет", "کیج"),
    "caddy": ("кассета", "کیج"),
    "supports": ("поддерживается", "پشتیبانی می‌شود"),
    "comes with": ("поставляется с", "همراه است با"),
    "in addition": ("дополнительно", "به‌علاوه"),
    "all of": ("все", "همه"),
    "of the": ("", ""),
    "the": ("", ""),
    "in the": ("в", "در"),
    "at the": ("у", "در"),
    "on the": ("на", "روی"),
    "is": ("", ""),
    "are": ("", ""),
    "be": ("", ""),
    "also": ("также", "همچنین"),
    "not": ("не", "بدون"),
    "all": ("все", "همه"),
    "any": ("любой", "هر"),
    "each": ("каждый", "هر"),
    "such as": ("например", "مانند"),
    "including": ("включая", "شامل"),
    "other": ("прочие", "سایر"),
    "same": ("такой же", "مشابه"),
    "first": ("первый", "اول"),
    "second": ("второй", "دوم"),
    "one": ("один", "یک"),
    "two": ("два", "دو"),
    "three": ("три", "سه"),
    "four": ("четыре", "چهار"),
    "five": ("пять", "پنج"),
    "six": ("шесть", "شش"),
    "seven": ("семь", "هفت"),
    "eight": ("восемь", "هشت"),
    "nine": ("девять", "نه"),
    "ten": ("десять", "ده"),
}


def _tok(lang, word):
    """Localised form of one English token (None when the token is unknown)."""
    v = TOKEN.get(word)
    if v is None:
        return None
    return v[0] if lang == "ru" else v[1]

# 1b-2. Extended parameter glossary (crawled catalogue vocabulary).
#     Merged into LABEL so a single edit point stays the source of truth.
LABEL_EXTRA = {
    "ru": {
    "ac input": "Вход AC",
    "ac input voltage": "Входное напряжение AC",
    "access port": "Порт доступа",
    "accessories included": "Включённые аксессуары",
    "air baffle": "Воздушная заслонка",
    "air duct": "Воздуховод",
    "air flow": "Воздушный поток",
    "air inlet": "Воздухозаборник",
    "air outlet": "Выхлоп",
    "airflow": "Воздушный поток",
    "altitude": "Высота над уровнем моря",
    "altitude range": "Диапазон высот",
    "amperage": "Сила тока",
    "antenna": "Антенна",
    "antispam": "Антиспам",
    "antivirus": "Антивирус",
    "api": "API",
    "api version": "Версия API",
    "application control": "Контроль приложений",
    "arp table": "Таблица ARP",
    "audio": "Аудио",
    "availability": "Доступность",
    "average seek time": "Среднее время поиска",
    "backlight compensation": "Компенсация контрового света",
    "backplane type": "Тип задней панели",
    "backup": "Резервное копирование",
    "base": "Базовая конфигурация",
    "base frequency": "Базовая частота",
    "battery backup": "Батарейная поддержка",
    "battery life": "Ресурс аккумулятора",
    "beijing": "Пекин",
    "bend radius": "Радиус изгиба",
    "bit rate": "Битрейт",
    "bitrate control": "Управление битрейтом",
    "bluetooth": "Bluetooth",
    "brand": "Бренд",
    "built-in": "Встроенный",
    "built-in battery": "Встроенная батарея",
    "cable diameter": "Диаметр кабеля",
    "cable length": "Длина кабеля",
    "cable type": "Тип кабеля",
    "cache": "Кэш",
    "cache level": "Уровень кэша",
    "camera": "Камера",
    "capacity": "Ёмкость",
    "capacity of power supply": "Мощность блока питания",
    "cartridge slots": "Слоты для кассет",
    "cartridges": "Кассеты",
    "cat": "Категория",
    "catalog number": "Каталожный номер",
    "cbr": "CBR",
    "center wavelength": "Центральная длина волны",
    "certificate": "Сертификат",
    "certification": "Сертификация",
    "certification marking": "Маркировка сертификации",
    "certification1": "Сертификация",
    "certification2": "Сертификация",
    "channel": "Канал",
    "channels": "Каналы",
    "channels supported": "Поддерживаемые каналы",
    "chassis": "Корпус",
    "chassis format": "Формат корпуса",
    "chipset": "Чипсет",
    "chipset manufacture": "Производитель чипсета",
    "cladding diameter": "Диаметр оболочки",
    "cli": "CLI",
    "cluster": "Кластер",
    "cluster support": "Поддержка кластера",
    "codec": "Кодек",
    "combo ports": "Комбинированные порты",
    "command line": "Командная строка",
    "commissioning": "Пусконаладка",
    "compliance": "Соответствие стандартам",
    "component": "Компонент",
    "compression": "Сжатие",
    "compression ratio": "Коэффициент сжатия",
    "concurrent users": "Одновременных пользователей",
    "conductor": "Жила",
    "conductor diameter": "Диаметр жилы",
    "conductors": "Жилы",
    "configuration": "Конфигурация",
    "configuration file": "Файл конфигурации",
    "connection": "Подключение",
    "connector type": "Тип разъёма",
    "console port": "Консольный порт",
    "consumables": "Расходные материалы",
    "content filtering": "Фильтрация содержимого",
    "core clock": "Тактовая частота ядра",
    "core count": "Количество ядер",
    "core diameter": "Диаметр сердцевины",
    "country of origin": "Страна происхождения",
    "cpu base frequency": "Базовая частота процессора",
    "cpu core": "Ядра процессора",
    "cpu max frequency": "Максимальная частота процессора",
    "cpu model": "Модель процессора",
    "cpu speed": "Частота процессора",
    "cpu threads": "Потоки процессора",
    "customizable": "Настраивается",
    "customization": "Кастомизация",
    "d drive": "Привод D",
    "day/night": "Переключение день/ночь",
    "dc input": "Вход DC",
    "dc output voltage": "Выходное напряжение DC",
    "ddm support": "Поддержка DDM",
    "delivery time": "Срок поставки",
    "dhcp": "DHCP",
    "directx": "DirectX",
    "disk type": "Тип дисков",
    "display": "Дисплей",
    "display outputs": "Видеовыходы",
    "distributor": "Дистрибьютор",
    "dns": "DNS",
    "dom support": "Поддержка DOM",
    "drive cleaning": "Очистка привода",
    "ec": "Количество ядер",
    "efficiency": "КПД",
    "efficiency rating": "Класс КПД",
    "embedded graphics": "Встроенная графика",
    "environmental": "Экологические требования",
    "environmental operating conditions": "Условия эксплуатации",
    "ethernet port": "Порт Ethernet",
    "event recording": "Запись по событию",
    "expansion enclosures": "Расширительные полки",
    "expansion options": "Варианты расширения",
    "expansion slots": "Слоты расширения",
    "external antenna": "Внешняя антенна",
    "external display": "Внешний дисплей",
    "external displays": "Внешние дисплеи",
    "external interface": "Внешний интерфейс",
    "external interfaces": "Внешние интерфейсы",
    "extinction ratio": "Отношение экстинкции",
    "factory": "Завод",
    "failover": "Переключение при отказе",
    "fan modules": "Модули вентиляторов",
    "fan redundancy": "Резервирование вентиляторов",
    "fan speed": "Скорость вентиляторов",
    "fan type": "Тип вентилятора",
    "fiber count": "Количество волокон",
    "fiber type": "Тип оптического волокна",
    "fibermall p/n": "Артикул производителя",
    "fibre channel": "Fibre Channel",
    "fibre channel speed": "Скорость Fibre Channel",
    "field of view": "Угол обзора",
    "file system": "Файловая система",
    "firewall throughput": "Пропускная способность МСЭ",
    "firmware": "Прошивка",
    "firmware version": "Версия прошивки",
    "focal length": "Фокусное расстояние",
    "form factor support": "Поддерживаемые форм-факторы",
    "forwarding rate": "Скорость пересылки",
    "frame rate": "Частота кадров",
    "frequency": "Частота",
    "frequency range": "Диапазон частот",
    "front": "Передняя панель",
    "front i/o": "Передние порты ввода-вывода",
    "gateway": "Шлюз",
    "glass fiber": "Стеклянное волокно",
    "gpu clock speed": "Частота GPU",
    "gpu memory": "Память GPU",
    "graphics card memory": "Память видеокарты",
    "graphics card memory type": "Тип памяти видеокарты",
    "graphics processing unit": "Графический процессор",
    "green": "Экологичный",
    "hard disk size": "Объём жёсткого диска",
    "hard drive interface": "Интерфейс накопителя",
    "headphone": "Наушники",
    "heatsink": "Радиатор",
    "heatsink type": "Тип радиатора",
    "height x width x depth": "Высота × ширина × глубина",
    "high availability": "Высокая доступность",
    "highlight": "Особенность",
    "host bus adapter": "HBA-адаптер",
    "host interface": "Интерфейс хоста",
    "hot pluggable": "Горячая замена",
    "hot swap": "Горячая замена",
    "hot swap drive bays": "Отсеки с горячей заменой",
    "hot-plug": "Горячая замена",
    "housing": "Корпус",
    "housing material": "Материал корпуса",
    "https": "HTTPS",
    "humidity": "Влажность",
    "i/o protocol": "Протокол ввода-вывода",
    "if dual screens": "При двух мониторах",
    "image enhancement": "Улучшение изображения",
    "image sensor": "Матрица",
    "importer": "Импортёр",
    "included software": "Включённое ПО",
    "ingress protection": "Степень защиты",
    "input current": "Входной ток",
    "input frequency": "Входная частота",
    "input voltage range": "Диапазон входного напряжения",
    "insertion loss": "Вносимые потери",
    "installation": "Монтаж",
    "installation included": "Монтаж включён",
    "insulation": "Изоляция",
    "integrated": "Интегрированный",
    "integrated graphics": "Встроенная графика",
    "interface rate": "Скорость интерфейса",
    "internal interface": "Внутренний интерфейс",
    "intrusion prevention": "Предотвращение вторжений",
    "ip address": "IP-адрес",
    "ip addresses": "IP-адреса",
    "ip rating": "Класс защиты IP",
    "ipsec": "IPsec",
    "ipv4 route table": "Таблица маршрутов IPv4",
    "ipv6 route table": "Таблица маршрутов IPv6",
    "ir led": "ИК-подсветка",
    "item no.": "Номер позиции",
    "jacket material": "Материал оболочки",
    "keyboard layout": "Раскладка клавиатуры",
    "lacp": "LACP",
    "lan": "LAN",
    "laser class": "Класс лазера",
    "launch year": "Год вывода",
    "lead time": "Срок изготовления",
    "lens": "Объектив",
    "lens size": "Размер объектива",
    "lens type": "Тип объектива",
    "library": "Библиотека",
    "license terms": "Условия лицензирования",
    "link aggregation": "Агрегация каналов",
    "load balancing": "Балансировка нагрузки",
    "log export": "Экспорт журналов",
    "logging": "Журналирование",
    "lom": "LoM",
    "ltd": "LTO",
    "mac address table": "Таблица MAC-адресов",
    "magazine": "Кассета-держатель",
    "maintenance": "Обслуживание",
    "management interface": "Интерфейс управления",
    "management ports": "Порты управления",
    "management software": "Управляющее ПО",
    "manufacturer": "Производитель",
    "manufacturing": "Производство",
    "max": "Максимум",
    "max displays": "Максимум дисплеев",
    "maximum capacity": "Максимальная ёмкость",
    "memory bandwidth": "Пропускная способность памяти",
    "memory clock": "Частота памяти",
    "memory clock speed": "Частота памяти",
    "memory features": "Особенности памяти",
    "memory installed": "Установленная память",
    "memory protection": "Защита памяти",
    "memory size": "Объём памяти",
    "memory slots quantity": "Количество слотов памяти",
    "memory type": "Тип памяти",
    "microphone": "Микрофон",
    "minimum order quantity": "Минимальный объём заказа",
    "model": "Модель",
    "model no.": "Номер модели",
    "model number": "Номер модели",
    "model year": "Год выпуска модели",
    "monitor support": "Поддержка мониторов",
    "monitoring software": "Программа мониторинга",
    "motion detection": "Детекция движения",
    "motion sensitivity": "Чувствительность детекции движения",
    "mouse included": "Мышь в комплекте",
    "mstp": "MSTP",
    "mtbf": "MTBF",
    "nat": "NAT",
    "network adapter": "Сетевой адаптер",
    "network card": "Сетевая карта",
    "network interface": "Сетевой интерфейс",
    "network interfaces": "Сетевые интерфейсы",
    "network ports": "Сетевые порты",
    "networking": "Сетевые возможности",
    "night vision": "Ночное видение",
    "night vision distance": "Дальность ночного видения",
    "no.": "Номер",
    "noise level": "Уровень шума",
    "noise reduction": "Шумоподавление",
    "northbridge": "Северный мост",
    "number of disks": "Количество дисков",
    "number of drive bays": "Количество отсеков для дисков",
    "number of fans": "Количество вентиляторов",
    "number of hard disks": "Количество жёстких дисков",
    "number of hd": "Количество жёстких дисков",
    "number of hdds": "Количество жёстких дисков",
    "number of ports": "Количество портов",
    "number of power supplies": "Количество блоков питания",
    "number of processors": "Количество процессоров",
    "number of users": "Количество пользователей",
    "numeric keypad": "Цифровой блок",
    "odm": "ODM",
    "oem": "OEM",
    "oem-ready": "Готовность к OEM",
    "operating humidity": "Рабочая влажность",
    "operating system": "Операционная система",
    "operating system version": "Версия операционной системы",
    "operating systems supported": "Поддерживаемые ОС",
    "operating temperature": "Рабочая температура",
    "operating temperature range": "Диапазон рабочих температур",
    "optical power budget": "Бюджет оптической мощности",
    "origin": "Происхождение",
    "os support": "Поддержка ОС",
    "outer diameter": "Внешний диаметр",
    "outer jacket": "Внешняя оболочка",
    "output current": "Выходной ток",
    "output power": "Выходная мощность",
    "output voltage": "Выходное напряжение",
    "outputs": "Выходы",
    "p/n": "Артикул",
    "package includes": "Комплектация упаковки",
    "package size": "Размер упаковки",
    "package weight": "Вес с упаковкой",
    "packet buffer": "Буфер пакетов",
    "packet forwarding rate": "Скорость пересылки пакетов",
    "packing list": "Упаковочный лист",
    "part no.": "Номер детали",
    "part number": "Номер детали",
    "payment terms": "Условия оплаты",
    "pcie lanes": "Каналы PCIe",
    "pcie riser": "Riser PCIe",
    "pcie version": "Версия PCIe",
    "performance": "Производительность",
    "performance data": "Рабочие характеристики",
    "place of origin": "Страна происхождения",
    "platform": "Платформа",
    "plug and play": "Подключение без настройки",
    "plug-and-play": "Подключение без настройки",
    "poe budget": "Бюджет PoE",
    "poe ports": "Порты PoE",
    "poe power": "Мощность PoE",
    "port": "Порт",
    "port number": "Номер порта",
    "ports": "Порты",
    "power consumption": "Потребление мощности",
    "power consumption typical": "Типичное потребление",
    "power cord": "Кабель питания",
    "power cords": "Кабели питания",
    "power factor": "Коэффициент мощности",
    "power input": "Вход питания",
    "power supply model": "Модель блока питания",
    "power supply redundancy": "Резервирование блоков питания",
    "power supply redundant": "Резервирование блоков питания",
    "power supply wattage": "Мощность блока питания",
    "pre/post alarm recording": "Пред-/поставартийная запись",
    "privacy mask": "Privacy mask",
    "privacy masking": "Приватная маска",
    "processor base frequency": "Базовая частота процессора",
    "processor core available": "Доступное число ядер процессора",
    "processor count": "Количество процессоров",
    "processor family": "Семейство процессоров",
    "processor model": "Модель процессора",
    "product model": "Модель изделия",
    "product name": "Наименование товара",
    "protocol": "Протокол",
    "protocols": "Протоколы",
    "psu": "Блок питания",
    "qos": "QoS",
    "qos policy": "Политика QoS",
    "qsfp28 ports": "Порты QSFP28",
    "rack rails": "Направляющие для стойки",
    "raid controller": "Контроллер RAID",
    "raid level": "Уровень RAID",
    "raid levels": "Уровни RAID",
    "raid support": "Поддержка RAID",
    "rated current": "Номинальный ток",
    "rated power": "Номинальная мощность",
    "rated voltage": "Номинальное напряжение",
    "raw capacity": "Сырая ёмкость",
    "rear": "Задняя панель",
    "rear i/o": "Задние порты ввода-вывода",
    "recording": "Запись",
    "recording mode": "Режим записи",
    "recycled": "Переработанный",
    "redundancy": "Резервирование",
    "regulatory": "Нормативные требования",
    "reliability": "Надёжность",
    "replication": "Репликация",
    "reporting": "Отчётность",
    "resolution": "Разрешение",
    "rest api": "REST API",
    "restore": "Восстановление",
    "return loss": "Обратные потери",
    "rj45 ports": "Порты RJ45",
    "route": "Маршрут",
    "routing table": "Таблица маршрутизации",
    "rstp": "RSTP",
    "rx power": "Мощность приёмника",
    "rx sensitivity": "Чувствительность приёмника",
    "safety": "Безопасность",
    "sample order": "Пробный заказ",
    "sata connectors": "Разъёмы SATA",
    "scalability": "Масштабируемость",
    "scalable": "Масштабируемый",
    "scheduled recording": "Запись по расписанию",
    "sensor size": "Размер матрицы",
    "serial number": "Серийный номер",
    "server model": "Модель сервера",
    "server type": "Тип сервера",
    "session table": "Таблица сессий",
    "sessions": "Сессии",
    "setup": "Настройка",
    "sfp ports": "Порты SFP",
    "sfp+ ports": "Порты SFP+",
    "sfp28 ports": "Порты SFP28",
    "shipping cost": "Стоимость доставки",
    "slots": "Слоты",
    "snapshot": "Снимок",
    "snapshot support": "Поддержка снимков",
    "snmp": "SNMP",
    "socket": "Сокет",
    "socket type": "Тип сокета",
    "software support": "Программная поддержка",
    "southbridge": "Южный мост",
    "spare parts": "Запасные части",
    "speaker": "Динамик",
    "specifications": "Характеристики",
    "spectral width": "Ширина спектра",
    "ssh": "SSH",
    "ssl": "SSL",
    "ssl vpn": "SSL VPN",
    "stackable": "Стекируемый",
    "stacking": "Стек",
    "standard": "Стандарт",
    "standards": "Стандарты",
    "standby power": "Потребление в режиме ожидания",
    "storage": "Хранилище",
    "storage controller": "Контроллер системы хранения",
    "storage media": "Носитель данных",
    "storage temperature": "Температура хранения",
    "stp": "STP",
    "subnet": "Подсеть",
    "subscription term": "Срок подписки",
    "supplier": "Поставщик",
    "supply ability": "Объём поставок",
    "support": "Поддержка",
    "support service": "Сервисная поддержка",
    "supported features": "Поддерживаемые функции",
    "supported operating systems": "Поддерживаемые ОС",
    "supported protocols": "Поддерживаемые протоколы",
    "switching capacity": "Коммутирующая ёмкость",
    "system fan": "Системный вентилятор",
    "tape capacity": "Ёмкость одной кассеты",
    "tape drive": "Ленточный привод",
    "tape drives": "Ленточные приводы",
    "tape library": "Ленточная библиотека",
    "tape speed": "Скорость ленты",
    "tdp": "TDP",
    "telnet": "Telnet",
    "temperature": "Рабочая температура",
    "temperature range": "Диапазон температур",
    "tension": "Натяжение",
    "thin provisioning": "Тонкое выделение",
    "thread": "Количество потоков",
    "threat protection": "Защита от угроз",
    "throughput": "Пропускная способность",
    "trade name": "Торговое наименование",
    "training": "Обучение",
    "transmission distance": "Дальность передачи",
    "transmission speed": "Скорость передачи",
    "trial software": "Пробное ПО",
    "trunk": "Trunk",
    "trunk port": "Порт trunk",
    "turbo frequency": "Турбо-частота",
    "tx power": "Мощность передатчика",
    "type of ports": "Тип портов",
    "typical power consumption": "Типичное потребление",
    "universal input": "Универсальный вход",
    "unreadable": "Нечитаемые кассеты",
    "upgrade": "Обновление",
    "uplink ports": "Порты аплинка",
    "ups": "ИБП",
    "url filtering": "Фильтрация URL",
    "usable capacity": "Полезная ёмкость",
    "usb": "USB",
    "usb ports": "Порты USB",
    "use": "Применение",
    "user count": "Количество пользователей",
    "vandal proof": "Антивандальный корпус",
    "vbr": "VBR",
    "video card": "Видеокарта",
    "video format": "Видеоформат",
    "video resolution": "Разрешение видео",
    "virtual ip": "Виртуальный IP",
    "virtual router": "Виртуальный маршрутизатор",
    "vlan": "VLAN",
    "vlan id": "Идентификатор VLAN",
    "voltage": "Напряжение",
    "vpn": "VPN",
    "wan": "WAN",
    "warranty": "Гарантия",
    "warranty period": "Срок гарантии",
    "warranty standard statement": "Стандартные условия гарантии",
    "warranty terms": "Условия гарантии",
    "warranty years": "Лет гарантии",
    "wavelength": "Длина волны",
    "wdr": "WDR",
    "weatherproof": "Всепогодное исполнение",
    "web interface": "Веб-интерфейс",
    "webcam": "Веб-камера",
    "weight": "Вес",
    "weight with stand": "Вес с подставкой",
    "wholesaler": "Оптовик",
    "wi-fi standard": "Стандарт Wi-Fi",
    "wide dynamic range": "Широкий динамический диапазон",
    "wifi": "Wi-Fi",
    "wired keyboard": "Проводная клавиатура",
    "wireless keyboard": "Б беспроводная клавиатура",
    "wireless mouse": "Беспроводная мышь",
    "wlan": "Беспроводная сеть",
    "writable": "С возможностью записи",
    },
    "fa": {
    "ac input": "ورودی AC",
    "ac input voltage": "ولتاژ ورودی AC",
    "access port": "پورت دسترسی",
    "accessories included": "لوازم جانبی همراه",
    "air baffle": "هدایت‌کننده هوا",
    "air duct": "کانال هوا",
    "air flow": "جریان هوا",
    "air inlet": "ورودی هوا",
    "air outlet": "خروجی هوا",
    "airflow": "جریان هوا",
    "altitude": "ارتفاع از سطح دریا",
    "altitude range": "بازه ارتفاع",
    "amperage": "شدت جریان",
    "antenna": "آنتن",
    "antispam": "ضدهرزنامه",
    "antivirus": "آنتی‌ویروس",
    "api": "API",
    "api version": "نسخه API",
    "application control": "کنترل نرم‌افزارها",
    "arp table": "جدول ARP",
    "audio": "صدا",
    "availability": "دسترس‌پذیری",
    "average seek time": "میانگین زمان جستجو",
    "backlight compensation": "جبران نور پس‌زمینه",
    "backplane type": "نوع بک‌پلن",
    "backup": "پشتیبان‌گیری",
    "base": "پیکربندی پایه",
    "base frequency": "فرکانس پایه",
    "battery backup": "پشتیبانی باتری",
    "battery life": "عمر باتری",
    "beijing": "پکن",
    "bend radius": "شعاع خم",
    "bit rate": "نرخ بیت",
    "bitrate control": "کنترل نرخ بیت",
    "bluetooth": "Bluetooth",
    "brand": "برند",
    "built-in": "داخلی",
    "built-in battery": "باتری داخلی",
    "cable diameter": "قطر کابل",
    "cable length": "طول کابل",
    "cable type": "نوع کابل",
    "cache": "کش",
    "cache level": "سطح کش",
    "camera": "دوربین",
    "capacity": "ظرفیت",
    "capacity of power supply": "ظرفیت منبع تغذیه",
    "cartridge slots": "اسلات نوار",
    "cartridges": "نوار مغناطیسی",
    "cat": "دسته",
    "catalog number": "شماره کاتالوگ",
    "cbr": "CBR",
    "center wavelength": "طول موج مرکزی",
    "certificate": "گواهی",
    "certification": "گواهی‌نامه",
    "certification marking": "نشان گواهی‌نامه",
    "certification1": "گواهی‌نامه",
    "certification2": "گواهی‌نامه",
    "channel": "کانال",
    "channels": "کانال",
    "channels supported": "کانال‌های پشتیبانی‌شده",
    "chassis": "شاسی",
    "chassis format": "فرمت شاسی",
    "chipset": "چیپ‌ست",
    "chipset manufacture": "سازنده چیپ‌ست",
    "cladding diameter": "قطر پوسته",
    "cli": "CLI",
    "cluster": "کلاستر",
    "cluster support": "پشتیبانی کلاستر",
    "codec": "کدک",
    "combo ports": "پورت‌های ترکیبی",
    "command line": "خط فرمان",
    "commissioning": "راه‌اندازی اولیه",
    "compliance": "انطباق با استاندارد",
    "component": "قطعه",
    "compression": "فشرده‌سازی",
    "compression ratio": "نسبت فشرده‌سازی",
    "concurrent users": "کاربران هم‌زمان",
    "conductor": "رشته",
    "conductor diameter": "قطر رشته",
    "conductors": "رشته‌ها",
    "configuration": "پیکربندی",
    "configuration file": "فایل پیکربندی",
    "connection": "اتصال",
    "connector type": "نوع کانکتور",
    "console port": "پورت کنسول",
    "consumables": "اقلام مصرفی",
    "content filtering": "فیلتر محتوا",
    "core clock": "فرکانس هسته",
    "core count": "تعداد فیبرهای هسته",
    "core diameter": "قطر هسته",
    "country of origin": "کشور سازنده",
    "cpu base frequency": "فرکانس پایه پردازنده",
    "cpu core": "هسته پردازنده",
    "cpu max frequency": "حداکثر فرکانس پردازنده",
    "cpu model": "مدل پردازنده",
    "cpu speed": "سرعت پردازنده",
    "cpu threads": "رشته‌های پردازنده",
    "customizable": "قابل سفارشی‌سازی",
    "customization": "سفارشی‌سازی",
    "d drive": "درایو D",
    "day/night": "روز/شب",
    "dc input": "ورودی DC",
    "dc output voltage": "ولتاژ خروجی DC",
    "ddm support": "پشتیبانی DDM",
    "delivery time": "زمان تحویل",
    "dhcp": "DHCP",
    "directx": "DirectX",
    "disk type": "نوع دیسک",
    "display": "نمایشگر",
    "display outputs": "خروجی‌های تصویری",
    "distributor": "توزیع‌کننده",
    "dns": "DNS",
    "dom support": "پشتیبانی DOM",
    "drive cleaning": "پاک‌سازی درایو",
    "ec": "تعداد هسته",
    "efficiency": "بازده",
    "efficiency rating": "رده بازده",
    "embedded graphics": "گرافیک یکپارچه",
    "environmental": "الزامات زیست‌محیطی",
    "environmental operating conditions": "شرایط محیطی کارکرد",
    "ethernet port": "پورت Ethernet",
    "event recording": "ضبط رویداد",
    "expansion enclosures": "شاسی‌های توسعه",
    "expansion options": "گزینه‌های توسعه",
    "expansion slots": "اسلات‌های توسعه",
    "external antenna": "آنتن خارجی",
    "external display": "نمایشگر خارجی",
    "external displays": "نمایشگرهای خارجی",
    "external interface": "رابط خارجی",
    "external interfaces": "رابط‌های خارجی",
    "extinction ratio": "نسبت خاموشی",
    "factory": "کارخانه",
    "failover": "جایگزینی در هنگام خرابی",
    "fan modules": "ماژول‌های فن",
    "fan redundancy": "افزونگی فن‌ها",
    "fan speed": "سرعت فن‌ها",
    "fan type": "نوع فن",
    "fiber count": "تعداد فیبر",
    "fiber type": "نوع فیبر نوری",
    "fibermall p/n": "کد سازنده",
    "fibre channel": "Fibre Channel",
    "fibre channel speed": "سرعت Fibre Channel",
    "field of view": "میدان دید",
    "file system": "فایل‌سیستم",
    "firewall throughput": "توان عبوری فایروال",
    "firmware": "میکروکد",
    "firmware version": "نسخه میکروکد",
    "focal length": "فاصله کانونی",
    "form factor support": "فرم‌فاکتورهای پشتیبانی‌شده",
    "forwarding rate": "نرخ فرواردینگ",
    "frame rate": "نرخ فریم",
    "frequency": "فرکانس",
    "frequency range": "بازه فرکانسی",
    "front": "پنل جلو",
    "front i/o": "پورت‌های ورودی/خروجی جلو",
    "gateway": "درگاه",
    "glass fiber": "فیبر شیشه‌ای",
    "gpu clock speed": "فرکانس GPU",
    "gpu memory": "حافظه GPU",
    "graphics card memory": "حافظه کارت گرافیک",
    "graphics card memory type": "نوع حافظه کارت گرافیک",
    "graphics processing unit": "واحد پردازش گرافیکی",
    "green": "سازگار با محیط زیست",
    "hard disk size": "ظرفیت هارد دیسک",
    "hard drive interface": "رابط درایو",
    "headphone": "هدفون",
    "heatsink": "هیت‌سینک",
    "heatsink type": "نوع هیت‌سینک",
    "height x width x depth": "ارتفاع × عرض × عمق",
    "high availability": "دسترس‌پذیری بالا",
    "highlight": "ویژگی",
    "host bus adapter": "آداپتور HBA",
    "host interface": "رابط میزبان",
    "hot pluggable": "تعویض گرم",
    "hot swap": "تعویض گرم",
    "hot swap drive bays": "جایگاه‌های تعویض گرم",
    "hot-plug": "تعویض گرم",
    "housing": "بدنه",
    "housing material": "متریال بدنه",
    "https": "HTTPS",
    "humidity": "رطوبت",
    "i/o protocol": "پروتکل I/O",
    "if dual screens": "در صورت دو نمایشگر",
    "image enhancement": "بهبود تصویر",
    "image sensor": "سنسور تصویر",
    "importer": "واردکننده",
    "included software": "نرم‌افزار همراه",
    "ingress protection": "درجه حفاظت",
    "input current": "جریان ورودی",
    "input frequency": "فرکانس ورودی",
    "input voltage range": "بازه ولتاژ ورودی",
    "insertion loss": "افت دامنه",
    "installation": "نصب",
    "installation included": "نصب شامل است",
    "insulation": "عایق",
    "integrated": "یکپارچه",
    "integrated graphics": "گرافیک یکپارچه",
    "interface rate": "نرخ رابط",
    "internal interface": "رابط داخلی",
    "intrusion prevention": "پیشگیری از نفوذ",
    "ip address": "نشانی IP",
    "ip addresses": "نشانی‌های IP",
    "ip rating": "کلاس حفاظت IP",
    "ipsec": "IPsec",
    "ipv4 route table": "جدول مسیریابی IPv4",
    "ipv6 route table": "جدول مسیریابی IPv6",
    "ir led": "نور مادون‌قرمز",
    "item no.": "شماره مورد",
    "jacket material": "متریال پوشش",
    "keyboard layout": "چیدمان صفحه‌کلید",
    "lacp": "LACP",
    "lan": "LAN",
    "laser class": "کلاس لیزر",
    "launch year": "سال عرضه",
    "lead time": "زمان ساخت",
    "lens": "لنز",
    "lens size": "اندازه لنز",
    "lens type": "نوع لنز",
    "library": "کتابخانه",
    "license terms": "شرایط مجوز",
    "link aggregation": "تجمیع لینک",
    "load balancing": "متعادل‌سازی بار",
    "log export": "برون‌بری گزارش",
    "logging": "ثبت رویداد",
    "lom": "LoM",
    "ltd": "LTO",
    "mac address table": "جدول نشانی MAC",
    "magazine": "پرکننده نوار",
    "maintenance": "نگهداری",
    "management interface": "رابط مدیریت",
    "management ports": "پورت‌های مدیریت",
    "management software": "نرم‌افزار مدیریت",
    "manufacturer": "تولیدکننده",
    "manufacturing": "تولید",
    "max": "حداکثر",
    "max displays": "حداکثر نمایشگر",
    "maximum capacity": "حداکثر ظرفیت",
    "memory bandwidth": "پهنای باند حافظه",
    "memory clock": "فرکانس حافظه",
    "memory clock speed": "فرکانس حافظه",
    "memory features": "ویژگی‌های حافظه",
    "memory installed": "حافظه نصب‌شده",
    "memory protection": "حفاظت از حافظه",
    "memory size": "حجم حافظه",
    "memory slots quantity": "تعداد اسلات حافظه",
    "memory type": "نوع حافظه",
    "microphone": "میکروفون",
    "minimum order quantity": "حداقل مقدار سفارش",
    "model": "مدل",
    "model no.": "شماره مدل",
    "model number": "شماره مدل",
    "model year": "سال مدل",
    "monitor support": "پشتیبانی مانیتور",
    "monitoring software": "نرم‌افزار پایش",
    "motion detection": "تشخیص حرکت",
    "motion sensitivity": "حساسیت تشخیص حرکت",
    "mouse included": "ماوس همراه",
    "mstp": "MSTP",
    "mtbf": "MTBF",
    "nat": "NAT",
    "network adapter": "آداپتور شبکه",
    "network card": "کارت شبکه",
    "network interface": "رابط شبکه",
    "network interfaces": "رابط‌های شبکه",
    "network ports": "پورت‌های شبکه",
    "networking": "قابلیت‌های شبکه",
    "night vision": "دید در شب",
    "night vision distance": "برد دید در شب",
    "no.": "شماره",
    "noise level": "تراز نویز",
    "noise reduction": "کاهش نویز",
    "northbridge": "چیپ‌ست شمالی",
    "number of disks": "تعداد دیسک‌ها",
    "number of drive bays": "تعداد جایگاه درایو",
    "number of fans": "تعداد فن‌ها",
    "number of hard disks": "تعداد هارد دیسک‌ها",
    "number of hd": "تعداد هارد دیسک",
    "number of hdds": "تعداد هارد دیسک‌ها",
    "number of ports": "تعداد پورت",
    "number of power supplies": "تعداد منابع تغذیه",
    "number of processors": "تعداد پردازنده‌ها",
    "number of users": "تعداد کاربران",
    "numeric keypad": "بخش عددی",
    "odm": "ODM",
    "oem": "OEM",
    "oem-ready": "آماده برای OEM",
    "operating humidity": "رطوبت کاری",
    "operating system": "سیستم‌عامل",
    "operating system version": "نسخه سیستم‌عامل",
    "operating systems supported": "سیستم‌عامل‌های پشتیبانی‌شده",
    "operating temperature": "دمای کاری",
    "operating temperature range": "بازه دمای کاری",
    "optical power budget": "بودجه توان نوری",
    "origin": "مبدأ",
    "os support": "پشتیبانی سیستم‌عامل",
    "outer diameter": "قطر بیرونی",
    "outer jacket": "پوشش بیرونی",
    "output current": "جریان خروجی",
    "output power": "توان خروجی",
    "output voltage": "ولتاژ خروجی",
    "outputs": "خروجی‌ها",
    "p/n": "کد قطعه",
    "package includes": "محتویات بسته",
    "package size": "اندازه بسته‌بندی",
    "package weight": "وزن با بسته‌بندی",
    "packet buffer": "بافر بسته",
    "packet forwarding rate": "نرخ فرواردینگ بسته",
    "packing list": "فهرست بسته‌بندی",
    "part no.": "شماره قطعه",
    "part number": "شماره قطعه",
    "payment terms": "شرایط پرداخت",
    "pcie lanes": "خطوط PCIe",
    "pcie riser": "ریزر PCIe",
    "pcie version": "نسخه PCIe",
    "performance": "کارایی",
    "performance data": "داده‌های عملکردی",
    "place of origin": "کشور سازنده",
    "platform": "پلتفرم",
    "plug and play": "اتصال بدون پیکربندی",
    "plug-and-play": "اتصال بدون پیکربندی",
    "poe budget": "بودجه PoE",
    "poe ports": "پورت‌های PoE",
    "poe power": "توان PoE",
    "port": "پورت",
    "port number": "شماره پورت",
    "ports": "پورت‌ها",
    "power consumption": "مصرف برق",
    "power consumption typical": "مصرف نوعی",
    "power cord": "کابل برق",
    "power cords": "کابل‌های برق",
    "power factor": "ضریب توان",
    "power input": "ورودی تغذیه",
    "power supply model": "مدل منبع تغذیه",
    "power supply redundancy": "افزونگی منابع تغذیه",
    "power supply redundant": "افزونگی منابع تغذیه",
    "power supply wattage": "توان منبع تغذیه",
    "pre/post alarm recording": "ضبط پیش/پس از هشدار",
    "privacy mask": "ماسک حریم خصوصی",
    "privacy masking": "ماسک حریم خصوصی",
    "processor base frequency": "فرکانس پایه پردازنده",
    "processor core available": "تعداد هسته در دسترس پردازنده",
    "processor count": "تعداد پردازنده‌ها",
    "processor family": "خانواده پردازنده",
    "processor model": "مدل پردازنده",
    "product model": "مدل محصول",
    "product name": "نام محصول",
    "protocol": "پروتکل",
    "protocols": "پروتکل‌ها",
    "psu": "منبع تغذیه",
    "qos": "QoS",
    "qos policy": "سیاست QoS",
    "qsfp28 ports": "پورت‌های QSFP28",
    "rack rails": "ریل رک",
    "raid controller": "کنترلر RAID",
    "raid level": "سطح RAID",
    "raid levels": "سطوح RAID",
    "raid support": "پشتیبانی از RAID",
    "rated current": "جریان نامی",
    "rated power": "توان نامی",
    "rated voltage": "ولتاژ نامی",
    "raw capacity": "ظرفیت خام",
    "rear": "پنل عقب",
    "rear i/o": "پورت‌های ورودی/خروجی عقب",
    "recording": "ضبط",
    "recording mode": "حالت ضبط",
    "recycled": "بازیافت‌شده",
    "redundancy": "افزونگی",
    "regulatory": "الزامات نظارتی",
    "reliability": "پایایی",
    "replication": "تکثیر",
    "reporting": "گزارش‌گیری",
    "resolution": "رزولوشن",
    "rest api": "REST API",
    "restore": "بازیابی",
    "return loss": "افت بازتاب",
    "rj45 ports": "پورت‌های RJ45",
    "route": "مسیر",
    "routing table": "جدول مسیریابی",
    "rstp": "RSTP",
    "rx power": "توان گیرنده",
    "rx sensitivity": "حساسیت گیرنده",
    "safety": "ایمنی",
    "sample order": "سفارش نمونه",
    "sata connectors": "کانکتورهای SATA",
    "scalability": "مقیاس‌پذیری",
    "scalable": "مقیاس‌پذیر",
    "scheduled recording": "ضبط زمان‌بندی‌شده",
    "sensor size": "اندازه سنسور",
    "serial number": "شماره سریال",
    "server model": "مدل سرور",
    "server type": "نوع سرور",
    "session table": "جدول نشست",
    "sessions": "نشست‌ها",
    "setup": "راه‌اندازی",
    "sfp ports": "پورت‌های SFP",
    "sfp+ ports": "پورت‌های SFP+",
    "sfp28 ports": "پورت‌های SFP28",
    "shipping cost": "هزینه ارسال",
    "slots": "اسلات",
    "snapshot": "اسنپ‌شات",
    "snapshot support": "پشتیبانی اسنپ‌شات",
    "snmp": "SNMP",
    "socket": "سوکت",
    "socket type": "نوع سوکت",
    "software support": "پشتیبانی نرم‌افزاری",
    "southbridge": "چیپ‌ست جنوبی",
    "spare parts": "قطعات یدکی",
    "speaker": "بلندگو",
    "specifications": "مشخصات",
    "spectral width": "پهنای طیفی",
    "ssh": "SSH",
    "ssl": "SSL",
    "ssl vpn": "SSL VPN",
    "stackable": "استک‌پذیر",
    "stacking": "استک",
    "standard": "استاندارد",
    "standards": "استانداردها",
    "standby power": "مصرف در حالت آماده",
    "storage": "ذخیره‌سازی",
    "storage controller": "کنترلر ذخیره‌سازی",
    "storage media": "رسانه ذخیره‌سازی",
    "storage temperature": "دمای نگهداری",
    "stp": "STP",
    "subnet": "زیرشبکه",
    "subscription term": "مدت اشتراک",
    "supplier": "تأمین‌کننده",
    "supply ability": "توان تأمین",
    "support": "پشتیبانی",
    "support service": "پشتیبانی سرویس",
    "supported features": "قابلیت‌های پشتیبانی‌شده",
    "supported operating systems": "سیستم‌عامل‌های پشتیبانی‌شده",
    "supported protocols": "پروتکل‌های پشتیبانی‌شده",
    "switching capacity": "ظرفیت سوییچینگ",
    "system fan": "فن سیستم",
    "tape capacity": "ظرفیت هر نوار",
    "tape drive": "درایو نوار مغناطیسی",
    "tape drives": "درایوهای نوار مغناطیسی",
    "tape library": "کتابخانه نوار مغناطیسی",
    "tape speed": "سرعت نوار",
    "tdp": "TDP",
    "telnet": "Telnet",
    "temperature": "دمای کاری",
    "temperature range": "بازه دمایی",
    "tension": "کشش",
    "thin provisioning": "تخصیص نازک",
    "thread": "تعداد رشته",
    "threat protection": "حفاظت در برابر تهدید",
    "throughput": "توان عبوری",
    "trade name": "نام تجاری",
    "training": "آموزش",
    "transmission distance": "برد انتقال",
    "transmission speed": "سرعت انتقال",
    "trial software": "نرم‌افزار آزمایشی",
    "trunk": "Trunk",
    "trunk port": "پورت trunk",
    "turbo frequency": "فرکانس توربو",
    "tx power": "توان فرستنده",
    "type of ports": "نوع پورت‌ها",
    "typical power consumption": "مصرف نوعی",
    "universal input": "ورودی یونiversal",
    "unreadable": "نوارهای غیرقابل خواندن",
    "upgrade": "ارتقا",
    "uplink ports": "پورت‌های آپ‌لینک",
    "ups": "UPS",
    "url filtering": "فیلتر URL",
    "usable capacity": "ظرفیت قابل استفاده",
    "usb": "USB",
    "usb ports": "پورت‌های USB",
    "use": "کاربرد",
    "user count": "تعداد کاربران",
    "vandal proof": "ضد تخریب",
    "vbr": "VBR",
    "video card": "کارت گرافیک",
    "video format": "قالب ویدیو",
    "video resolution": "رزولوشن ویدیو",
    "virtual ip": "IP مجازی",
    "virtual router": "مسیریاب مجازی",
    "vlan": "VLAN",
    "vlan id": "شناسه VLAN",
    "voltage": "ولتاژ",
    "vpn": "VPN",
    "wan": "WAN",
    "warranty": "گارانتی",
    "warranty period": "مدت گارانتی",
    "warranty standard statement": "شرایط استاندارد گارانتی",
    "warranty terms": "شرایط گارانتی",
    "warranty years": "سال گارانتی",
    "wavelength": "طول موج",
    "wdr": "WDR",
    "weatherproof": "مقاوم در برابر شرایط جوی",
    "web interface": "رابط وب",
    "webcam": "وب‌کم",
    "weight": "وزن",
    "weight with stand": "وزن با پایه",
    "wholesaler": "عمده‌فروش",
    "wi-fi standard": "استاندارد Wi-Fi",
    "wide dynamic range": "دینامیک رنج گسترده",
    "wifi": "Wi-Fi",
    "wired keyboard": "صفحه‌کلید سیمی",
    "wireless keyboard": "صفحه‌کلید بی‌سیم",
    "wireless mouse": "ماوس بی‌سیم",
    "wlan": "WLAN",
    "writable": "قابل نوشتن",
    },
}

for _lang in ("ru", "fa"):
    for _k, _v in LABEL_EXTRA[_lang].items():
        LABEL[_lang].setdefault(_k, _v)


# =====================================================================
# 2. Localised body copy — shared parts
# =====================================================================
LEAD = {
    "ru": ("{name} — {cat_gen} от Axirack, B2B-поставщика ИТ-оборудования из Пекина. "
           "Позиция относится к категории «{cat}» и поставляется оптовым покупателям, "
           "системным интеграторам и сборщикам оборудования по всему миру. Ниже — "
           "технические параметры, типовые конфигурации и области применения."),
    "fa": ("{name} — {cat} از Axirack، صادرکننده سخت‌افزار IT در قالب B2B از پکن. "
           "این محصول در دسته «{cat}» قرار می‌گیرد و برای خرید عمده، یکپارچه‌سازی "
           "و مونتاژ سامانه در سراسر جهان عرضه می‌شود. در ادامه مشخصات فنی، "
           "پیکربندی‌های متداول و کاربردهای آن آمده است."),
}

SUPPLY = {
    "ru": ("Поставка ведётся на B2B-условиях: конфигурация и минимальный объём заказа "
           "фиксируются в коммерческом предложении, а срок и стоимость доставки "
           "рассчитываются под пункт назначения и объём партии. Гарантия соответствует "
           "условиям производителя заказанной позиции и указывается в договоре."),
    "fa": ("تأمین تحت شرایط B2B انجام می‌شود: کانفیگوراسیون نهایی و حداقل مقدار سفارش "
           "در پیشنهاد قیمت ثبت می‌گردد و زمان و هزینه ارسال بر اساس مقصد و حجم سفارش "
           "محاسبه می‌شود. گارانتی مطابق شرایط سازنده اصلی قطعه سفارش‌شده است و به‌صورت "
           "مکتوب در قرارداد درج می‌شود."),
}

# The unit note lives in site_content.UI so that all three languages keep one
# single source of truth for the shared UI strings.
def spec_units_note(lang):
    return C.UI[lang]["body_units"]


# Russian needs the category in the genitive case; Persian does not.
CAT_GEN_RU = {
    "optical-transceivers": "Оптических трансиверов",
    "dac-aoc-cables": "Кабелей DAC и AOC",
    "fiber-switches": "Коммутаторов с оптическими портами",
    "enterprise-switches": "Корпоративных коммутаторов",
    "network-security": "Средств сетевой безопасности и балансировки",
    "cabling": "Структурированных кабельных систем",
    "servers": "Серверов",
    "gpu": "Видеокарт и систем ИИ-ускорения",
    "storage": "Систем хранения данных",
    "tape-library": "Ленточных библиотек",
    "server-parts": "Комплектующих для серверов",
    "pc": "ПК и рабочих станций",
    "surveillance": "Оборудования видеонаблюдения",
}


# =====================================================================
# 3. Per-category localised copy (13 product lines)
# =====================================================================
# "feat" entries: (fact key, ru label, ru clause, fa label, fa clause)
#   the clause completes "label: value — clause".
# "cfg" entries: typical configurations, already fully localised.
# "app": paragraph with the typical application areas.
CAT_BODY = {
    "servers": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("form_factor", "Форм-фактор", "— стойковый корпус для установки в 19-дюймовую стойку"),
                ("cpu", "Процессоры", "— расширяются без замены системной платы"),
                ("memory", "Оперативная память", "— ECC RDIMM под стабильную работу под нагрузкой"),
                ("drives", "Дисковая подсистема", "— поддерживает горячую замену накопителей"),
                ("gpu", "GPU-ускорение", "— для инференса и обучения моделей"),
                ("network", "Сетевые порты", "— для встраивания в существующую инфраструктуру"),
                ("psu", "Блок питания", "— с резервированием и горячей заменой"),
                ("raid", "RAID-контроллер", "— для отказоустойчивых массивов"),
                ("management", "Управление", "— удалённый мониторинг и консоль администратора"),
                ("warranty", "Гарантия", "— по условиям производителя комплектующих"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Масштабирование вверх: увеличение числа ядер и объёма памяти под консолидацию виртуальных машин.",
                "Ускорение на GPU: вычислительные модули NVIDIA для инференса и обучения моделей.",
                "Гибкая дисковая подсистема: комбинация NVMe, SAS и SATA с разным уровнем отказоустойчивости.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Конфигурации этого класса применяются для виртуализации и консолидации инфраструктуры, "
                    "корпоративных баз данных и учётных систем, пулов виртуальных рабочих столов, "
                    "файловых и объектных хранилищ, а также как вычислительный узел ИИ-конвейеров."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("form_factor", "فرم‌فاکتور", "— بدنه رک‌مونت برای نصب در رک ۱۹ اینچ"),
                ("cpu", "پردازنده‌ها", "— قابل ارتقا بدون تعویض مادربرد"),
                ("memory", "حافظه", "— نوع ECC RDIMM برای پایداری در بار کاری سنگین"),
                ("drives", "زیرسیستم دیسک", "— با پشتیبانی از تعویض گرم درایوها"),
                ("gpu", "شتاب‌دهنده GPU", "— برای اینفرنس و آموزش مدل"),
                ("network", "پورت‌های شبکه", "— برای اتصال به زیرساخت موجود"),
                ("psu", "منبع تغذیه", "— با افزونگی و تعویض گرم"),
                ("raid", "کنترلر RAID", "— برای آرایه‌های مقاوم در برابر خرابی"),
                ("management", "مدیریت", "— پایش از راه دور و کنسول مدیریتی"),
                ("warranty", "گارانتی", "— طبق شرایط سازنده اصلی قطعات"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "مقیاس‌پذیری: افزایش تعداد هسته و ظرفیت حافظه برای یکپارچه‌سازی ماشین‌های مجازی.",
                "شتاب GPU: ماژول‌های محاسباتی NVIDIA برای اینفرنس و آموزش مدل.",
                "زیرسیستم دیسک انعطاف‌پذیر: ترکیب NVMe، SAS و SATA با سطوح مختلف مقاومت در برابر خرابی.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این پیکربندی‌ها برای مجازی‌سازی و یکپارچه‌سازی زیرساخت، پایگاه‌های داده سازمانی "
                    "و سامانه‌های حسابداری، استخر میزکارهای مجازی، ذخیره‌سازی فایل و اشیا و همچنین "
                    "به‌عنوان گره پردازشی خط لوله‌های هوش مصنوعی به کار می‌روند."),
        },
    },
    "gpu": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("gpu", "Видеокарта", "— отдельный ускоритель для вычислений и графики"),
                ("gpu_count", "Количество ускорителей", "— в одном корпусе"),
                ("video_memory", "Объём видеопамяти", "— для больших моделей и текстур"),
                ("cpu", "Процессор", "— для подготовки данных и обслуживания задач"),
                ("memory", "Оперативная память", "— под промежуточные буферы и загрузку весов"),
                ("form_factor", "Форм-фактор", "— под установку в стойку или в корпус рабочей станции"),
                ("psu", "Блок питания", "— с запасом по мощности для ускорителей"),
                ("network", "Сетевые интерфейсы", "— для сбора и выдачи результатов"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Инференс: ускоритель с большим объёмом видеопамяти для обслуживания запросов к моделям.",
                "Обучение: несколько ускорителей с высокой пропускной способностью шины и быстрым обменом данными.",
                "Виртуализация графики: переназначение ускорителя между виртуальными рабочими столами.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Модули применяются в контуре инференса и обучения моделей, в вычислительной химии и "
                    "CAE-моделировании, в обработке изображений и видео, в научных расчётах и в "
                    "облачной игре, где требуется локальный аппаратный ускоритель."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("gpu", "کارت گرافیک", "— شتاب‌دهنده مجزا برای محاسبات و گرافیک"),
                ("gpu_count", "تعداد شتاب‌دهنده", "— در یک شاسی"),
                ("video_memory", "ظرفیت حافظه گرافیکی", "— برای مدل‌ها و بافت‌های بزرگ"),
                ("cpu", "پردازنده", "— برای آماده‌سازی داده و مدیریت وظایف"),
                ("memory", "حافظه", "— برای بافرهای میانی و بارگذاری وزن‌ها"),
                ("form_factor", "فرم‌فاکتور", "— برای نصب در رک یا در کیس ایستگاه کاری"),
                ("psu", "منبع تغذیه", "— با توان کافی برای شتاب‌دهنده‌ها"),
                ("network", "رابط‌های شبکه", "— برای جمع‌آوری و ارسال خروجی"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "اینفرنس: شتاب‌دهنده با حافظه گرافیکی بزرگ برای پاسخ‌گویی به درخواست مدل‌ها.",
                "آموزش: چند شتاب‌دهنده با پهنای باند بالای باس و نرخ تبادل داده سریع.",
                "مجازی‌سازی گرافیک: تخصیص یک شتاب‌دهنده بین چند میزکار مجازی.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این ماژول‌ها در حلقه اینفرنس و آموزش مدل، شیمی محاسباتی و شبیه‌سازی CAE، "
                    "پردازش تصویر و ویدیو، محاسبات علمی و بازی ابری به کار می‌روند؛ "
                    "جایی که شتاب‌دهنده سخت‌افزاری محلی لازم است."),
        },
    },
    "storage": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("form_factor", "Форм-фактор", "— стойковый корпус для установки в 19-дюймовую стойку"),
                ("cpu", "Процессор", "— для работы контроллеров и протоколов"),
                ("memory", "Оперативная память", "— под кэш и метаданные"),
                ("drives", "Количество накопителей", "— под полки и корзины для дисков"),
                ("raid", "RAID-контроллер", "— для отказоустойчивых томов и ускорения ввода-вывода"),
                ("capacity", "Полезная ёмкость", "— после учёта избыточности и служебных областей"),
                ("network", "Сетевые порты", "— для подключения к серверам и СХД клиентов"),
                ("expansion", "Расширение", "— полки расширения подключаются без остановки сервиса"),
                ("warranty", "Гарантия", "— по условиям производителя накопителей и контроллеров"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "All-flash: твердотельные накопители NVMe — максимальная производительность на операциях ввода-вывода.",
                "Гибридная конфигурация: SSD для горячих данных и HDD для холодных объёмов.",
                "Резервирование узлов: второй контроллер и расширение по сети — для непрерывности работы сервиса.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Системы хранения применяются как центральные хранилища для виртуализации и баз данных, "
                    "как файловые и объектные хранилища с протоколами NFS и S3, как архивы резервных копий "
                    "и как целевые системы для потоков видеоаналитики."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("form_factor", "فرم‌فاکتور", "— بدنه رک‌مونت برای نصب در رک ۱۹ اینچ"),
                ("cpu", "پردازنده", "— برای اجرای کنترلرها و پروتکل‌ها"),
                ("memory", "حافظه", "— برای کش و فراداده"),
                ("drives", "تعداد درایوها", "— متناسب با تعداد کیج‌ها و شکاف‌های درایو"),
                ("raid", "کنترلر RAID", "— برای حجم‌های مقاوم و تسریع I/O"),
                ("capacity", "ظرفیت قابل استفاده", "— پس از کسر افزونگی و فضای سرویس"),
                ("network", "پورت‌های شبکه", "— برای اتصال به سرورها و ذخیره‌سازهای مشتری"),
                ("expansion", "توسعه", "— اتصال شاسی توسعه بدون توقف سرویس"),
                ("warranty", "گارانتی", "— طبق شرایط سازنده درایوها و کنترلرها"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "تمام‌فلش: درایوهای SSD از نوع NVMe — بیشترین کارایی در عملیات ورودی و خروجی داده.",
                "ترکیبی: SSD برای داده‌های پرتردد و HDD برای حجم‌های سرد.",
                "افزونگی نود: کنترلر دوم و توسعه از راه شبکه — برای تداوم سرویس.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("سامانه‌های ذخیره‌سازی به‌عنوان ذخیره‌ساز مرکزی مجازی‌سازی و پایگاه داده، "
                    "ذخیره‌ساز فایل و اشیا با پروتکل‌های NFS و S3، آرشیو پشتیبان‌گیری و همچنین "
                    "سامانه مقصد برای جریان‌های تحلیل ویدیو استفاده می‌شوند."),
        },
    },
    "tape-library": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("library", "Библиотека", "— автоматический выбор кассеты по штрих-коду"),
                ("slots", "Число слотов", "— для кассет в автономном режиме"),
                ("drives", "Ленточные приводы", "— число одновременно работающих приводов"),
                ("capacity", "Сырая ёмкость", "— на полной загрузке носителей"),
                ("interface", "Интерфейс", "— подключение к серверу и системе управления резервным копированием"),
                ("form_factor", "Форм-фактор", "— стойковый корпус"),
                ("management", "Управление", "— журнал операций, диагностика приводов и носителей"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Одиночная библиотека: один привод — для локального резервного копирования на площадке.",
                "Два привода с разделением нагрузки: параллельная запись и восстановление.",
                "Автоматическое разгрузка: робот-манипулятор переносит кассеты между слотами и приводами.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Библиотеки применяются для долговременного хранения резервных копий, архивирования "
                    "неструктурированных данных, соблюдения сроков хранения и переноса данных между "
                    "площадками с низкой стоимостью хранения."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("library", "کتابخانه", "— انتخاب خودکار نوار مغناطیسی بر اساس بارکد"),
                ("slots", "تعداد اسلات", "— برای نگهداری نوارها در حالت خودکار"),
                ("drives", "درایوهای نوار مغناطیسی", "— تعداد درایوهای فعال هم‌زمان"),
                ("capacity", "ظرفیت خام", "— با پرشدن کامل رسانه‌ها"),
                ("interface", "رابط", "— اتصال به سرور و سامانه مدیریت پشتیبان‌گیری"),
                ("form_factor", "فرم‌فاکتور", "— بدنه رک‌مونت"),
                ("management", "مدیریت", "— گزارش عملیات، عیب‌یابی درایو و رسانه"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "کتابخانه تک‌درایو: یک درایو — برای پشتیبان‌گیری محلی در سایت.",
                "دو درایو با تفکیک بار: نوشتن و بازیابی به‌صورت موازی.",
                "خودکارسازی جابه‌جایی: بازوی رباتیک نوارها را بین اسلات‌ها و درایوها جابه‌جا می‌کند.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("کتابخانه‌ها برای نگهداری بلندمدت نسخه‌های پشتیبان، بایگانی داده‌های غیرساخت‌یافته، "
                    "رعایت الزامات نگهداری اسناد و انتقال داده میان سایت‌هایی با هزینه نگهداری پایین "
                    "به کار می‌روند."),
        },
    },
    "optical-transceivers": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("form_factor", "Форм-фактор", "— модульный интерфейс для коммутатора, маршрутизатора или сервера"),
                ("speed", "Скорость", "— на канал, определяет класс порта"),
                ("wavelength", "Длина волны", "— рабочий диапазон оптической линии"),
                ("reach", "Дальность", "— тип оптоволокна и расстояние до следующего узла"),
                ("connector", "Разъём", "— тип оптического коннектора на лицевой панели"),
                ("compatibility", "Совместимость", "— по кодировке под бренд и модель оборудования"),
                ("tx", "Мощность передатчика", "— бюджет линии при выбранной длине волны"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Короткая дистанция: многомодовое волокно и излучатель 850 нм для стоек и кампусов.",
                "Длинная дистанция: одномодовое волокно и излучатель 1310 нм для межзданиевых линий.",
                "Агрегированные каналы: несколько оптических каналов в одном модуле для высокоскоростных линков.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Модули применяются для связи коммутаторов уровня доступа и ядра, для связи "
                    "маршрутизаторов и межсетевых экранов, для подключения серверов к Fabric, "
                    "а также для замены вышедших из строя модулей без замены оборудования."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("form_factor", "فرم‌فاکتور", "— ماژول قابل نصب روی سوییچ، روتر یا سرور"),
                ("speed", "سرعت", "— به ازای هر کانال، تعیین‌کننده کلاس پورت"),
                ("wavelength", "طول موج", "— بازه کاری خط نوری"),
                ("reach", "برد", "— نوع فیبر نوری و فاصله تا گره بعدی"),
                ("connector", "کانکتور", "— نوع کانکتور نوری روی پنل"),
                ("compatibility", "سازگاری", "— بر اساس کدگذاری با برند و مدل دستگاه"),
                ("tx", "توان فرستنده", "— بودجه خط در طول موج انتخابی"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "برد کوتاه: فیبر چندمد و فرستنده ۸۵۰ نانومتر برای داخل رک و ساختمان.",
                "برد بلند: فیبر تک‌مد و فرستنده ۱۳۱۰ نانومتر برای لینک‌های بین ساختمانی.",
                "کانال‌های تجمیعی: چند کانال نوری در یک ماژول برای لینک‌های پرسرعت.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این ماژول‌ها برای اتصال سوییچ‌های لایه دسترسی و هسته، اتصال روترها و فایروال‌ها، "
                    "اتصال سرورها به Fabric و جایگزینی ماژول‌های معیوب بدون تعویض دستگاه استفاده می‌شوند."),
        },
    },
    "dac-aoc-cables": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("type", "Тип кабеля", "— пассивный медный или активный оптический"),
                ("speed", "Скорость", "— пропускная способность канала"),
                ("length", "Длина", "— расстояние между портами в стойке"),
                ("connector", "Разъёмы", "— тип и комбинация интерфейсов на обоих концах"),
                ("compatibility", "Совместимость", "— под конкретные модели коммутаторов и адаптеров"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "DAC: медный кабель для коротких линий внутри и между стойками, без преобразования сигнала.",
                "AOC: активный оптический кабель для расстояний, где медный вариант уже не подходит.",
                "Breakout: кабель с разветвлением на несколько каналов для высокоскоростных портов.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Кабели применяются для соединения коммутаторов, серверов и адаптеров внутри "
                    "машинного зала, для стендов и лабораторий, а также для замены штатных кабелей "
                    "в серверной инфраструктуре."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("type", "نوع کابل", "— مسی پسیو یا نوری فعال"),
                ("speed", "سرعت", "— ظرفیت کانال"),
                ("length", "طول", "— فاصله بین دو پورت در رک"),
                ("connector", "کانکتورها", "— نوع و ترکیب رابط‌ها در دو سر کابل"),
                ("compatibility", "سازگاری", "— برای مدل‌های مشخص سوییچ و آداپتور"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "DAC: کابل مسی برای لینک‌های کوتاه داخل و بین رک‌ها، بدون تبدیل سیگنال.",
                "AOC: کابل نوری فعال برای فاصله‌هایی که گزینه مسی دیگر پاسخگو نیست.",
                "بریک‌اوت: کابل با انشعاب چند کانال برای پورت‌های پرسرعت.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این کابل‌ها برای اتصال سوییچ، سرور و آداپتور در داخل اتاق سرور، برای بسترهای "
                    "آزمایشگاهی و همچنین جایگزینی کابل‌های اصلی در زیرساخت سرور به کار می‌روند."),
        },
    },
    "fiber-switches": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("ports", "Порты", "— количество оптических портов и их тип"),
                ("speed", "Скорость", "— на порт, определяет класс коммутатора"),
                ("switching", "Коммутирующая ёмкость", "— пропускная способность внутренней шины"),
                ("vlan", "VLAN", "— изоляция трафиков и сегментация сети"),
                ("management", "Управление", "— CLI, SNMP и веб-интерфейс с аутентификацией"),
                ("form_factor", "Форм-фактор", "— стойковый корпус 1U для телеком-шкафа"),
                ("poe", "Питание", "— резервное питание на портах и контроль отказа"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Доступ: коммутатор уровня доступа для подключения оптических терминалов.",
                "Агрегация: магистральный порт 40G или 100G для связывания уровней сети.",
                "Резервное питание: два ввода питания с горячей заменой для непрерывности сервиса.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Коммутаторы применяются для построения уровня доступа и агрегации в сети "
                    "предприятия и оператора связи, для связывания стоек машинного зала, "
                    "а также как транспорт для трафика Fabric и систем хранения."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("ports", "پورت‌ها", "— تعداد و نوع پورت‌های نوری"),
                ("speed", "سرعت", "— به ازای هر پورت، تعیین‌کننده کلاس سوییچ"),
                ("switching", "ظرفیت سوییچینگ", "— پهنای باند باس داخلی"),
                ("vlan", "VLAN", "— جداسازی ترافیک و بخش‌بندی شبکه"),
                ("management", "مدیریت", "— CLI، SNMP و رابط وب با احراز هویت"),
                ("form_factor", "فرم‌فاکتور", "— بدنه ۱U رک‌مونت برای رک مخابراتی"),
                ("poe", "تغذیه", "— تغذیه رزرو روی پورت‌ها و کنترل خطا"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "دسترسی: سوییچ لایه دسترسی برای اتصال پایانه‌های نوری.",
                "تجمیع: پورت ۴۰G یا ۱۰۰G برای اتصال لایه‌های شبکه.",
                "تغذیه رزرو: دو ورودی تغذیه با تعویض گرم برای تداوم سرویس.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این سوییچ‌ها برای ساخت لایه دسترسی و تجمیع در شبکه سازمان و اپراتور، "
                    "اتصال رک‌های اتاق سرور و به‌عنوان بستر حمل ترافیک Fabric و سامانه‌های "
                    "ذخیره‌سازی استفاده می‌شوند."),
        },
    },
    "enterprise-switches": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("ports", "Порты", "— количество и тип портов доступа и аплинков"),
                ("speed", "Скорость", "— на порт, включая варианты 10G, 25G, 40G и 100G"),
                ("switching", "Коммутирующая ёмкость", "— для агрегированного трафика"),
                ("vlan", "VLAN", "— сегментация и изоляция трафиков"),
                ("security", "Безопасность", "— списки доступа, аутентификация и защита control plane"),
                ("management", "Управление", "— CLI, SNMP, REST API и веб-консоль"),
                ("redundancy", "Резервирование", "— стек, резервирование блоков питания и вентиляторов"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Доступ: коммутатор для подключения пользователей, телефонов и точек доступа.",
                "Ядро: магистральные порты 100G с большим числом владельцев для агрегации трафика.",
                "Стек: два коммутатора в едином логическом устройстве с общим управлением.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Коммутаторы применяются как корпоративное ядро сети, в подразделениях и "
                    "производственных площадках, для подключения серверного и хранилищного "
                    "оборудования, а также в сетях с требованиями к отказоустойчивости."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("ports", "پورت‌ها", "— تعداد و نوع پورت‌های دسترسی و آپ‌لینک"),
                ("speed", "سرعت", "— به ازای هر پورت، شامل ۱۰G، ۲۵G، ۴۰G و ۱۰۰G"),
                ("switching", "ظرفیت سوییچینگ", "— برای ترافیک تجمیعی"),
                ("vlan", "VLAN", "— بخش‌بندی و جداسازی ترافیک"),
                ("security", "امنیت", "— لیست‌های دسترسی، احراز هویت و حفاظت control plane"),
                ("management", "مدیریت", "— CLI، SNMP، REST API و کنسول وب"),
                ("redundancy", "افزونگی", "— استک، افزونگی منابع تغذیه و فن‌ها"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "دسترسی: سوییچ برای اتصال کاربران، تلفن‌ها و نقاط دسترسی.",
                "هسته: پورت‌های ۱۰۰G با تعداد زیاد کارت برای تجمیع ترافیک.",
                "استک: دو سوییچ به‌عنوان یک دستگاه منطقی با مدیریت مشترک.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این سوییچ‌ها به‌عنوان هسته شبکه سازمان، در شعب و سایت‌های تولیدی، برای اتصال "
                    "تجهیزات سرور و ذخیره‌سازی و همچنین در شبکه‌هایی با الزام تداوم کار "
                    "به کار می‌روند."),
        },
    },
    "network-security": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("throughput", "Пропускная способность", "— измеренная на типовом наборе правил"),
                ("ports", "Порты", "— 10G/25G/40G для трафика инспекции"),
                ("security", "Функции безопасности", "— межсетевой экран, IPS и контроль приложений"),
                ("vlan", "Сегментация", "— изоляция сегментов и политики между ними"),
                ("management", "Управление", "— централизованная политика и журналы событий"),
                ("form_factor", "Форм-фактор", "— стойковый корпус или форм-фактор 1U/2U"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Периметр: межсетевой экран на границе сети с двумя резервными узлами.",
                "Центр обработки данных: инспекция трафика между сегментами с высокой пропускной способностью.",
                "Ускорение SSL: выделенные ресурсы для расшифровки и проверки зашифрованного трафика.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Оборудование применяется для защиты периметра сети и дата-центра, для разграничения "
                    "доступа между сегментами, для защиты веб-приложений и API, а также в схемах "
                    "балансировки нагрузки перед пулами серверов."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("throughput", "توان عبوری", "— اندازه‌گیری‌شده روی مجموعه قواعد نمونه"),
                ("ports", "پورت‌ها", "— ۱۰G/۲۵G/۴۰G برای ترافیک بازرسی"),
                ("security", "قابلیت‌های امنیتی", "— فایروال، IPS و کنترل نرم‌افزارها"),
                ("vlan", "بخش‌بندی", "— جداسازی سگمنت‌ها و سیاست بین آن‌ها"),
                ("management", "مدیریت", "— سیاست متمرکز و گزارش رویدادها"),
                ("form_factor", "فرم‌فاکتور", "— بدنه رک‌مونت یا فرم‌فاکتور ۱U/۲U"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "پیرامون: فایروال در مرز شبکه با دو نود رزرو.",
                "مرکز داده: بازرسی ترافیک میان سگمنت‌ها با توان عبوری بالا.",
                "شتاب SSL: منابع اختصاصی برای رمزگشایی و بررسی ترافیک رمزگذاری‌شده.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این تجهیزات برای حفاظت از پیرامون شبکه و مرکز داده، تفکیک دسترسی بین "
                    "سگمنت‌ها، حفاظت از وب‌اپلیکیشن و API و همچنین در معماری متعادل‌سازی بار "
                    "پیش از استخر سرورها استفاده می‌شوند."),
        },
    },
    "cabling": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("type", "Категория кабеля", "— категория и экранирование"),
                ("length", "Длина", "— в бухте или в метрах погонных"),
                ("connector", "Разъёмы", "— RJ45, LC или другой тип"),
                ("compatibility", "Совместимость", "— со стандартами каналов и оборудованием"),
                ("installation", "Монтаж", "— подходит для кабельных каналов и стоек"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Магистраль: высокоскоростные кабели между этажами и зданиями.",
                "Рабочее место: патч-корд и розетка для подключения оборудования пользователя.",
                "Плотная укладка: кабели с уменьшенным диаметром для ограниченных стоек.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Продукция применяется для построения структурированной кабельной системы офиса, "
                    "склада и производства, для подключения серверных и сетевых шкафов, а также "
                    "для модернизации существующих кабельных трасс."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("type", "دسته کابل", "— رده و شیلدینگ"),
                ("length", "طول", "— به‌صورت حلقه یا متر طولی"),
                ("connector", "کانکتورها", "— RJ45، LC یا نوع دیگر"),
                ("compatibility", "سازگاری", "— با استاندارد کانال و تجهیزات"),
                ("installation", "نصب", "— مناسب کانال کابل و رک"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "بک‌بون: کابل پرسرعت بین طبقات و ساختمان‌ها.",
                "ایستگاه کاری: پچ‌کورد و سوکت برای اتصال تجهیزات کاربر.",
                "چیدمان فشرده: کابل با قطر کمتر برای رک‌های محدود.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این محصولات برای ساخت زیرساخت کابل‌کشی ساختاریافته در دفتر، انبار و سایت تولید، "
                    "اتصال رک‌های سرور و شبکه و همچنین نوسازی مسیرهای کابلی موجود به کار می‌روند."),
        },
    },
    "server-parts": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("part_type", "Тип комплектующего", "— узел, заменяемый при обслуживании"),
                ("compatibility", "Совместимость", "— с моделью сервера и его платформой"),
                ("condition", "Состояние", "— новый или восстановленный узел"),
                ("warranty", "Гарантия", "— по условиям производителя узла"),
                ("installation", "Установка", "— замена без демонтажа платформы, где это предусмотрено"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Расширение памяти: модули DIMM под нужный тип и объём платформы.",
                "Восстановление дисковой подсистемы: накопители и корзины под конкретный отсек.",
                "Резервирование сетевого узла: сетевая карта и оптика для резервированного канала.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Комплектующие применяются для планового обслуживания серверов, для расширения "
                    "вычислительных ресурсов без замены платформы, для восстановления парка "
                    "и для держания минимального складского резерва под типовые узлы."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("part_type", "نوع قطعه", "— گره‌ای که در سرویس جایگزین می‌شود"),
                ("compatibility", "سازگاری", "— با مدل سرور و پلتفرم آن"),
                ("condition", "وضعیت", "— قطعه نو یا بازسازی‌شده"),
                ("warranty", "گارانتی", "— طبق شرایط سازنده قطعه"),
                ("installation", "نصب", "— تعویض بدون برداشت پلتفرم، در صورت پیش‌بینی طراحی"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "توسعه حافظه: ماژول‌های DIMM متناسب با نوع و ظرفیت پلتفرم.",
                "بازسازی زیرسیستم دیسک: درایوها و کیج‌های متناسب با شکاف مورد نظر.",
                "رزرو کارت شبکه: کارت شبکه و ماژول نوری برای کانال با افزونگی.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این قطعات برای سرویس دوره‌ای سرورها، توسعه منابع پردازشی بدون تعویض پلتفرم، "
                    "بازسازی ناوگان و نگهداری حداقل موجودی انبار برای قطعات پرتکرار استفاده می‌شوند."),
        },
    },
    "pc": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("form_factor", "Форм-фактор", "— корпус под рабочий стол или стойку"),
                ("cpu", "Процессор", "— для прикладных задач и виртуализации"),
                ("memory", "Оперативная память", "— под рабочие наборы данных"),
                ("storage", "Накопитель", "— системный диск и рабочие тома"),
                ("gpu", "Графика", "— дискретная карта для графики и вычислений"),
                ("os", "Операционная система", "— поставляется по запросу"),
                ("network", "Сетевые интерфейсы", "— проводное подключение и опционально беспроводное"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Рабочая станция инженера: процессор с максимальным числом ядер и дискретная графика.",
                "Офисный ПК: энергоэффективный процессор и твердотельный накопитель.",
                "Графическая станция: несколько дискретных карт для визуализации и рендеринга.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Системы применяются в офисе и на производстве, в инженерных и дизайнерских "
                    "подразделениях, в CAD и САПР-системах, для видеомонтажа и визуализации, "
                    "а также как рабочие места разработчиков."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("form_factor", "فرم‌فاکتور", "— کیس رومیزی یا رک‌مونت"),
                ("cpu", "پردازنده", "— برای کارهای کاربردی و مجازی‌سازی"),
                ("memory", "حافظه", "— برای مجموعه‌داده‌های کاری"),
                ("storage", "درایو", "— دیسک سیستم و درایوهای کاری"),
                ("gpu", "گرافیک", "— کارت گرافیک مجزا برای گرافیک و محاسبات"),
                ("os", "سیستم‌عامل", "— بر اساس درخواست تأمین می‌شود"),
                ("network", "رابط‌های شبکه", "— اتصال سیمی و در صورت نیاز بی‌سیم"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "ایستگاه کاری مهندس: پردازنده با بیشترین تعداد هسته و گرافیک مجزا.",
                "کامپیوتر اداری: پردازنده کم‌مصرف و درایو SSD.",
                "ایستگاه گرافیکی: چند کارت گرافیک مجزا برای بصری‌سازی و رندر.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این سیستم‌ها در اداری و تولید، در واحدهای مهندسی و طراحی، در سامانه‌های CAD و "
                    "CAE، برای تدوین ویدیو و بصری‌سازی و همچنین به‌عنوان ایستگاه کاری توسعه‌دهندگان "
                    "به کار می‌روند."),
        },
    },
    "surveillance": {
        "ru": {
            "feat_h": "Ключевые характеристики",
            "feat": [
                ("type", "Тип камеры", "— купол, цилиндрическая, turret или PTZ"),
                ("resolution", "Разрешение", "— число пикселей матрицы и детализация картинки"),
                ("lens", "Объектив", "— фокусное расстояние и поле зрения"),
                ("night", "Ночное видение", "— дальность подсветки в ИК-режиме"),
                ("poe", "Питание и передача", "— по одному кабелю Ethernet"),
                ("protection", "Защита корпуса", "— для уличной или внутренней установки"),
                ("storage", "Запись", "— локальный накопитель или регистратор в сети"),
            ],
            "cfg_h": "Типовые конфигурации",
            "cfg": [
                "Периметр: уличные камеры с ИК-подсветкой и защитой от вандализма.",
                "Помещения: купольные камеры с широким углом обзора и подсветкой.",
                "Сеть из многих точек: камеры PoE плюс NVR с распределённым хранением.",
            ],
            "app_h": "Типичные области применения",
            "app": ("Оборудование применяется для наблюдения за проходами, периметром и производственными "
                    "зонами, для контроля доступа и безопасности на складах и в магазинах, "
                    "а также как часть системы видеонаблюдения с централизованным управлением."),
        },
        "fa": {
            "feat_h": "مشخصات کلیدی",
            "feat": [
                ("type", "نوع دوربین", "— دام، بولت، تورت یا PTZ"),
                ("resolution", "رزولوشن", "— تعداد پیکسل ماتریس و جزئیات تصویر"),
                ("lens", "لنز", "— فاصله کانونی و میدان دید"),
                ("night", "دید در شب", "— برد نوردهی مادون‌قرمز"),
                ("poe", "تغذیه و انتقال", "— روی یک کابل Ethernet"),
                ("protection", "حفاظت بدنه", "— مناسب نصب بیرونی یا داخلی"),
                ("storage", "ضبط", "— حافظه داخلی یا ضبط‌کننده شبکه"),
            ],
            "cfg_h": "پیکربندی‌های متداول",
            "cfg": [
                "پیرامون: دوربین بیرونی با نوردهی مادون‌قرمز و حفاظت در برابر تخریب.",
                "داخلی: دوربین دام با میدان دید گسترده و نوردهی.",
                "شبکه چندنقطه‌ای: دوربین‌های PoE به‌همراه NVR با ذخیره‌سازی توزیع‌شده.",
            ],
            "app_h": "کاربردهای متداول",
            "app": ("این تجهیزات برای نظارت بر راهروها، پیرامون و نواحی تولید، کنترل دسترسی و "
                    "امنیت در انبارها و فروشگاه‌ها و به‌عنوان بخشی از سامانه نظارت با مدیریت "
                    "متمرکز استفاده می‌شوند."),
        },
    },
}


# =====================================================================
# 4. Fact extraction — pull structured parameters out of the crawled payload
# =====================================================================
_PAREN = re.compile(r"\s*\([^()]*\)\s*")
_WS = re.compile(r"\s+")


def _norm(s):
    return _WS.sub(" ", (s or "").strip().rstrip(":").strip().lower())


def _base_label(text):
    """Strip trailing parentheticals: 'Dimensions (W×D×H) (unit: mm)' -> 'dimensions'."""
    prev = None
    s = _norm(text)
    while s != prev:
        prev = s
        s = _PAREN.sub(" ", s).strip()
    return s


def _first_line(v, limit=110):
    """First meaningful chunk of a crawled value, shortened for inline use."""
    if not v:
        return ""
    v = v.replace("•", " ").replace(" ", " ")
    parts = [p.strip(" .;,-") for p in re.split(r"[;|]|\s{3,}", v) if p.strip(" .;,-")]
    s = parts[0] if parts else _WS.sub(" ", v).strip()
    s = _WS.sub(" ", s).strip(" .;,-")
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def table_map(prod):
    """normalized label -> list of crawled values (first entry is the primary)."""
    out = {}
    for tb in prod.get("tables") or []:
        for row in tb:
            if not row:
                continue
            k = _base_label(row[0])
            if not k:
                continue
            vals = [c.strip() for c in row[1:] if c and c.strip()]
            if not vals:
                continue
            out.setdefault(k, []).extend(vals)
    return out


def _get(tm, *keys):
    for k in keys:
        v = tm.get(k)
        if v:
            s = _first_line(v[0], 120)
            if s:
                return s
    return ""


def _blob(prod):
    parts = [prod.get("title") or "", prod.get("model") or "", prod.get("brand") or ""]
    for k, t in (prod.get("prose") or []):
        parts.append(t)
    for tb in (prod.get("tables") or []):
        for row in tb:
            parts.extend(str(c) for c in row)
    return " ".join(parts)


_RE_FF = re.compile(r"\b([1-4]U)\b")
_RE_GPU = re.compile(
    r"(?<![A-Za-z0-9])((?:NVIDIA\s+)?(?:H100|H200|H20|H800|B200|A1000|A800|A6000|A5000|"
    r"A4500|A4000|A40|A30|L40S|L40|L4|T4|V100|P100|P40|RTX\s?\d{3,4}\w*|"
    r"Tesla\s\S+|Instinct\s\S+))(?![A-Za-z0-9])", re.I)
_RE_MEM = re.compile(r"(\d+\s?(?:GB|TB)\s?(?:DDR[345]|ECC|RDIMM|LRDIMM|UDIMM)?)", re.I)
_RE_BAYS = re.compile(r"(\d{1,3})\s*[x×*]\s*(?:3\.5|2\.5|2\.0)?", re.I)
_RE_SPEED = re.compile(r"\b(\d{1,3}\s?G(?:bps|bit/s)?)\b", re.I)
_RE_REACH = re.compile(r"(\d+(?:\.\d+)?\s?(?:km|m|cm))\b", re.I)
_RE_WL = re.compile(r"(\d{3,4}\s?nm)\b", re.I)
_RE_PORTS = re.compile(r"(\d{1,4})\s?[x\-]?\s*port", re.I)
_RE_PWR = re.compile(r"(\d{2,4}\s?W(?:att)?\b)", re.I)


def _f_form_factor(tm, blob):
    v = _get(tm, "form factor", "form factor/height", "chassis type", "type", "desktop type")
    m = _RE_FF.search(v)
    if m:
        return m.group(1).upper()
    if re.search(r"tower", v, re.I):
        return "Tower"
    m = _RE_FF.search(blob)
    if m:
        return m.group(1).upper()
    if re.search(r"\btower\b", blob, re.I):
        return "Tower"
    if re.search(r"\brack\b", blob, re.I):
        return "Rack"
    return ""


def _f_cpu(tm, blob):
    v = _get(tm, "processor type", "processor", "cpu", "processor type/series", "cpu type")
    if v:
        return v
    m = re.search(r"((?:Intel|AMD|ARM|Hygon)\s+[^;,|]{0,50}?(?:Xeon|EPYC|Opteron|Threadripper|Neoverse)[^;,|]{0,30})",
                  blob, re.I)
    return m.group(1).strip() if m else ""


def _f_memory(tm, blob):
    v = _get(tm, "memory", "ram", "memory capacity", "maximum memory", "system memory", "memory size")
    if v:
        return v
    m = _RE_MEM.search(blob)
    return m.group(1).strip() if m else ""


def _f_drives(tm, blob):
    v = _get(tm, "drive bays", "drive bay", "hard drive", "hard disk", "internal storage",
             "disk type", "drive type")
    if v:
        return v
    m = _RE_BAYS.search(blob)
    return (m.group(1) + " × 3,5″/2,5″") if m else ""


def _f_gpu(tm, blob):
    v = _get(tm, "graphics card type", "gpu", "gpu options", "video card", "graphics card")
    m = _RE_GPU.search(v or "") or _RE_GPU.search(blob)
    if not m:
        return ""
    g = re.sub(r"\s+", " ", m.group(1)).strip()
    if g.lower().startswith("nvidia "):
        g = "NVIDIA " + g[7:]
    return g


def _f_gpu_count(tm, blob):
    v = _get(tm, "gpu options", "graphics card", "gpu", "graphics card type")
    m = re.search(r"(\d{1,2})\s*[x×]?\s*(?:GPU|NVIDIA|NV|Tesla|A100|H100|L40|T4|RTX)", v or "", re.I)
    if m:
        return m.group(1)
    m = re.search(r"(\d{1,2})\s*[x×]\s*(?:NVIDIA\s+)?(?:A100|H100|H200|L40|L40S|T4|A40|B200)", blob, re.I)
    return m.group(1) if m else ""


def _f_video_memory(tm, blob):
    v = _get(tm, "video memory capacity", "video memory", "video memory type", "graphics card memory")
    if v:
        return v
    m = re.search(r"(\d{1,3}\s?GB\s*(?:GDDR[356]|DDR[356]|HBM[23]?)?)", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_network(tm, blob):
    v = _get(tm, "port", "ports", "network controller", "embedded nic", "network",
             "ethernet port for management", "network port")
    if v:
        return v
    m = re.search(r"(\d{1,4}\s?[x×]\s?(?:RJ45|SFP\+\?|SFP|10G|1G|25G|40G|100G)\S*)", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_psu(tm, blob):
    v = _get(tm, "power supply", "power supplies", "power supply type", "power")
    if v:
        return v
    m = re.search(r"(\d{1,4}\s?W(?:att)?\s*(?:Titanium|Platinum|Gold)?[^;,|]{0,24})", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_raid(tm, blob):
    v = _get(tm, "raid controller", "raid", "raid support", "storage controller")
    if v:
        return v
    m = re.search(r"(PERC\s?\d+\w*|HBA\s?\d+\w*|RAID\s?\d+|MegaRAID\s?\S+|LRC\d+\w*)", blob, re.I)
    return m.group(1) if m else ""


def _f_capacity(tm, blob):
    v = _get(tm, "raw capacity", "max raw capacity", "capacity", "usable capacity",
             "storage capacity", "capacity of sessions")
    if v:
        return v
    m = re.search(r"(\d+(?:\.\d+)?\s?(?:TB|PB|GB)\s*(?:raw|полезн)?)", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_management(tm, blob):
    v = _get(tm, "embedded management", "system management", "management")
    if v:
        return v
    if re.search(r"\b(iDRAC|iLO|XClarity|OpenManage|IMM|BMC|IPMI)\b", blob, re.I):
        return re.search(r"\b(iDRAC|iLO|XClarity|OpenManage|IMM|BMC|IPMI)\b", blob, re.I).group(1)
    return ""


def _f_warranty(tm, blob):
    v = _get(tm, "warranty", "warranty(year)", "warranty period", "warranty terms")
    if v:
        return v
    m = re.search(r"(\d+\s?(?:year|years|month|months|year warranty))", blob, re.I)
    return m.group(1) if m else ""


def _f_os(tm, blob):
    v = _get(tm, "operating system", "os", "supported os")
    if v:
        return v
    m = re.search(r"(Windows\s?10\s?Pro(?:fessional)?|Windows Server \d{4}|Ubuntu \d[\d.]*|"
                  r"CentOS \d[\d.]*|Red Hat[^;,|]{0,18}|VMware[^;,|]{0,16}|Linux)", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_expansion(tm, blob):
    v = _get(tm, "expansion slots", "expansion card slot", "expansion slot")
    if v:
        return v
    m = re.search(r"(\d{1,3}\s?[x×]?\s?(?:PCIe|PCIE|x\d)\s?slots?)", blob, re.I)
    return m.group(1).strip() if m else ""


def _f_ports(tm, blob):
    v = _get(tm, "ports", "port", "sfp+ port", "sfp port", "rj45 port", "number of ports",
             "ethernet port for management")
    if v:
        return v
    m = _RE_PORTS.search(blob)
    return (m.group(1) + " портов") if m else ""


def _f_switching(tm, blob):
    v = _get(tm, "switching capacity", "switching", "capacity", "backplane")
    if v:
        return v
    m = re.search(r"(\d+(?:\.\d+)?\s?(?:Tbps|Gbps|Tb/s|Gb/s))", blob, re.I)
    return m.group(1) if m else ""


def _f_speed(tm, blob):
    v = _get(tm, "speed", "transmission rate", "data rate", "port speed", "frequency")
    if v and re.search(r"\d", v):
        return v
    m = _RE_SPEED.search(blob)
    return m.group(1).replace(" ", "") if m else ""


def _f_wavelength(tm, blob):
    v = _get(tm, "wavelength", "wavelength nm")
    if v:
        return v
    m = _RE_WL.search(blob)
    return m.group(1) if m else ""


def _f_reach(tm, blob):
    v = _get(tm, "transmission distance", "reach", "distance", "cable length", "length")
    if v and re.search(r"\d", v):
        return v
    m = _RE_REACH.search(blob)
    return m.group(1).replace(" ", "") if m else ""


def _f_connector(tm, blob):
    v = _get(tm, "connector", "connector type", "interface", "interface type")
    if v:
        return v
    m = re.search(r"\b(LC|SC|MPO|MTP|RJ45|SFP\+|SFP28|QSFP28|OSFP|Duplex LC|Single LC)\b", blob)
    return m.group(1) if m else ""


def _f_compatibility(tm, blob):
    v = _get(tm, "compatible with", "compatibility", "supported brands", "support")
    if v:
        return v
    return ""


def _f_tx(tm, blob):
    v = _get(tm, "tx power", "transmitter power", "optical power")
    if v:
        return v
    m = re.search(r"(-?\d+(?:\.\d+)?\s*(?:~\s*-?\d+(?:\.\d+)?)?\s?dBm)", blob)
    return m.group(1) if m else ""


def _f_type(tm, blob, keys=None):
    v = _get(tm, *(keys or ("type", "cable type", "product name")))
    if v:
        return v
    return ""


def _f_length(tm, blob):
    v = _get(tm, "length", "cable length", "conductor length")
    if v:
        return v
    m = re.search(r"(\d+(?:\.\d+)?\s?(?:m|km|cm|mm|ft))", blob, re.I)
    return m.group(1).replace(" ", "") if m else ""


def _f_protection(tm, blob):
    v = _get(tm, "protection grade", "ip rating", "protection", "ingress protection")
    if v:
        return v
    m = re.search(r"\bIP\s?\d{2}\b", blob)
    return m.group(0) if m else ""


def _f_resolution(tm, blob):
    v = _get(tm, "resolution", "display resolution", "sensor", "image resolution")
    if v:
        return v
    m = re.search(r"\b(\d{3,4}\s?[x×]\s?\d{3,4})\b", blob)
    if m:
        return m.group(1)
    m = re.search(r"\b(\d+\s?MP)\b", blob, re.I)
    return m.group(1) if m else ""


def _f_lens(tm, blob):
    v = _get(tm, "lens", "lens size", "focal length")
    if v:
        return v
    m = re.search(r"(\d{1,2}(?:\.\d)?\s?mm)", blob)
    return m.group(1) if m else ""


def _f_night(tm, blob):
    v = _get(tm, "night vision", "night vision distance", "ir distance", "night vision type")
    if v:
        return v
    m = re.search(r"(\d{1,3}\s?m(?:eters?)?\s?(?:night|infrared|ir))", blob, re.I)
    if m:
        return m.group(1)
    return "ИК-подсветка" if re.search(r"infrared|night vision", blob, re.I) else ""


def _f_condition(tm, blob):
    v = _get(tm, "item condition", "condition")
    if v:
        return v
    return ""


_PART_RULES = [
    (r"\bprocessor\b|\bcpu\b|xeon|epyc", {"ru": "Процессор", "fa": "پردازنده"}),
    (r"\bmemory\b|\bdimm\b|\bram\b", {"ru": "Модуль памяти", "fa": "ماژول حافظه"}),
    (r"\bssd\b|nvme", {"ru": "Твердотельный накопитель", "fa": "درایو SSD"}),
    (r"\bhdd\b|hard drive", {"ru": "Жёсткий диск", "fa": "هارد دیسک"}),
    (r"\bfan\b", {"ru": "Вентилятор", "fa": "فن"}),
    (r"\bcage\b|\btray\b|drive carrier", {"ru": "Корзина для дисков", "fa": "کیج درایو"}),
    (r"power supply|\bpsu\b", {"ru": "Блок питания", "fa": "منبع تغذیه"}),
    (r"\bnic\b|network card|network adapter", {"ru": "Сетевая карта", "fa": "کارت شبکه"}),
    (r"\braid\b|raid controller", {"ru": "Контроллер RAID", "fa": "کنترلر RAID"}),
    (r"\bhba\b", {"ru": "HBA-карта", "fa": "کارت HBA"}),
    (r"backplane", {"ru": "Задняя панель", "fa": "بک‌پلن"}),
    (r"heatsink|cooler|radiator", {"ru": "Радиатор", "fa": "هیت‌سینک"}),
    (r"\bcover\b|\blid\b|\bpanel\b", {"ru": "Крышка корпуса", "fa": "پنل کیس"}),
    (r"\bcable\b", {"ru": "Кабель", "fa": "کابل"}),
    (r"\bgpu\b|accelerator|graphics card", {"ru": "Видеокарта", "fa": "کارت گرافیک"}),
    (r"\bmotherboard\b|\bmain board\b|\bsystem board\b", {"ru": "Системная плата", "fa": "مادربرد"}),
    (r"\bcontroller\b", {"ru": "Контроллер", "fa": "کنترلر"}),
    (r"\bkeyboard\b|\bmouse\b", {"ru": "Клавиатура или мышь", "fa": "صفحه‌کلید یا ماوس"}),
    (r"\bmonitor\b", {"ru": "Монитор", "fa": "مانیتور"}),
    (r"\bbracket\b|\bracket\b|\brail\b|\bscrew\b", {"ru": "Крепёжные детали", "fa": "قطعات نصب"}),
]


def _f_part_type(tm, blob, lang):
    for pat, names in _PART_RULES:
        if re.search(pat, blob, re.I):
            return names[lang]
    return {"ru": "Комплектующее", "fa": "قطعه سرور"}[lang]


def extract_facts(prod):
    """Structured parameters of one product, taken from the crawled payload."""
    tm = table_map(prod)
    blob = _blob(prod)
    f = {
        "form_factor": _f_form_factor(tm, blob),
        "cpu": _f_cpu(tm, blob),
        "memory": _f_memory(tm, blob),
        "drives": _f_drives(tm, blob),
        "gpu": _f_gpu(tm, blob),
        "gpu_count": _f_gpu_count(tm, blob),
        "video_memory": _f_video_memory(tm, blob),
        "network": _f_network(tm, blob),
        "psu": _f_psu(tm, blob),
        "raid": _f_raid(tm, blob),
        "capacity": _f_capacity(tm, blob),
        "management": _f_management(tm, blob),
        "warranty": _f_warranty(tm, blob),
        "os": _f_os(tm, blob),
        "expansion": _f_expansion(tm, blob),
        "ports": _f_ports(tm, blob),
        "switching": _f_switching(tm, blob),
        "speed": _f_speed(tm, blob),
        "wavelength": _f_wavelength(tm, blob),
        "reach": _f_reach(tm, blob),
        "connector": _f_connector(tm, blob),
        "compatibility": _f_compatibility(tm, blob),
        "tx": _f_tx(tm, blob),
        "length": _f_length(tm, blob),
        "protection": _f_protection(tm, blob),
        "resolution": _f_resolution(tm, blob),
        "lens": _f_lens(tm, blob),
        "night": _f_night(tm, blob),
        "condition": _f_condition(tm, blob),
        "type": _f_type(tm, blob),
        "storage": _f_type(tm, blob, ("storage", "internal storage", "storage capacity", "type")),
    }
    # boolean-ish facts derived from the crawled text
    f["vlan"] = "802.1Q, STP, LACP" if re.search(r"\bvlan\b", blob, re.I) else ""
    f["security"] = ("ACL, 802.1X, журнал событий"
                     if re.search(r"acl|802\.1x|firewall|ips\b|utm", blob, re.I) else "")
    f["poe"] = ("IEEE 802.3af/bt" if re.search(r"\bpoe\b", blob, re.I) else "")
    f["management_flags"] = ("SNMP, CLI, веб-интерфейс"
                             if re.search(r"snmp|web|telnet|ssh", blob, re.I) else "")
    f["library"] = ("Автоматическая загрузка кассет по штрих-коду"
                    if re.search(r"library|библиотек|robot", blob, re.I) else "")
    f["slots"] = ""
    m = re.search(r"(\d{1,4})\s?(?:slots?|ячеек|отсеков)\b", blob, re.I)
    if m:
        f["slots"] = m.group(1)
    f["interface"] = _get(tm, "interface", "interface type", "host interface")
    if not f["interface"] and re.search(r"\bfibre channel\b|\bfc\b", blob, re.I):
        f["interface"] = "Fibre Channel"
    f["installation"] = ("Монтаж в стойку и в кабельный канал"
                         if re.search(r"rack|стойк|montage", blob, re.I) else "")
    f["throughput"] = _f_switching(tm, blob)
    f["redundancy"] = ("Резервирование питания и вентиляторов"
                       if re.search(r"redundant|hot.?swap power|redundan", blob, re.I) else "")
    return f


# =====================================================================
# 5. Label / value localisation
# =====================================================================
# Words that stay verbatim: vendors, OS editions, protocols, units.
KEEP_VERBATIM = {
    "windows", "professional", "home", "enterprise", "ultimate", "education",
    "linux", "ubuntu", "centos", "redhat", "suse", "oracle", "vmware", "microsoft",
    "intel", "amd", "nvidia", "dell", "hpe", "lenovo", "ibm", "netapp", "cisco",
    "juniper", "fortinet", "synology", "broadcom", "mellanox", "kingston", "samsung",
    "micron", "seagate", "toshiba", "fujitsu", "hitachi", "h3c", "huawei", "zyxel",
    "aruba", "paloalto", "sophos", "qnap", "nutanix", "veeam", "supermicro",
    "supo", "inspur", "sugon", "zte", "maipu", "ruijie", "fs", "fiberstore",
    "ubiquiti", "extreme", "think", "system", "poweredge", "proliant", "thinksystem",
    "insight", "networks", "openmanage", "idrac", "xclarity", "ilo", "openmanage",
    "titanium", "platinum", "gold", "silver", "bronze", "copper", "enterprise",
}


def _compose(lang, mod, head):
    """Head noun first, then the qualifier.

    Russian uses the genitive form of the qualifier ("Тип видеокарты"), Persian
    uses the plain form ("نوع کارت گرافیک") — both keep the head first, which
    is what a technical reader expects.
    """
    return ("%s %s" % (head, mod)).strip()


def translate_label(lang, text):
    """Localise a spec-table parameter name.  None when it cannot be localised."""
    key = _base_label(text)
    if not key:
        return None
    table = LABEL[lang]
    if key in table:
        return table[key]
    idx = 0 if lang == "ru" else 1
    words = key.split()
    n = len(words)
    # longest head noun first, so "power supply type" resolves to "type" + "power supply"
    for h in range(min(n - 1, 4), 0, -1):
        head_key = " ".join(words[n - h:])
        if head_key not in HEAD:
            continue
        head = HEAD[head_key][idx]
        mod_words = words[:n - h]
        for k in range(len(mod_words), 0, -1):
            mod_key = " ".join(mod_words[:k])
            if mod_key in MOD:
                return _compose(lang, MOD[mod_key][idx], head)
        return head
    if n == 1 and words[0] in HEAD:
        return HEAD[words[0]][idx]
    return None


_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'/+.-]*|\d+(?:[.,]\d+)*(?:\s?[A-Za-z/%°]+)?|\s+|.", re.S)


def _translate_tokens(lang, text):
    """Word / phrase level localisation of a crawled value.

    Numbers, units, standards and vendor names are kept verbatim; known English
    words and phrases are replaced by their localised form; words that cannot be
    resolved are dropped so that no English text leaks into a Russian or Persian
    page.
    """
    table = VALUE[lang]
    raw_words = text.split(" ")
    out = []
    i = 0
    n = len(raw_words)
    while i < n:
        w = raw_words[i]
        if not w:
            i += 1
            continue
        # split the word into leading punctuation / core / trailing punctuation
        m = re.match(r"^([^A-Za-z0-9]*)(.*?)([^A-Za-z0-9]*)$", w, re.S)
        lead, core, trail = m.group(1), m.group(2), m.group(3)
        if not core:
            out.append(w)
            i += 1
            continue
        matched = False
        if re.match(r"[A-Za-z]", core):
            for span in (4, 3, 2):
                if i + span > n:
                    continue
                chunk = raw_words[i:i + span]
                cores = []
                ok = True
                for c in chunk:
                    mm = re.match(r"^([^A-Za-z0-9]*)(.*?)([^A-Za-z0-9]*)$", c, re.S)
                    cc = mm.group(2)
                    if not cc or not re.match(r"[A-Za-z]", cc):
                        ok = False
                        break
                    cores.append(cc)
                if not ok:
                    continue
                phrase = " ".join(c.lower() for c in cores)
                tv = table.get(phrase)
                if tv is None:
                    tv = _tok(lang, phrase)
                if tv is None:
                    tv = _tok(lang, phrase.replace(" ", "-"))
                if tv is not None:
                    out.append(lead + tv + trail)
                    i += span
                    matched = True
                    break
            if matched:
                continue
        low = core.lower()
        tv = table.get(low)
        if tv is None:
            tv = _tok(lang, low)
        if tv is not None:
            out.append(lead + tv + trail)
        elif low in TECH_TOKENS or low in KEEP_VERBATIM:
            out.append(w)
        elif re.search(r"\d", core):
            out.append(w)
        elif core[:1].isupper() and not core.isupper():
            # mixed case looks like a model name / vendor / proper noun
            out.append(w)
        # unresolved plain English word -> dropped
        i += 1
    s = " ".join(x for x in out if x != "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*([,;:/])\s*", r"\1 ", s)
    s = re.sub(r"([,;:/])\s*(?=[,;:/])", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ,;:/")
    return s


def _plain_english(lang, word):
    """True when the word is ordinary English that we failed to localise."""
    low = word.lower()
    if len(word) <= 1:
        return False
    if low in TECH_TOKENS or low in KEEP_VERBATIM:
        return False
    if low in VALUE[lang] or _tok(lang, low) is not None:
        return False
    if re.search(r"\d", word):
        return False
    if word.isupper() and len(word) > 1:
        return False                      # acronym: PCI, SSD, NVME
    if word[:1].isupper():
        return False                      # capitalised -> proper noun / model
    return True


def translate_value(lang, text):
    """Localise a spec-table value.  None when nothing is left to show."""
    v = (text or "").strip()
    if not v:
        return None
    key = _norm(v)
    if key in VALUE[lang]:
        return VALUE[lang][key]
    words = re.findall(r"[A-Za-z][A-Za-z'/-]*", v)
    if not words:
        return v                           # pure numbers / units
    translatable = [w for w in words
                    if w.lower() in VALUE[lang] or _tok(lang, w.lower()) is not None]
    plain = [w for w in words if _plain_english(lang, w)]
    if not translatable and not plain:
        return v                           # only technical tokens / vendor names
    out = _translate_tokens(lang, v)
    out = re.sub(r"\s+", " ", out).strip(" ,;:/")
    if not out:
        return None
    if any(_plain_english(lang, w)
           for w in re.findall(r"[A-Za-z][A-Za-z'/-]*", out)):
        return None                        # still English -> do not show it
    return out


def _looks_like_header(tb):
    """True when row 0 is a real table header (not a key/value pair)."""
    if len(tb) < 2:
        return False
    head = tb[0]
    if len(head) < 2:
        return False
    if head[0].strip().endswith(":"):
        return False
    for c in head:
        c = c.strip()
        if len(c) > 40:
            return False
        if re.search(r"\d", c):
            return False
    return True



def _split_pairs(row):
    """A crawled row may pack two key/value pairs into one line.

    e.g. ['Products Status:', 'Stock', 'Type:', 'Rack'] -> two pairs.
    """
    cells = [c for c in row if c is not None]
    if len(cells) >= 4 and len(cells) % 2 == 0 and all(
            str(cells[i]).strip().endswith(":") for i in range(0, len(cells), 2)):
        return [(cells[i], [cells[i + 1]]) for i in range(0, len(cells), 2)]
    return [(cells[0], list(cells[1:]))] if cells else []


def localize_tables(lang, prod):
    """Localised spec tables: parameter names translated, values localised."""
    out = []
    for tb in prod.get("tables") or []:
        if not tb:
            continue
        header = None
        body = []
        if _looks_like_header(tb):
            cells = []
            for c in tb[0]:
                cells.append(translate_label(lang, c) or translate_value(lang, c) or c.strip())
            header = cells
            rows_src = tb[1:]
        else:
            header = None
            rows_src = tb
        for row in rows_src:
            if not row:
                continue
            for label_raw, value_raw in _split_pairs(row):
                label = translate_label(lang, label_raw)
                if label is None:
                    continue
                vals = []
                for c in value_raw:
                    v = translate_value(lang, c)
                    if v:
                        vals.append(v)
                if not vals:
                    vals = ["—"]
                body.append([label] + vals)
        if not body:
            continue
        width = max(len(r) for r in body)
        if header is None:
            header = [SPEC_HEADER[lang][0]] + [SPEC_HEADER[lang][1]] * (width - 1)
        elif len(header) < width:
            header = header + [SPEC_HEADER[lang][1]] * (width - len(header))
        for r in body:
            while len(r) < width:
                r.append("—")
        out.append([header] + body)
    return out


SPEC_HEADER = {
    "ru": ("Параметр", "Значение"),
    "fa": ("مشخصه", "مقدار"),
}


# =====================================================================
# 6. Body generation
# =====================================================================
def _product_name(prod, lang):
    """A localised, human readable product name (never the English title)."""
    model = (prod.get("model") or "").strip()
    brand = (prod.get("brand") or "").strip()
    if model:
        if brand and not model.lower().startswith(brand.lower()):
            return "%s %s" % (brand, model)
        return model
    if brand:
        cat = C.CAT_BY_SLUG.get(prod.get("cat"), {})
        nm = cat.get("name", {}).get(lang, "")
        return "%s — %s" % (brand, nm) if nm else brand
    cat = C.CAT_BY_SLUG.get(prod.get("cat"), {})
    nm = cat.get("name", {}).get(lang, "")
    return nm or (prod.get("slug") or "").replace("-", " ")



def _localise_fact(lang, raw):
    """Localise and shorten one extracted fact value for inline use."""
    v = _WS.sub(" ", str(raw or "")).strip()
    if not v:
        return ""
    v = translate_value(lang, v)
    if not v:
        return ""
    # keep the bullet readable: stop at the first clause boundary
    for sep in (";", " | "):
        if sep in v:
            v = v.split(sep)[0].strip()
    if len(v) > 110:
        v = v[:110].rsplit(" ", 1)[0].rstrip(" ,;:/")
    return v


def localized_body(lang, prod):
    """Build the localised body of a product detail page.

    Returns {"prose": [(kind, text), ...], "tables": [...], "facts": {...}}.
    """
    if lang not in LANGS:
        raise ValueError("localized_body: unsupported language %r" % lang)
    cat_slug = prod.get("cat") or ""
    prof = CAT_BODY.get(cat_slug)
    facts = extract_facts(prod)
    cat = C.CAT_BY_SLUG.get(cat_slug, {})
    cat_name = cat.get("name", {}).get(lang, "")
    name = _product_name(prod, lang)

    lead_tpl = LEAD[lang]
    if lang == "ru":
        lead = lead_tpl.format(name=name, cat=cat_name, cat_gen=CAT_GEN_RU.get(cat_slug, cat_name))
    else:
        lead = lead_tpl.format(name=name, cat=cat_name)

    prose = [("p", lead)]

    # The elements that tell this model from its siblings (connector pair,
    # core count, length, flame rating, series …).  They are parsed from the
    # product's own title and table — without them every member of a family
    # would carry the very same text.
    facts_block = CF.facts_section(lang, prod)
    if facts_block:
        prose.extend(facts_block)

    if prof:
        feats = []
        for item in prof[lang]["feat"]:
            key, label, clause = item
            val = _localise_fact(lang, facts.get(key) or "")
            if not val:
                continue
            feats.append("%s: %s %s." % (label, val, clause.strip().rstrip(".")))
        if feats:
            prose.append(("h", prof[lang]["feat_h"]))
            for t in feats:
                prose.append(("li", t))
        prose.append(("h", prof[lang]["cfg_h"]))
        for t in prof[lang]["cfg"]:
            prose.append(("li", t))
        prose.append(("h", prof[lang]["app_h"]))
        prose.append(("p", prof[lang]["app"]))

    prose.append(("h", SUPPLY_H[lang]))
    prose.append(("p", SUPPLY[lang]))

    tables = localize_tables(lang, prod)
    return {"prose": prose, "tables": tables, "facts": facts}


SUPPLY_H = {"ru": "Условия поставки", "fa": "شرایط تأمین"}

