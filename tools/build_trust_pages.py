# -*- coding: utf-8 -*-
"""Axirack trust / compliance static pages builder (v14).

生成 6 个信任 / 合规页的三语版本（en/ru/fa，共 18 个 HTML）：
    faq/  certifications/  quality-control/  shipping/  warranty/  privacy-policy/

设计约束
--------
* 直接复用 tools/build_site.py 的页面外壳 / 样式 / 导航 / 页脚 / JSON-LD 辅助函数
  （import 即可，不修改 build_site.py，避免与其他构建成员冲突）。
* 内容保守、可兑现：不臆造认证编号、保修年限、物流时效、检测通过率或客户案例。
* 每个页面带 canonical 自引用、en/ru/fa/x-default hreflang 四元组、
  Organization（由 head 注入）+ WebPage + BreadcrumbList + FAQPage JSON-LD。
* 输出目录默认 <website>/site；可用 --out-dir 指向 gh-repo 根（站点根即仓库根）。

用法
----
    python tools/build_trust_pages.py
    python tools/build_trust_pages.py --out-dir gh-repo
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import build_site as S
import site_content as C

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "site"

# 页面文案（英文为主，俄语 / 波斯语为对应本地化版本；全部为可兑现的保守表述）
PAGE_SPECS = {
    "faq/": {
        "en": {
            "h1": "Frequently Asked Questions",
            "title": "B2B Procurement FAQ — Axirack",
            "desc": ("Answers to common Axirack B2B sourcing questions: compatibility, quotation and MOQ, "
                     "official-channel supply, inspection before shipment, Incoterms and contacts."),
            "lead": ("Direct answers to the questions buyers ask before placing an IT hardware order with Axirack. "
                     "Pricing, availability and lead time are confirmed in writing per order."),
            "sections": [
                {"h": "Ordering and quotation", "bullets": [
                    "Pricing is quote-based. Send model numbers, quantities and destination so we can confirm availability and price.",
                    "MOQ is flexible per product line, from single sample units to project volumes.",
                    "We match parts and modules to your equipment models and confirm the specification in writing before quoting.",
                ]},
                {"h": "Sourcing and inspection", "bullets": [
                    "Hardware is ordered from major manufacturers through official distribution channels.",
                    "Remote video inspection or an on-site visit before shipment is supported.",
                    "Third-party inspection by your nominated agency can be arranged with prior notice.",
                ]},
                {"h": "Shipping and payment", "bullets": [
                    "Worldwide shipping on FOB, EXW and DAP terms; export documentation is handled by our side.",
                    "USD and CNY via multiple banking channels; CIS buyers can pay directly via VTB.",
                    "Freight cost and transit time depend on destination, carrier and order volume and are quoted per order.",
                ]},
            ],
            "faq": [
                ("Are prices and stock levels listed on the website?",
                 "No. Prices, stock availability and lead times are quote-based and confirmed in writing for each order."),
                ("Can you confirm compatibility with my existing switches or servers?",
                 "Yes. Send your equipment models or bill of materials and we confirm the matching parts and specification before quoting."),
                ("Do you publish ISO, CE or UL certificate numbers on the site?",
                 "No blanket certificate numbers are published. Applicable manufacturer compliance documents and test reports are provided per exact model and order."),
                ("What warranty applies to the hardware?",
                 "Warranty follows the order contract and the original manufacturer's terms for the supplied model; the applicable period is confirmed in the quotation."),
                ("How can I contact a sales person directly?",
                 "Email info@axirack.com or contact Ann Li via WhatsApp / Telegram at +86 183 0063 2556."),
            ],
        },
        "ru": {
            "h1": "Частые вопросы",
            "title": "Частые вопросы B2B-закупок — Axirack",
            "desc": ("Ответы на вопросы о поставках Axirack: совместимость, запрос цены и MOQ, "
                     "официальные каналы, проверка перед отгрузкой, Инкотермс и контакты."),
            "lead": ("Прямые ответы на вопросы покупателей перед заказом ИТ-оборудования у Axirack. "
                     "Цена, наличие и сроки подтверждаются письменно по каждому заказу."),
            "sections": [
                {"h": "Заказ и коммерческое предложение", "bullets": [
                    "Цены не публикуются: укажите модели, количество и страну назначения, и мы подтвердим наличие и стоимость.",
                    "MOQ определяется по каждой продуктовой линейке — от единичных образцов до проектных партий.",
                    "Подбираем компоненты под модели вашего оборудования и подтверждаем спецификацию письменно до расчёта.",
                ]},
                {"h": "Поставка и проверка", "bullets": [
                    "Оборудование заказывается у крупных производителей по официальным дистрибьюторским каналам.",
                    "До отгрузки доступна проверка по видеосвязи или личный визит на склад.",
                    "По предварительному согласованию возможна проверка независимой организацией, которую вы назначите.",
                ]},
                {"h": "Доставка и оплата", "bullets": [
                    "Отгрузка по всему миру на условиях FOB, EXW и DAP; экспортные документы оформляем со своей стороны.",
                    "Оплата в USD и CNY через разные банковские каналы; для клиентов из СНГ доступна прямая оплата через VTB.",
                    "Стоимость и срок доставки зависят от маршрута, перевозчика и объёма и фиксируются в предложении по каждому заказу.",
                ]},
            ],
            "faq": [
                ("Опубликованы ли цены и остатки на сайте?",
                 "Нет. Цены, наличие и сроки поставки рассчитываются по запросу и подтверждаются письменно для каждого заказа."),
                ("Подтвердите ли вы совместимость с нашими коммутаторами или серверами?",
                 "Да. Пришлите модели оборудования или спецификацию закупки — мы подберём позиции и подтвердим параметры до расчёта."),
                ("Публикуете ли вы номера сертификатов ISO, CE или UL?",
                 "Общих номеров сертификатов на сайте нет. Применимые документы производителя и отчёты об испытаниях предоставляются под конкретную модель и заказ."),
                ("Какая гарантия действует на оборудование?",
                 "Условия гарантии определяются договором заказа и документами производителя на конкретную модель; срок указывается в коммерческом предложении."),
                ("Как связаться с менеджером напрямую?",
                 "Напишите на info@axirack.com или свяжитесь с Ann Li через WhatsApp / Telegram: +86 183 0063 2556."),
            ],
        },
        "fa": {
            "h1": "پرسش‌های متداول",
            "title": "پرسش‌های متداول خرید B2B — Axirack",
            "desc": ("پاسخ به پرسش‌های رایج تأمین Axirack: سازگاری، استعلام قیمت و حداقل سفارش، "
                     "مسیر رسمی، بازرسی پیش از ارسال، اینکوترمز و راه‌های تماس."),
            "lead": ("پاسخ‌های مستقیم به پرسش‌های خریداران پیش از سفارش سخت‌افزار IT از Axirack. "
                     "قیمت، موجودی و زمان تحویل به‌صورت مکتوب و برای هر سفارش جداگانه تأیید می‌شود."),
            "sections": [
                {"h": "سفارش و پیش‌فاکتور", "bullets": [
                    "قیمت‌گذاری بر اساس استعلام است؛ مدل‌ها، تعداد و مقصد را ارسال کنید تا موجودی و قیمت را تأیید کنیم.",
                    "حداقل سفارش بر حسب هر خط محصول متفاوت است — از نمونه تکی تا بچ‌های پروژه‌ای.",
                    "قطعات را با مدل دستگاه‌های شما مطابقت داده و مشخصات را پیش از اعلام قیمت به‌صورت مکتوب تأیید می‌کنیم.",
                ]},
                {"h": "تأمین و بازرسی", "bullets": [
                    "تجهیزات از سازندگان اصلی و از مسیر توزیع رسمی سفارش داده می‌شود.",
                    "پیش از ارسال، بازرسی از راه دور با ویدئو یا بازدید حضوری امکان‌پذیر است.",
                    "با هماهنگی قبلی، بازرسی توسط مؤسسه مستقل معرفی‌شده از سوی شما نیز قابل ترتیب است.",
                ]},
                {"h": "حمل و پرداخت", "bullets": [
                    "ارسال جهانی با شرایط FOB، EXW و DAP؛ اسناد صادراتی را ما تهیه می‌کنیم.",
                    "پرداخت به USD و CNY از چندین کانال بانکی؛ مشتریان CIS می‌توانند مستقیماً از طریق VTB پرداخت کنند.",
                    "هزینه و زمان حمل بستگی به مقصد، حامل و حجم سفارش دارد و برای هر سفارش اعلام می‌شود.",
                ]},
            ],
            "faq": [
                ("آیا قیمت و موجودی روی سایت درج شده است؟",
                 "خیر. قیمت، موجودی و زمان تحویل بر اساس استعلام تعیین و به‌صورت مکتوب برای هر سفارش تأیید می‌شود."),
                ("آیا سازگاری با سوییچ یا سرورهای فعلی ما را تأیید می‌کنید؟",
                 "بله. فهرست مدل‌ها یا BOM خود را بفرستید تا قطعات مناسب را پیش از اعلام قیمت مشخص و تأیید کنیم."),
                ("آیا شماره گواهی‌های ISO، CE یا UL روی سایت منتشر می‌شود؟",
                 "خیر، شماره گواهی عمومی منتشر نمی‌شود. اسناد سازنده و گزارش آزمون مربوط به مدل دقیق، بر حسب سفارش ارائه می‌گردد."),
                ("گارانتی تجهیزات چگونه تعیین می‌شود؟",
                 "شرایط گارانتی تابع قرارداد سفارش و اسناد سازنده برای مدل مربوط است؛ مدت آن در پیش‌فاکتور قید می‌شود."),
                ("چگونه مستقیماً با واحد فروش تماس بگیرم؟",
                 "به info@axirack.com ایمیل بزنید یا با Ann Li در واتس‌اپ/تلگرام به شماره +86 183 0063 2556 تماس بگیرید."),
            ],
        },
    },
    "certifications/": {
        "en": {
            "h1": "Compliance & Documentation",
            "title": "Compliance & Documentation — Axirack",
            "desc": ("Compliance documents and manufacturer test reports for B2B IT hardware orders, "
                     "plus third-party inspection. Required documents are confirmed per order."),
            "lead": ("We do not publish generic certificate numbers, because compliance depends on the exact model, "
                     "batch and destination market. Applicable documents are confirmed and supplied per order."),
            "sections": [
                {"h": "Documents provided per order", "bullets": [
                    "Manufacturer datasheets and specification sheets for the exact model quoted.",
                    "Applicable compliance certificates and test reports issued by the original manufacturer for that model, where available.",
                    "Commercial invoice, packing list and export documents required for the agreed Incoterms.",
                    "Additional trade documents requested by your customs broker, subject to what the manufacturer provides for the model.",
                ]},
                {"h": "What we do not claim", "bullets": [
                    "No blanket ISO / CE / UL / RoHS certificate numbers are published on this website; applicability is verified per model.",
                    "Axirack is the distributor and exporter, not the manufacturer of third-party branded hardware.",
                    "Regulatory eligibility for a destination market is confirmed with the buyer before order confirmation.",
                ]},
                {"h": "Verification before shipment", "bullets": [
                    "Remote video inspection or on-site inspection before shipment is available on request.",
                    "Third-party inspection by your nominated agency can be arranged with advance notice.",
                    "Model, part number, serial number, labeling and packaging are checked against the confirmed specification.",
                ]},
            ],
            "faq": [
                ("Can you provide CE or UL certificates for a specific model?",
                 "We provide the manufacturer's applicable compliance documents and test reports for the exact model quoted, where available. Send us the model and destination market so we can confirm what applies."),
                ("Do you hold ISO certification?",
                 "We do not publish ISO certificate numbers on this website. If your tender requires specific documentation, tell us the requirement and we will confirm what can be provided with the order."),
                ("Can our inspection agency verify the goods before shipment?",
                 "Yes. Remote video inspection, on-site inspection or third-party inspection by your nominated agency can be arranged with prior notice."),
            ],
        },
        "ru": {
            "h1": "Соответствие и документы",
            "title": "Соответствие и документы — Axirack",
            "desc": ("Документы о соответствии, отчёты испытаний производителя и независимая проверка "
                     "по заказам ИТ-оборудования Axirack. Перечень подтверждается по заказу."),
            "lead": ("Мы не публикуем общие номера сертификатов: применимость документов зависит от точной модели, "
                     "партии и рынка назначения. Необходимые документы подтверждаются и предоставляются по заказу."),
            "sections": [
                {"h": "Документы по заказу", "bullets": [
                    "Технические описания и спецификации производителя на конкретную поставляемую модель.",
                    "Применимые сертификаты и отчёты об испытаниях производителя для этой модели, если они выпускаются.",
                    "Коммерческий счёт, упаковочный лист и экспортные документы по согласованным условиям Инкотермс.",
                    "Дополнительные торговые документы по запросу вашего таможенного брокера — в объёме, предоставляемом производителем.",
                ]},
                {"h": "Что мы не заявляем", "bullets": [
                    "На сайте не опубликованы общие номера сертификатов ISO / CE / UL / RoHS; применимость проверяется по модели.",
                    "Axirack — дистрибьютор и экспортёр, а не производитель оборудования сторонних брендов.",
                    "Требования рынка назначения согласовываются с покупателем до подтверждения заказа.",
                ]},
                {"h": "Проверка перед отгрузкой", "bullets": [
                    "По запросу доступна проверка по видеосвязи или на складе перед отгрузкой.",
                    "По предварительному уведомлению возможна проверка независимой организацией, назначенной вами.",
                    "Модель, артикул, серийный номер, маркировка и упаковка сверяются с подтверждённой спецификацией.",
                ]},
            ],
            "faq": [
                ("Можете ли вы предоставить сертификаты CE или UL на конкретную модель?",
                 "Мы предоставляем применимые документы производителя и отчёты об испытаниях на точную модель, если они доступны. Укажите модель и рынок назначения, и мы подтвердим перечень документов."),
                ("Есть ли у вас сертификация ISO?",
                 "Мы не публикуем номера сертификатов ISO на сайте. Если тендер требует конкретных документов, сообщите требование — мы подтвердим, что можно предоставить по заказу."),
                ("Может ли наша инспекционная компания проверить товар до отгрузки?",
                 "Да. Проверка по видео, визит на склад или независимая инспекция вашей организации возможны по предварительному согласованию."),
            ],
        },
        "fa": {
            "h1": "انطباق و مستندات",
            "title": "انطباق و مستندات — Axirack",
            "desc": ("نحوه ارائه اسناد انطباق، گزارش آزمون سازنده و بازرسی ثالث در سفارشات سخت‌افزار IT توسط Axirack. "
                     "اسناد لازم بر حسب هر سفارش تأیید و ارائه می‌شود."),
            "lead": ("ما شماره گواهی عمومی منتشر نمی‌کنیم، زیرا انطباق به مدل دقیق، بچ و بازار مقصد بستگی دارد. "
                     "اسناد مربوط به هر سفارش جداگانه تأیید و ارائه می‌گردد."),
            "sections": [
                {"h": "اسناد ارائه‌شده بر حسب سفارش", "bullets": [
                    "دیتاشیت و برگه مشخصات سازنده برای مدل دقیق مورد پیش‌فاکتور.",
                    "گواهی‌ها و گزارش آزمون معتبر سازنده برای همان مدل، در صورتی که توسط سازنده ارائه شود.",
                    "فاکتور تجاری، لیست بسته‌بندی و اسناد صادراتی مطابق شرایط اینکوترمز توافق‌شده.",
                    "اسناد تجاری اضافی مورد درخواست کارگزار گمرکی شما، در چارچوب آنچه سازنده برای مدل ارائه می‌دهد.",
                ]},
                {"h": "آنچه ادعا نمی‌کنیم", "bullets": [
                    "هیچ شماره گواهی عمومی ISO / CE / UL / RoHS روی سایت منتشر نمی‌شود؛ انطباق برای هر مدل بررسی می‌گردد.",
                    "Axirack توزیع‌کننده و صادرکننده است و سازنده تجهیزات برندهای ثالث نیست.",
                    "الزامات مقرراتی بازار مقصد پیش از تأیید سفارش با خریدار هماهنگ می‌شود.",
                ]},
                {"h": "بازرسی پیش از ارسال", "bullets": [
                    "بازرسی با ویدئو از راه دور یا حضوری پیش از ارسال بنا به درخواست امکان‌پذیر است.",
                    "با اطلاع قبلی، بازرسی توسط مؤسسه معرفی‌شده از سوی شما قابل ترتیب است.",
                    "مدل، شماره قطعه، سریال، برچسب و بسته‌بندی با مشخصات تأییدشده کنترل می‌شود.",
                ]},
            ],
            "faq": [
                ("آیا می‌توانید گواهی CE یا UL برای یک مدل خاص ارائه دهید؟",
                 "اسناد معتبر سازنده و گزارش آزمون مربوط به مدل دقیق پیش‌فاکتور را، در صورت موجودیت، ارائه می‌دهیم. مدل و بازار مقصد را بفرستید تا اسناد قابل ارائه را تأیید کنیم."),
                ("آیا دارای گواهی ISO هستید؟",
                 "شماره گواهی ISO روی سایت منتشر نمی‌شود. اگر مناقصه شما سند خاصی را الزام می‌کند، نیاز را اعلام کنید تا مشخص کنیم چه اسنادی با سفارش قابل ارائه است."),
                ("آیا مؤسسه بازرسی ما می‌تواند کالا را پیش از ارسال بررسی کند؟",
                 "بله. بازرسی ویدئویی، بازدید حضوری یا بازرسی توسط مؤسسه معرفی‌شده شما با هماهنگیقبلی امکان‌پذیر است."),
            ],
        },
    },
    "quality-control/": {
        "en": {
            "h1": "Quality Control & Verification",
            "title": "Quality Control & Verification — Axirack",
            "desc": ("Axirack's B2B verification workflow: official-channel sourcing, model and spec checks, "
                     "pre-shipment video or on-site inspection, and third-party inspection."),
            "lead": ("Each order follows a documented verification workflow before shipment so that the hardware "
                     "delivered matches the confirmed specification."),
            "sections": [
                {"h": "Before the order", "bullets": [
                    "Compatibility review against your equipment list and written specification confirmation.",
                    "Confirmation of brand, exact model / part number, quantity and configuration.",
                    "Compliance document requirements reviewed against the destination market.",
                ]},
                {"h": "Before shipment", "bullets": [
                    "Model, part number, serial number and physical condition checked against the confirmed specification.",
                    "Packaging and accessory check appropriate to export transit handling.",
                    "Remote video inspection or on-site inspection available on request.",
                    "Third-party inspection by your nominated agency arranged with advance notice.",
                ]},
                {"h": "If something is wrong on arrival", "bullets": [
                    "Inspect outer packaging on receipt and take photos before installation.",
                    "Report discrepancies or transit damage promptly to info@axirack.com with photos, model and serial numbers.",
                    "We review the case with the original manufacturer and agree the remedy in writing.",
                ]},
            ],
            "faq": [
                ("Can we inspect the goods before shipment?",
                 "Yes. Remote video inspection or an on-site visit before shipment is supported; third-party inspection can be arranged with prior notice."),
                ("How do you confirm compatibility?",
                 "We match the requested part numbers and modules to your equipment models and confirm the specification in writing before quoting."),
                ("What should we do if a shipment arrives damaged?",
                 "Photograph the outer packaging and items before installation, then email info@axirack.com with the order reference, model, serial numbers and photos."),
            ],
        },
        "ru": {
            "h1": "Контроль качества и проверка",
            "title": "Контроль качества — Axirack",
            "desc": ("Проверка оборудования Axirack: официальные каналы, сверка модели и спецификации, "
                     "видео- или очная проверка перед отгрузкой, независимый осмотр."),
            "lead": ("Каждый заказ проходит документированную проверку перед отгрузкой, чтобы поставленное "
                     "оборудование соответствовало подтверждённой спецификации."),
            "sections": [
                {"h": "До подтверждения заказа", "bullets": [
                    "Проверка совместимости с вашим перечнем оборудования и письменное подтверждение спецификации.",
                    "Сверка бренда, точной модели / артикула, количества и конфигурации.",
                    "Согласование требований к документам о соответствии для рынка назначения.",
                ]},
                {"h": "Перед отгрузкой", "bullets": [
                    "Сверка модели, артикула, серийного номера и внешнего состояния с подтверждённой спецификацией.",
                    "Проверка упаковки и комплектности с учётом требований экспортной перевозки.",
                    "По запросу — проверка по видеосвязи или личный осмотр на складе.",
                    "По предварительному уведомлению — независимая инспекция вашей организации.",
                ]},
                {"h": "При выявлении проблем по прибытии", "bullets": [
                    "Осмотрите внешнюю упаковку при получении и сделайте фото до установки оборудования.",
                    "Сообщите о расхождениях или повреждениях на info@axirack.com с фото, моделью и серийными номерами.",
                    "Мы рассматриваем обращение с производителем и согласуем решение в письменном виде.",
                ]},
            ],
            "faq": [
                ("Можно ли проверить товар до отгрузки?",
                 "Да. Поддерживается проверка по видеосвязи или личный визит перед отгрузкой; независимая инспекция возможна по предварительному уведомлению."),
                ("Как подтверждается совместимость?",
                 "Мы подбираем артикулы и модули под модели вашего оборудования и подтверждаем спецификацию письменно до расчёта."),
                ("Что делать при повреждении поставки?",
                 "Сфотографируйте упаковку и оборудование до установки, затем напишите на info@axirack.com с номером заказа, моделью, серийными номерами и фото."),
            ],
        },
        "fa": {
            "h1": "کنترل کیفیت و بازرسی",
            "title": "کنترل کیفیت و بازرسی — Axirack",
            "desc": ("روند بازرسی سخت‌افزار IT در Axirack: تأمین از مسیر رسمی، کنترل مدل و مشخصات، "
                     "بازرسی ویدئویی یا حضوری پیش از ارسال و بازرسی ثالث بنا به درخواست."),
            "lead": ("هر سفارش پیش از ارسال مراحل مشخص بازرسی را طی می‌کند تا کالای تحویلی "
                     "دقیقاً مطابق مشخصات تأییدشده باشد."),
            "sections": [
                {"h": "پیش از تأیید سفارش", "bullets": [
                    "بررسی سازگاری با فهرست تجهیزات شما و تأیید مکتوب مشخصات.",
                    "کنترل برند، مدل / شماره قطعه دقیق، تعداد و پیکربندی.",
                    "بررسی الزامات اسناد انطباق برای بازار مقصد.",
                ]},
                {"h": "پیش از ارسال", "bullets": [
                    "کنترل مدل، شماره قطعه، سریال و وضعیت ظاهری با مشخصات تأییدشده.",
                    "بررسی بسته‌بندی و لوازم همراه متناسب با حمل صادراتی.",
                    "بازرسی ویدئویی از راه دور یا بازدید حضوری بنا به درخواست.",
                    "با اطلاع قبلی، بازرسی توسط مؤسسه معرفی‌شده از سوی شما.",
                ]},
                {"h": "در صورت وجود مشکل هنگام تحویل", "bullets": [
                    "پیش از نصب، بسته‌بندی خارجی را بررسی و عکس‌برداری کنید.",
                    "موارد عدم مطابقت یا آسیب حمل را به همراه عکس، مدل و شماره سریال به info@axirack.com گزارش دهید.",
                    "ما موضوع را با سازنده اصلی بررسی و نتیجه را به‌صورت مکتوب هماهنگ می‌کنیم.",
                ]},
            ],
            "faq": [
                ("آیا می‌توانیم کالا را پیش از ارسال بررسی کنیم؟",
                 "بله. بازرسی ویدئویی از راه دور یا بازدید حضوری پیش از ارسال پشتیبانی می‌شود؛ بازرسی توسط مؤسسه مستقل با اطلاع قبلی قابل ترتیب است."),
                ("سازگاری چگونه تأیید می‌شود؟",
                 "شماره قطعات و ماژول‌ها را با مدل دستگاه‌های شما مطابقت داده و مشخصات را پیش از اعلام قیمت به‌صورت مکتوب تأیید می‌کنیم."),
                ("اگر محموله آسیب‌دیده رسید چه کنیم؟",
                 "پیش از نصب از بسته‌بندی و کالا عکس بگیرید و با شماره سفارش، مدل، سریال و عکس‌ها به info@axirack.com ایمیل بزنید."),
            ],
        },
    },
    "shipping/": {
        "en": {
            "h1": "Shipping & Export Terms",
            "title": "Shipping & Export Terms — Axirack",
            "desc": ("Worldwide B2B IT hardware shipping on FOB, EXW and DAP terms, with export documents, "
                     "protective packing and pre-shipment inspection. Quoted per order."),
            "lead": ("Our export team arranges shipping to your destination on agreed Incoterms. Freight cost "
                     "and transit time are quoted per order — we do not publish fixed delivery-time guarantees."),
            "sections": [
                {"h": "Incoterms and documentation", "bullets": [
                    "FOB, EXW and DAP are supported; the agreed term defines which transport leg Axirack arranges.",
                    "Commercial invoice, packing list and export documentation are prepared by our side.",
                    "Import permits, duties and local customs clearance are handled by the buyer unless agreed otherwise in writing.",
                ]},
                {"h": "Packing and inspection", "bullets": [
                    "Hardware is packed for export transit with anti-static and shock-protection measures appropriate to the item.",
                    "Remote video or on-site pre-shipment inspection is available before dispatch.",
                    "Third-party inspection by your nominated agency can be arranged with prior notice.",
                ]},
                {"h": "Transit and claims", "bullets": [
                    "Carrier, route and estimated transit time are confirmed in the quotation for each destination.",
                    "No universal transit-time guarantee is published; any time commitment is stated only in the written order.",
                    "Report packaging damage or shortage immediately on arrival with photos so we can document the claim.",
                ]},
            ],
            "faq": [
                ("Which Incoterms do you support?",
                 "We support FOB, EXW and DAP. The agreed term determines the transport leg and document responsibilities for each order."),
                ("Do you guarantee delivery within a fixed number of days?",
                 "No universal transit-time guarantee is published. Carrier, route and estimated timing are confirmed in writing per order."),
                ("Who handles customs clearance and import duties?",
                 "Unless agreed otherwise in writing, the buyer handles destination import clearance and duties; Axirack prepares the export documents."),
            ],
        },
        "ru": {
            "h1": "Доставка и условия экспорта",
            "title": "Доставка и экспорт — Axirack",
            "desc": ("Доставка ИТ-оборудования по всему миру на условиях FOB, EXW и DAP: экспортные документы, "
                     "защитная упаковка и проверка перед отгрузкой."),
            "lead": ("Наш отдел логистики организует доставку до согласованного пункта на выбранных условиях "
                     "Инкотермс. Стоимость и сроки рассчитываются по заказу; фиксированных гарантий срока нет."),
            "sections": [
                {"h": "Инкотермс и документы", "bullets": [
                    "Поддерживаются условия FOB, EXW и DAP; согласованный термин определяет, какой участок перевозки организует Axirack.",
                    "Коммерческий счёт, упаковочный лист и экспортные документы оформляются нашей стороной.",
                    "Импортные разрешения, пошлины и таможенное оформление в стране назначения — на стороне покупателя, если иное не согласовано письменно.",
                ]},
                {"h": "Упаковка и проверка", "bullets": [
                    "Оборудование упаковывается для экспортной перевозки с антистатической и амортизационной защитой по типу изделия.",
                    "Перед отправкой возможна проверка по видеосвязи или на складе.",
                    "По предварительному уведомлению возможна независимая инспекция вашей организации.",
                ]},
                {"h": "Перевозка и претензии", "bullets": [
                    "Перевозчик, маршрут и ориентировочный срок подтверждаются в предложении по каждому направлению.",
                    "Общей гарантии срока доставки не публикуется; обязательство по сроку фиксируется только в письменном заказе.",
                    "При повреждении упаковки или недостаче сообщите сразу по прибытии с фото для оформления претензии.",
                ]},
            ],
            "faq": [
                ("Какие условия Инкотермс вы поддерживаете?",
                 "Мы работаем на условиях FOB, EXW и DAP; выбранный термин определяет участок перевозки и ответственность за документы по каждому заказу."),
                ("Гарантируете ли вы доставку за фиксированное число дней?",
                 "Общая гарантия срока доставки не публикуется. Перевозчик, маршрут и ориентировочный срок подтверждаются письменно по каждому заказу."),
                ("Кто занимается таможенным оформлением и пошлинами?",
                 "Если иное не согласовано письменно, покупатель оформляет импорт и оплачивает пошлины; Axirack подготавливает экспортные документы."),
            ],
        },
        "fa": {
            "h1": "حمل و شرایط صادرات",
            "title": "حمل و شرایط صادرات — Axirack",
            "desc": ("ارسال جهانی سخت‌افزار IT با شرایط FOB، EXW و DAP شامل اسناد صادراتی، "
                     "بسته‌بندی محافظ و بازرسی پیش از ارسال؛ شرایط برای هر سفارش اعلام می‌شود."),
            "lead": ("تیم صادرات ما حمل تا مقصد توافق‌شده را با شرایط اینکوترمز سازماندهی می‌کند. "
                     "هزینه و زمان حمل برای هر سفارش اعلام می‌شود و گارانتی زمانی ثابتی منتشر نمی‌گردد."),
            "sections": [
                {"h": "اینکوترمز و اسناد", "bullets": [
                    "شرایط FOB، EXW و DAP پشتیبانی می‌شود؛ شرط توافق‌شده مشخص می‌کند کدام بخش حمل توسط Axirack انجام شود.",
                    "فاکتور تجاری، لیست بسته‌بندی و اسناد صادراتی را ما تهیه می‌کنیم.",
                    "مجوز واردات، عوارض و ترخیص گمرکی مقصد بر عهده خریدار است، مگر آنکه به‌صورت مکتوب خلاف آن توافق شود.",
                ]},
                {"h": "بسته‌بندی و بازرسی", "bullets": [
                    "تجهیزات متناسب با نوع کالا با محافظت ضدالکتریسیته ساکن و ضربه برای حمل صادراتی بسته‌بندی می‌شود.",
                    "پیش از ارسال، بازرسی ویدئویی یا حضوری امکان‌پذیر است.",
                    "با اطلاع قبلی، بازرسی توسط مؤسسه معرفی‌شده از سوی شما قابل ترتیب است.",
                ]},
                {"h": "حمل و ادعاها", "bullets": [
                    "حامل، مسیر و زمان تقریبی حمل در پیش‌فاکتور برای هر مقصد تأیید می‌شود.",
                    "هیچ گارانتی عمومی زمان تحویل منتشر نمی‌شود؛ هر تعهد زمانی فقط در سفارش مکتوب قید می‌گردد.",
                    "در صورت آسیب بسته‌بندی یا کمبود کالا، بلافاصله هنگام تحویل همراه عکس اطلاع دهید تا مستندسازی شود.",
                ]},
            ],
            "faq": [
                ("کدام شرایط اینکوترمز را پشتیبانی می‌کنید؟",
                 "شرایط FOB، EXW و DAP را پشتیبانی می‌کنیم؛ شرط توافق‌شده مسئولیت حمل و اسناد را برای هر سفارش مشخص می‌کند."),
                ("آیا تحویل در بازه زمانی ثابتی را تضمین می‌کنید؟",
                 "خیر، گارانتی زمانی عمومی منتشر نمی‌شود. حامل، مسیر و زمان تقریبی برای هر سفارش به‌صورت مکتوب تأیید می‌گردد."),
                ("ترخیص گمرکی و عوارض واردات با کیست؟",
                 "مگر آنکه به‌صورت مکتوب خلاف آن توافق شود، ترخیص و عوارض مقصد بر عهده خریدار و اسناد صادراتی بر عهده Axirack است."),
            ],
        },
    },
    "warranty/": {
        "en": {
            "h1": "Warranty & After-Sales Policy",
            "title": "Warranty & After-Sales Policy — Axirack",
            "desc": ("How Axirack handles B2B hardware warranty and after-sales support: terms follow the order "
                     "contract and the manufacturer's documentation, confirmed per model."),
            "lead": ("Warranty coverage, duration and service route depend on the exact model, the manufacturer's "
                     "policy and the signed order contract. We confirm the applicable terms in writing with your quotation."),
            "sections": [
                {"h": "Applicable terms", "bullets": [
                    "Warranty is governed by the order contract and the original manufacturer's warranty for the supplied model.",
                    "No fixed warranty duration is published on this page; the applicable period is stated in your quotation or contract.",
                    "Third-party branded products are covered by their respective manufacturer's warranty terms.",
                ]},
                {"h": "How to request support", "bullets": [
                    "Email info@axirack.com with the model, serial number, invoice / order reference and a description of the fault.",
                    "Include photos or test results where available so we can assess the case quickly.",
                    "We coordinate with the original manufacturer and confirm the next step (replacement part, RMA or repair) in writing.",
                ]},
                {"h": "Scope notes", "bullets": [
                    "Damage caused by improper installation, unauthorized modification, power issues or transport after handover falls outside standard coverage.",
                    "Return shipping and RMA procedures are agreed in writing before any goods are sent back.",
                ]},
            ],
            "faq": [
                ("How many years of warranty do you provide?",
                 "The applicable warranty period is defined by the order contract and the original manufacturer's terms for the supplied model, and is stated in the written quotation."),
                ("What information do I need to open a support case?",
                 "Send the model, serial number, invoice or order reference, a description of the fault and, if available, photos or test results to info@axirack.com."),
                ("Do you handle warranty for third-party branded hardware?",
                 "We coordinate with the original manufacturer on your behalf; the applicable terms are those of the manufacturer for the supplied model."),
            ],
        },
        "ru": {
            "h1": "Гарантия и сервис",
            "title": "Гарантия и послепродажная поддержка — Axirack",
            "desc": ("Гарантия и сервис ИТ-оборудования Axirack: условия определяются договором заказа "
                     "и документами производителя на конкретную модель."),
            "lead": ("Объём гарантии, срок и порядок обслуживания зависят от точной модели, политики производителя "
                     "и подписанного договора. Применимые условия подтверждаются письменно в коммерческом предложении."),
            "sections": [
                {"h": "Применимые условия", "bullets": [
                    "Гарантия регулируется договором заказа и гарантией производителя на конкретную поставленную модель.",
                    "Фиксированный срок гарантии на этой странице не публикуется; он указывается в предложении или договоре.",
                    "На изделия сторонних брендов действуют условия гарантии их производителей.",
                ]},
                {"h": "Как обратиться по гарантии", "bullets": [
                    "Напишите на info@axirack.com, указав модель, серийный номер, номер счёта / заказа и описание неисправности.",
                    "Приложите фото или результаты тестов, если они есть, для ускорения разбора.",
                    "Мы согласуем действия с производителем и подтвердим дальнейший шаг (замена, RMA или ремонт) письменно.",
                ]},
                {"h": "Ограничения", "bullets": [
                    "Повреждения из-за неправильной установки, самостоятельной модификации, проблем электропитания или перевозки после приёмки не входят в стандартное покрытие.",
                    "Порядок возврата и RMA согласовывается письменно до отправки оборудования обратно.",
                ]},
            ],
            "faq": [
                ("چند سال گارانتی ارائه می‌دهید؟",
                 "مدت گارانتی بر اساس قرارداد سفارش و شرایط سازنده برای مدل تحویلی تعیین می‌شود و در پیش‌فاکتور مکتوب قید می‌گردد."),
                ("برای ثبت درخواست خدمات چه اطلاعاتی لازم است؟",
                 "مدل، شماره سریال، شماره فاکتور یا سفارش، توضیح عیب و در صورت امکان عکس یا نتیجه آزمون را به info@axirack.com ارسال کنید."),
                ("آیا گارانتی تجهیزات برندهای ثالث را پوشش می‌دهید؟",
                 "ما هماهنگی لازم را با سازنده اصلی انجام می‌دهیم؛ شرایط حاکم، شرایط گارانتی همان سازنده برای مدل مربوط است."),
            ],
        },
        "fa": {
            "h1": "گارانتی و خدمات پس از فروش",
            "title": "گارانتی و خدمات پس از فروش — Axirack",
            "desc": ("نحوه رسیدگی Axirack به گارانتی و خدمات پس از فروش سخت‌افزار IT: شرایط تابع قرارداد سفارش "
                     "و اسناد سازنده اصلی برای هر مدل بوده و به‌صورت مکتوب تأیید می‌شود."),
            "lead": ("پوشش، مدت و روند خدمات گارانتی به مدل دقیق، سیاست سازنده و قرارداد امضا‌شده بستگی دارد. "
                     "شرایط مربوطه به‌صورت مکتوب همراه پیش‌فاکتور تأیید می‌گردد."),
            "sections": [
                {"h": "شرایط حاکم", "bullets": [
                    "گارانتی تابع قرارداد سفارش و شرایط گارانتی سازنده اصلی برای مدل تحویلی است.",
                    "مدت ثابتی برای گارانتی در این صفحه منتشر نشده است؛ مدت مربوطه در پیش‌فاکتور یا قرارداد قید می‌شود.",
                    "محصولات برندهای ثالث تابع شرایط گارانتی سازنده مربوط خود هستند.",
                ]},
                {"h": "نحوه درخواست خدمات", "bullets": [
                    "به info@axirack.com ایمیل بزنید و مدل، شماره سریال، شماره فاکتور/سفارش و توضیح عیب را ذکر کنید.",
                    "در صورت امکان عکس یا نتیجه آزمون را ضمیمه کنید تا بررسی سریع‌تر انجام شود.",
                    "ما با سازنده اصلی هماهنگی می‌کنیم و گام بعدی (تأمین قطعه، RMA یا تعمیر) را به‌صورت مکتوب تأیید می‌نماییم.",
                ]},
                {"h": "نکات محدودکننده", "bullets": [
                    "آسیب ناشی از نصب نادرست، تغییر غیرمجاز، مشکل برق یا حمل پس از تحویل خارج از پوشش استاندارد است.",
                    "روند بازگشت کالا و RMA پیش از ارسال مجدد، به‌صورت مکتوب توافق می‌شود.",
                ]},
            ],
            "faq": [
                ("چند سال گارانتی ارائه می‌دهید؟",
                 "مدت گارانتی بر اساس قرارداد سفارش و شرایط سازنده اصلی برای مدل تحویلی تعیین و در پیش‌فاکتور مکتوب قید می‌شود."),
                ("برای ثبت درخواست خدمات چه اطلاعاتی لازم است؟",
                 "مدل، شماره سریال، شماره فاکتور یا سفارش، توضیح عیب و در صورت امکان عکس یا نتیجه آزمون را به info@axirack.com بفرستید."),
                ("آیا گارانتی تجهیزات برندهای ثالث را پوشش می‌دهید؟",
                 "ما هماهنگی با سازنده اصلی را بر عهده می‌گیریم؛ شرایط حاکم، همان شرایط گارانتی سازنده برای مدل مربوط است."),
            ],
        },
    },
    "privacy-policy/": {
        "en": {
            "h1": "Privacy Policy",
            "title": "Privacy Policy — Axirack",
            "desc": ("How Axirack collects and uses RFQ data submitted via Forminit, what cookies and server "
                     "logs apply, and how to request deletion via info@axirack.com."),
            "lead": ("Axirack collects only the information needed to answer your B2B inquiry and prepare a "
                     "quotation. This page explains what is collected, how it is used, and how to request deletion."),
            "sections": [
                {"h": "Information collected through the RFQ form", "bullets": [
                    "The inquiry form on /contact/ is submitted over HTTPS to Forminit (forminit.com), which delivers the submission to Axirack.",
                    "Fields collected: name, email address, phone / WhatsApp number, requested models, quantity and your message (together with the source page URL).",
                    "We use this information solely to review your request, confirm specifications and reply with a quotation.",
                ]},
                {"h": "Use and sharing", "bullets": [
                    "Inquiry data is used only for quote preparation and communication about your order.",
                    "We do not sell your contact details and do not add them to unsolicited marketing lists.",
                    "Forminit acts as our form-processing provider; Axirack's sales desk (info@axirack.com) receives the inquiry.",
                ]},
                {"h": "Cookies, server logs and retention", "bullets": [
                    "The site's own JavaScript does not set advertising or tracking cookies.",
                    "Standard hosting / CDN server logs may record IP address, browser type, requested URL and timestamp for security and troubleshooting.",
                    "Inquiry data is retained as long as needed to handle the quotation and any resulting order, unless you request deletion.",
                ]},
                {"h": "Your rights and contact", "bullets": [
                    "To ask what data we hold about your inquiry, or to request correction or deletion, email info@axirack.com.",
                    "You can also reach our sales desk via WhatsApp / Telegram at +86 183 0063 2556 (Ann Li).",
                ]},
            ],
            "faq": [
                ("Where does the RFQ form send my information?",
                 "The form posts over HTTPS to Forminit (forminit.com), which forwards your inquiry to Axirack's sales inbox at info@axirack.com."),
                ("How do I delete my inquiry data?",
                 "Email info@axirack.com with the email address or phone number used in your inquiry and ask for deletion."),
            ],
        },
        "ru": {
            "h1": "Политика конфиденциальности",
            "title": "Политика конфиденциальности — Axirack",
            "desc": ("Как Axirack обрабатывает данные формы через Forminit, какие cookie и журналы сервера "
                     "применяются и как запросить удаление на info@axirack.com."),
            "lead": ("Axirack собирает только данные, необходимые для ответа на ваш B2B-запрос и подготовки "
                     "коммерческого предложения. Ниже описано, что собирается и как запросить удаление."),
            "sections": [
                {"h": "Данные формы запроса", "bullets": [
                    "Форма на странице /contact/ отправляется по HTTPS через Forminit (forminit.com), который передаёт обращение Axirack.",
                    "Собираемые поля: имя, адрес электронной почты, телефон / WhatsApp, интересующие модели, количество и текст сообщения (вместе с адресом страницы-источника).",
                    "Эти данные используются исключительно для разбора запроса, подтверждения спецификации и подготовки ответа с предложением.",
                ]},
                {"h": "Использование и передача", "bullets": [
                    "Данные запроса используются только для расчёта и связи по вашему заказу.",
                    "Мы не продаём контактные данные и не включаем их в рассылки без вашего согласия.",
                    "Forminit выступает обработчиком формы; обращение поступает в отдел продаж Axirack (info@axirack.com).",
                ]},
                {"h": "Файлы cookie, журналы и хранение", "bullets": [
                    "Собственный JavaScript сайта не устанавливает рекламные или отслеживающие файлы cookie.",
                    "Стандартные журналы хостинга / CDN могут фиксировать IP-адрес, тип браузера, запрошенный URL и время обращения для безопасности и диагностики.",
                    "Данные запроса хранятся столько, сколько нужно для обработки предложения и связанного заказа, если вы не запросили удаление.",
                ]},
                {"h": "Ваши права и контакты", "bullets": [
                    "Чтобы узнать, какие данные у нас хранятся, или запросить исправление / удаление, напишите на info@axirack.com.",
                    "Также можно связаться с отделом продаж через WhatsApp / Telegram: +86 183 0063 2556 (Ann Li).",
                ]},
            ],
            "faq": [
                ("Куда отправляются данные формы запроса?",
                 "Форма отправляется по HTTPS в Forminit (forminit.com), который пересылает ваш запрос в почту отдела продаж Axirack: info@axirack.com."),
                ("Как запросить удаление моих данных?",
                 "Напишите на info@axirack.com, указав адрес электронной почты или номер телефона, использованные в запросе, и попросите удалить данные."),
            ],
        },
        "fa": {
            "h1": "سیاست حفظ حریم خصوصی",
            "title": "سیاست حفظ حریم خصوصی — Axirack",
            "desc": ("نحوه جمع‌آوری و استفاده Axirack از داده‌های فرم استعلام از طریق Forminit، "
                     "کوکی‌ها و لاگ سرور و روش درخواست حذف داده‌ها به ایمیل info@axirack.com."),
            "lead": ("Axirack تنها اطلاعات لازم برای پاسخ به استعلام B2B و تهیه پیش‌فاکتور را جمع‌آوری می‌کند. "
                     "این صفحه توضیح می‌دهد چه داده‌هایی جمع‌آوری می‌شود و چگونه می‌توانید حذف آن را درخواست کنید."),
            "sections": [
                {"h": "اطلاعات دریافتی از فرم استعلام", "bullets": [
                    "فرم موجود در /contact/ از طریق HTTPS به Forminit (forminit.com) ارسال می‌شود و پیام به Axirack تحویل داده می‌شود.",
                    "فیلدهای جمع‌آوری‌شده: نام، ایمیل، شماره تلفن / واتس‌اپ، مدل‌های موردنظر، تعداد و متن پیام (به‌همراه آدرس صفحه مبدأ).",
                    "این اطلاعات صرفاً برای بررسی درخواست، تأیید مشخصات و ارسال پاسخ همراه پیش‌فاکتور استفاده می‌شود.",
                ]},
                {"h": "استفاده و اشتراک‌گذاری", "bullets": [
                    "داده‌های استعلام فقط برای تهیه پیش‌فاکتور و ارتباط درباره سفارش شما استفاده می‌شود.",
                    "ما اطلاعات تماس شما را نمی‌فروشیم و بدون رضایت در فهرست‌های تبلیغاتی قرار نمی‌دهیم.",
                    "Forminit پردازشگر فرم از طرف ماست و استعلام به واحد فروش Axirack (info@axirack.com) می‌رسد.",
                ]},
                {"h": "کوکی، لاگ سرور و نگهداری", "bullets": [
                    "جاوااسکریپت خود سایت کوکی تبلیغاتی یا ردیابی تنظیم نمی‌کند.",
                    "لاگ‌های استاندارد میزبان / CDN ممکن است آدرس IP، نوع مرورگر، نشانی درخواستی و زمان را برای امنیت و عیب‌یابی ثبت کنند.",
                    "داده‌های استعلام تا زمان لازم برای رسیدگی به پیش‌فاکتور و سفارش مربوط نگهداری می‌شود، مگر آنکه حذف آن را درخواست کنید.",
                ]},
                {"h": "حقوق شما و راه ارتباطی", "bullets": [
                    "برای پرسش درباره داده‌های نگهداری‌شده یا درخواست اصلاح / حذف، به info@axirack.com ایمیل بزنید.",
                    "همچنین می‌توانید از طریق واتس‌اپ/تلگرام با واحد فروش به شماره +86 183 0063 2556 (Ann Li) تماس بگیرید.",
                ]},
            ],
            "faq": [
                ("اطلاعات فرم استعلام به کجا ارسال می‌شود؟",
                 "فرم از طریق HTTPS به Forminit (forminit.com) ارسال می‌شود و استعلام شما به صندوق واحد فروش Axirack در info@axirack.com هدایت می‌گردد."),
                ("چگونه می‌توانم حذف داده‌هایم را درخواست کنم؟",
                 "به info@axirack.com ایمیل بزنید و ایمیل یا شماره تلفن به‌کاررفته در استعلام را ذکر کرده، درخواست حذف کنید."),
            ],
        },
    },
}

def breadcrumb_html(lang: str, path: str, label: str):
    """可见面包屑：首页 > 当前页（build_site.crumbs_for 不认识新增信任页）。"""
    home = C.UI[lang]["bc_home"]
    return ('<nav class="breadcrumb" aria-label="Breadcrumb"><ol>'
            '<li><a href="%s">%s</a></li>'
            '<li aria-current="page">%s</li>'
            '</ol></nav>') % (S.esc(S.abs_url(lang, "")), S.esc(home), S.esc(label))


def extra_json_ld(lang: str, path: str, spec: dict, title: str, desc: str):
    """WebPage + BreadcrumbList + FAQPage（全部可验证、无臆造事实）。"""
    url = S.abs_url(lang, path)
    blocks = [{
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": title,
        "url": url,
        "description": desc,
        "inLanguage": C.UI[lang]["html_lang"],
        "isPartOf": {"@type": "WebSite", "name": C.SITE_NAME, "url": C.BASE_URL + "/"},
    }, {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": C.UI[lang]["bc_home"],
             "item": S.abs_url(lang, "")},
            {"@type": "ListItem", "position": 2, "name": spec["h1"]},
        ],
    }]
    if spec.get("faq"):
        blocks.append({
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in spec["faq"]
            ],
        })
    return "\n".join('<script type="application/ld+json">%s</script>' % S.ld(b) for b in blocks)


def render_body(lang: str, path: str, spec: dict):
    parts = ['<main id="main">', breadcrumb_html(lang, path, spec["h1"])]
    parts.append('<section class="section page-head"><div class="container">'
                 '<h1>%s</h1><p class="lead">%s</p></div></section>'
                 % (S.esc(spec["h1"]), S.esc(spec["lead"])))
    for i, sec in enumerate(spec["sections"]):
        cls = "section sec-alt" if i % 2 else "section"
        inner = "<h2>%s</h2>" % S.esc(sec["h"])
        if sec.get("p"):
            inner += "<p>%s</p>" % S.esc(sec["p"])
        if sec.get("bullets"):
            inner += '<ul class="checks tick">%s</ul>' % "".join(
                "<li>%s</li>" % S.esc(b) for b in sec["bullets"])
        if sec.get("note"):
            inner += '<p class="note">%s</p>' % S.esc(sec["note"])
        parts.append('<section class="%s"><div class="container">%s</div></section>' % (cls, inner))
    if spec.get("faq"):
        pairs = [(S.esc(q), S.esc(a)) for q, a in spec["faq"]]
        parts.append(S.faq_html(lang, pairs))
    parts.append(S.banner(lang, path))
    parts.append("</main>\n")
    return "\n".join(parts)


def build_page(lang: str, path: str, spec: dict):
    """完全复用 build_site.py 的页面外壳、样式、导航、页脚与悬浮控件。"""
    title = S.norm_tdk(spec["title"])
    desc = S.norm_tdk(spec["desc"])
    extra = extra_json_ld(lang, path, spec, title, desc)
    html = (S.head(lang, path, extra_ld=extra, title=title, desc=desc)
            + '<body>\n<a class="skip" href="#main">%s</a>\n' % C.UI[lang]["skip"]
            + S.header(lang, path)
            + render_body(lang, path, spec)
            + S.footer(lang, path)
            + S.wa_float(lang)
            + S.quote_modal(lang)
            + '<script src="%s"></script>\n</body>\n</html>\n'
            % S.asset(lang, path, "assets/js/main.js"))
    return html


def write_files(out_dir: Path):
    count = 0
    for path, by_lang in PAGE_SPECS.items():
        for lang in C.LANGS:
            spec = by_lang[lang]
            rel = S.file_path(lang, path)
            # 统一按 posix 相对路径拼接，Windows 下同样正确
            target = out_dir.joinpath(*rel.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(build_page(lang, path, spec), encoding="utf-8", newline="\n")
            print(f"[WRITE] {rel}")
            count += 1
    print(f"[OK] trust/compliance pages: {count} files ({len(PAGE_SPECS)} paths x {len(C.LANGS)} languages)")
    return count


def selfcheck(out_dir: Path):
    """检查生成页面的 canonical / hreflang / JSON-LD / 关键合规表述。"""
    for path in PAGE_SPECS:
        for lang in C.LANGS:
            rel = S.file_path(lang, path)
            text = (out_dir.joinpath(*rel.split("/"))).read_text(encoding="utf-8")
            canonical = '<link rel="canonical" href="%s">' % S.abs_url(lang, path)
            assert canonical in text, f"{rel}: canonical 自引用缺失"
            assert text.count('rel="alternate" hreflang=') == 4, f"{rel}: hreflang 四元组缺失"
            for typ in ("WebPage", "BreadcrumbList", "FAQPage"):
                assert '"@type":"%s"' % typ in text, f"{rel}: 缺 {typ} JSON-LD"
            assert "{BRAND}" not in text, f"{rel}: 残留占位符"
    # 隐私政策必须写明 Forminit 与删除联系邮箱
    priv = (out_dir / "privacy-policy" / "index.html").read_text(encoding="utf-8")
    for token in ("Forminit", "forminit.com", "info@axirack.com", "name", "email", "phone"):
        assert token in priv, f"privacy-policy: 缺 {token}"
    # 禁止臆造认证编号 / 保修年限 / 物流时效承诺
    import re
    for path in PAGE_SPECS:
        for lang in C.LANGS:
            rel = S.file_path(lang, path)
            text = (out_dir.joinpath(*rel.split("/"))).read_text(encoding="utf-8")
            assert not re.search(r"ISO\s*9\d{4}|CE\s*\d{4}|UL\s*\d{4}", text), f"{rel}: 疑似臆造认证编号"
    print("[self-check] OK: canonical / hreflang / JSON-LD / Forminit / 保守表述均通过")


def main():
    ap = argparse.ArgumentParser(description="生成 Axirack 6 个信任/合规页（en/ru/fa）")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT,
                    help="输出站点根目录（默认 site/；可传 gh-repo/）")
    ap.add_argument("--check-only", action="store_true", help="只自检已生成页面")
    args = ap.parse_args()
    out = args.out_dir.resolve()
    if not args.check_only:
        write_files(out)
    selfcheck(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
