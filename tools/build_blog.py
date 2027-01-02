# -*- coding: utf-8 -*-
"""
build_blog.py — five real English buying guides plus trilingual blog indexes.

Why this module exists
----------------------
``build_site.body_blog()`` renders the blog index from ``C.BLOG_TOPICS`` as
"Catalog in preparation" topic cards, and no article pages existed.  This
builder replaces the placeholder index in all three languages and writes five
substantive English articles under ``/blog/<slug>/``.

Each article also gets a short localized landing page at ``/ru/blog/<slug>/``
and ``/fa/blog/<slug>/``.  That keeps the site's hreflang quartets complete
(en/ru/fa/x-default) and avoids ``HREFLANG_BROKEN`` in the SEO audit, while
the full technical text stays in English as requested.

Run after build_site.py / build_products.py / build_jmsd.py / build_v8.py
(it also applies the v14 product-detail enhancement to all generated detail
pages, idempotently).  Invoked from tools/rebuild.py.
"""
from __future__ import annotations

import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

import site_content as C
import build_site as B
import build_products as BP

SITE = B.SITE
BLOG_MARKER = "<!-- v14 blog guide -->"

# ---------------------------------------------------------------------------
# Article data.  Every internal link points to a category page that exists in
# C.CATS; no fabricated performance figures, certifications or warranties.
# ---------------------------------------------------------------------------
ARTICLES = [
    {
        "slug": "dac-vs-aoc-cable-selection",
        "title": "DAC vs AOC: How to Choose the Right Short-Reach Cable",
        "desc": ("Compare direct attach copper (DAC) and active optical cable (AOC) "
                 "assemblies for switch-to-server links: reach, power, bend radius "
                 "and compatibility."),
        "cat": "dac-aoc-cables",
        "ru": {
            "title": "DAC или AOC: выбор кабеля для сервера и коммутатора",
            "lead": ("Сравнение медных кабелей прямого подключения (DAC) и активных "
                     "оптических кабелей (AOC): дальность, энергопотребление, радиус "
                     "изгиба и проверка совместимости."),
            "points": ["DAC — медная сборка для близких стоек",
                       "AOC — оптическая сборка для более длинных трасс внутри зала",
                       "Сверяйте тип порта, скорость и кодировку с документацией устройства"],
        },
        "fa": {
            "title": "DAC یا AOC: انتخاب کابل کوتاه برای اتصال سرور و سوییچ",
            "lead": ("مقایسه‌ی کابل مسی اتصال مستقیم (DAC) و کابل نوری فعال (AOC) از نظر "
                     "برد، مصرف برق، شعاع خمیدگی و بررسی سازگاری."),
            "points": ["DAC: کابل مسی برای رک‌های نزدیک",
                       "AOC: کابل نوری برای مسیرهای طولانی‌تر درون اتاق سرور",
                       "نوع پورت، سرعت و کدگذاری را با مستندات دستگاه مطابقت دهید"],
        },
        "sections": [
            ("Two different ways to carry the same signal", [
                "A direct attach copper (DAC) cable is a twinax copper assembly with "
                "transceiver housings molded into both ends. It plugs straight into an "
                "SFP, SFP+, SFP28, QSFP+ or QSFP28 cage and carries the electrical signal "
                "without separate optical modules. An active optical cable (AOC) has the "
                "same kind of end connectors, but converts the signal to light inside the "
                "assembly and uses optical fibre for the run.",
                "Because both types present a standard pluggable interface, they are often "
                "listed side by side. They are not interchangeable in physical behaviour: "
                "copper and optics differ in distance, thickness, power draw and how they "
                "tolerate bends and electromagnetic interference.",
            ]),
            ("Where a DAC is usually the better fit", [
                "DAC assemblies are commonly used inside one cabinet or between adjacent "
                "cabinets, where the run is short and port cost matters. A passive copper "
                "assembly has no separate optical conversion at either end, which keeps "
                "the link simple. The trade-off is a thicker, less flexible cable: copper "
                "twinax has a larger bend radius than fibre and becomes harder to route "
                "as speed increases.",
                "In dense server rows, plan the cable path before ordering. Tight bends "
                "behind a server or a high-density patch panel can stress a copper "
                "assembly and block neighbouring ports.",
            ]),
            ("Where an AOC is usually the better fit", [
                "An AOC is typically chosen when the distance or routing conditions go "
                "beyond what a copper lead handles comfortably. The optical fibre is "
                "thinner and lighter, so it is easier to dress through crowded cable "
                "managers and across an aisle. It also avoids copper's susceptibility "
                "to electromagnetic interference from nearby power cabling.",
                "An AOC contains active electronics in its end housings, so it draws "
                "power from the host port. Check the host platform's supported cable "
                "types and power budget before specifying AOC for a large deployment.",
            ]),
            ("Checklist before you request a quote", [
                "Confirm the exact port form factor and data rate on both ends (for "
                "example SFP+ to SFP+ or QSFP28 to QSFP28).",
                "Confirm the required length, the connector orientation and any "
                "clearance needed for bends at each end.",
                "Check whether the switch or server vendor requires coded cables, and "
                "state the host model in your RFQ.",
                "Decide whether the installation needs passive copper, active copper "
                "or an active optical assembly based on the actual link path.",
            ]),
        ],
        "links": [
            ("DAC & AOC High-Speed Cables", "products/dac-aoc-cables/"),
            ("Optical Transceivers", "products/optical-transceivers/"),
        ],
    },
    {
        "slug": "os2-om3-om4-patch-cord-selection",
        "title": "OS2, OM3 and OM4 Patch Cords: A Buyer's Selection Guide",
        "desc": ("How to choose between OS2 single-mode and OM3/OM4 multimode fibre patch "
                 "cords, plus connector polish, jacket rating and length planning."),
        "cat": "cabling",
        "ru": {
            "title": "Патч-корды OS2, OM3 и OM4: руководство по выбору",
            "lead": ("Как выбрать между одномодовым OS2 и многомодовым OM3/OM4, а также "
                     "что учесть при выборе полировки разъёма, оболочки и длины."),
            "points": ["OS2 — одномодовое волокно для магистралей",
                       "OM3 и OM4 — многомодовое волокно для коротких высокоскоростных линий",
                       "Полировка UPC и APC не взаимозаменяемы без согласования"],
        },
        "fa": {
            "title": "پچ‌کورد OS2، OM3 و OM4: راهنمای انتخاب",
            "lead": ("انتخاب میان فیبر تک‌مد OS2 و فیبر چندمد OM3/OM4، همراه با نکات مربوط "
                     "به پولیش کانکتور، روکش و طول کابل."),
            "points": ["OS2: فیبر تک‌مد برای مسیرهای بلند و بک‌بون",
                       "OM3 و OM4: فیبر چندمد برای لینک‌های کوتاه‌تر پرسرعت",
                       "پولیش UPC و APC را بدون تأیید سازگاری مخلوط نکنید"],
        },
        "sections": [
            ("Start with the fibre type already installed", [
                "The first question is not which grade is 'best', but which fibre the "
                "existing link uses. OS2 is a single-mode fibre grade used for long "
                "distances and campus or building backbones. OM3 and OM4 are "
                "laser-optimised multimode grades used for shorter, high-speed links "
                "inside data halls and equipment rooms.",
                "Mixing single-mode and multimode fibre on one link causes loss and "
                "unreliable operation. Match the patch cord grade to the trunk cable, "
                "the installed transceivers and the link budget documented for the "
                "project.",
            ]),
            ("OM3 versus OM4", [
                "Both OM3 and OM4 are 50 µm multimode fibre grades designed for "
                "laser-based transmission. OM4 has tighter bandwidth specifications "
                "than OM3, which supports longer reaches at the same data rate. In "
                "practice, the choice is driven by the transceiver type, the distance "
                "and the design margin agreed in the project specification.",
                "Always verify the supported reach against the transceiver data sheet "
                "and the applicable link budget rather than relying on a generic "
                "distance table.",
            ]),
            ("Connectors, polish and jacket", [
                "LC is the common duplex and parallel patch-panel termination on modern "
                "equipment; SC, ST and FC still appear in older ODF and campus plant; "
                "MPO is used for high-density parallel links. State the connector on "
                "both ends and the polish type (UPC or APC) explicitly — mixing polish "
                "types on the same fibre pair is a common installation fault.",
                "Choose the jacket according to where the cord is installed: low-smoke "
                "zero-halogen (LSZH) is often requested for public and occupied areas, "
                "while OFNR or CMR riser ratings are specified for vertical runs. "
                "Follow local building rules and the project's fire specification.",
            ]),
            ("Length planning", [
                "Short in-cabinet patch leads keep slack under control and avoid "
                "blocking airflow. Longer runs to neighbouring cabinets, across an "
                "aisle or through a riser should be measured along the actual cable "
                "path, including service loops and bend radius, before ordering.",
                "Send the connector pair, core count, fibre grade, jacket and exact "
                "length to our team for a written quotation.",
            ]),
        ],
        "links": [
            ("Structured Cabling", "products/cabling/"),
            ("Optical Transceivers", "products/optical-transceivers/"),
            ("Fiber Switches", "products/fiber-switches/"),
        ],
    },
    {
        "slug": "gpu-server-rack-and-power-planning",
        "title": "Rack and Power Planning for GPU Servers",
        "desc": ("A practical pre-order checklist for GPU server deployments: rack depth, "
                 "airflow, power headroom, PDU layout and cable management."),
        "cat": "gpu",
        "ru": {
            "title": "Планирование стойки и питания для GPU-серверов",
            "lead": ("Чек-лист перед заказом GPU-серверов: глубина стойки, воздушный поток, "
                     "запас по мощности, расположение PDU и укладка кабелей."),
            "points": ["Проверьте глубину, высоту и массу шасси",
                       "Рассчитайте питание по паспортной мощности БП, а не по средней нагрузке",
                       "Заложите запас по воздуху и разделение холодного и горячего коридоров"],
        },
        "fa": {
            "title": "برنامه‌ریزی رک و تغذیه برای سرورهای GPU",
            "lead": ("چک‌لیست پیش از سفارش سرورهای GPU: عمق رک، جریان هوا، حاشیه توان، "
                     "چیدمان PDU و مدیریت کابل."),
            "points": ["عمق، ارتفاع و وزن شاسی را بررسی کنید",
                       "توان را بر اساس توان نامی منبع تغذیه حساب کنید، نه میانگین بار",
                       "مسیر هوای سرد و گرم و فضای کافی برای تهویه در نظر بگیرید"],
        },
        "sections": [
            ("Physical fit comes first", [
                "Accelerated compute chassis are often deeper and heavier than standard "
                "rack servers. Before placing an order, verify the rack's usable depth, "
                "rail compatibility, vertical clearance and load rating, as well as "
                "door clearance for rear service access.",
                "Weight also affects handling: plan lifting support and rack anchoring "
                "for the fully configured system, including drives, memory and "
                "accelerators.",
            ]),
            ("Airflow and thermal paths", [
                "Most rack servers move air from front to rear. Keep the cold aisle and "
                "hot aisle separated, avoid blanking gaps that allow hot air to recirculate, "
                "and confirm that the chassis intake is not obstructed by cable bundles "
                "or poorly fitted blanking panels.",
                "High-density GPU nodes can require more cooling capacity than a "
                "general-purpose rack. Review the room's cooling design with the "
                "facility team before committing to a deployment layout.",
            ]),
            ("Power budgeting and PDU layout", [
                "Size the power feed from the nameplate rating of the power supplies "
                "and the number of power feeds per rack, not from an estimated average "
                "load. Check the phase balance across the rack and the socket types "
                "on the PDUs so that every power cord lands on a compatible outlet.",
                "Where redundant power is required, connect the two supplies to "
                "independent feeds and confirm that the PDU capacity covers the "
                "configured chassis without relying on overload margins.",
            ]),
            ("Network and storage cabling", [
                "GPU nodes often need high-bandwidth front-end and back-end connections. "
                "Map the switch ports, DAC/AOC or optical runs and storage links before "
                "installation so that cable bundles do not block airflow or exhaust "
                "handles.",
                "Share the chassis model, rack dimensions, power availability and "
                "target network topology in your RFQ so the proposed configuration "
                "matches the site.",
            ]),
        ],
        "links": [
            ("GPU & AI Compute", "products/gpu/"),
            ("Servers", "products/servers/"),
            ("DAC & AOC High-Speed Cables", "products/dac-aoc-cables/"),
            ("Structured Cabling", "products/cabling/"),
        ],
    },
    {
        "slug": "optical-transceiver-compatibility-checklist",
        "title": "Optical Transceiver Compatibility Checklist Before You Order",
        "desc": ("A structured checklist for verifying form factor, speed, wavelength, "
                 "fibre type, reach and switch coding before buying optical modules."),
        "cat": "optical-transceivers",
        "ru": {
            "title": "Чек-лист совместимости оптического трансивера",
            "lead": ("Что проверить до покупки: форм-фактор, скорость, длина волны, тип "
                     "волокна, дальность и кодировка под конкретный коммутатор."),
            "points": ["Форм-фактор и скорость должны совпадать с портом устройства",
                       "Длина волны и тип волокна должны соответствовать линии",
                       "Кодировку под модель коммутатора подтверждают письменно"],
        },
        "fa": {
            "title": "چک‌لیست سازگاری ماژول نوری پیش از سفارش",
            "lead": ("مواردی که پیش از خرید باید بررسی شوند: فرم‌فاکتور، سرعت، طول موج، "
                     "نوع فیبر، برد و کدگذاری مربوط به سوییچ."),
            "points": ["فرم‌فاکتور و سرعت باید با پورت دستگاه مطابقت داشته باشند",
                       "طول موج و نوع فیبر باید با مسیر نوری سازگار باشند",
                       "کدگذاری برای مدل سوییچ به‌صورت کتبی تأیید می‌شود"],
        },
        "sections": [
            ("Form factor and data rate", [
                "Start with the port on the switch, router or server: SFP, SFP+, SFP28, "
                "QSFP+ or QSFP28. The module's form factor and signalling rate must "
                "match the port. A module that physically fits but runs at a different "
                "rate will not solve the link requirement.",
            ]),
            ("Wavelength and fibre plant", [
                "Check whether the installed cable is single-mode or multimode, then "
                "match the module's wavelength and connector to that plant. Single-mode "
                "and multimode modules are not interchangeable across the same fibre "
                "without changing the link design. Verify connector type and polish "
                "at the patch panel as well as the port side.",
            ]),
            ("Reach and optical budget", [
                "The stated reach of a module assumes a defined fibre type and link "
                "conditions. Real links also include connectors, splices and patch "
                "panels, all of which add loss. Compare the transceiver's transmit and "
                "receive specifications with the measured or designed loss of the "
                "installed path, and leave a reasonable engineering margin.",
            ]),
            ("Coding, host compatibility and testing", [
                "Many switch platforms check the EEPROM identification data of an "
                "inserted module. State the exact host brand, model and software "
                "version in your inquiry so compatibility can be confirmed in writing "
                "before shipping.",
                "For a new deployment, test a sample module in the actual host device "
                "and verify link status, error counters and optics diagnostics before "
                "releasing a volume order.",
            ]),
        ],
        "links": [
            ("Optical Transceivers", "products/optical-transceivers/"),
            ("Fiber Switches", "products/fiber-switches/"),
            ("Structured Cabling", "products/cabling/"),
        ],
    },
    {
        "slug": "enterprise-switch-port-planning",
        "title": "Enterprise Switch Port Planning: A Practical Framework",
        "desc": ("How to count access ports, uplinks, PoE load and management needs when "
                 "specifying enterprise switches for a campus or server room."),
        "cat": "enterprise-switches",
        "ru": {
            "title": "Планирование портов корпоративного коммутатора",
            "lead": ("Как рассчитать число портов доступа, аплинки, бюджет PoE и требования "
                     "к управлению при выборе коммутатора для офиса или серверной."),
            "points": ["Учитывайте все оконечные устройства и запас на рост",
                       "Отдельно планируйте аплинки и резервные соединения",
                       "Проверьте бюджет PoE и требования к уровню управления"],
        },
        "fa": {
            "title": "برنامه‌ریزی پورت‌های سوییچ سازمانی",
            "lead": ("روش شمارش پورت‌های دسترسی، لینک‌های بالارو، بودجه PoE و نیازهای "
                     "مدیریتی هنگام انتخاب سوییچ برای شبکه سازمانی."),
            "points": ["همه‌ی دستگاه‌های پایانی و ظرفیت رشد را بشمارید",
                       "لینک‌های بالارو و اتصالات پشتیبان را جداگانه برنامه‌ریزی کنید",
                       "بودجه PoE و سطح مدیریت مورد نیاز را بررسی کنید"],
        },
        "sections": [
            ("Inventory the endpoints first", [
                "List every device that needs a wired port: workstations, access points, "
                "IP cameras, phones, printers and server or storage interfaces. Add a "
                "documented growth allowance so the switch does not run out of ports "
                "during the first expansion.",
                "Group endpoints by location and cable run. This makes it easier to "
                "decide how many switches belong in each wiring closet and which "
                "ports should be reserved for future drops.",
            ]),
            ("Copper access and fibre uplinks", [
                "Copper RJ45 ports remain the standard for endpoint access, while fibre "
                "uplinks connect wiring closets to the distribution or core layer. "
                "Count the required uplink ports explicitly and reserve capacity for "
                "redundant paths where the network design calls for them.",
                "If the distance between cabinets or buildings exceeds copper's "
                "practical reach, plan fibre runs and the matching transceiver or "
                "DAC/AOC assembly at the same time.",
            ]),
            ("PoE budget and power availability", [
                "When powering access points, cameras or phones over Ethernet, check "
                "both the number of PoE ports and the total PoE power budget of the "
                "switch. Port count alone does not tell you how many devices can be "
                "powered simultaneously at full draw.",
                "Confirm rack power feeds and PDU capacity alongside the switch "
                "selection, and check the power budget of the complete stack or "
                " chassis.",
            ]),
            ("Management, segmentation and next steps", [
                "Decide whether the site needs unmanaged plug-and-play switching or "
                "managed features such as VLANs, link aggregation and traffic "
                "monitoring. Document the port map before installation so the "
                "commissioning team can validate every drop.",
                "Send your endpoint count, PoE requirement, uplink topology and "
                "preferred management level with your RFQ and we will propose "
                "available models and written pricing.",
            ]),
        ],
        "links": [
            ("Enterprise Switches", "products/enterprise-switches/"),
            ("Fiber Switches", "products/fiber-switches/"),
            ("Structured Cabling", "products/cabling/"),
            ("Network Security & Load Balancing", "products/network-security/"),
        ],
    },
]

BY_SLUG = {a["slug"]: a for a in ARTICLES}


def _esc(text):
    return B._esc(text)


def _article_url(lang, slug):
    return B.abs_url(lang, "blog/%s/" % slug)


def _bc_html(crumbs):
    items = []
    for i, (label, url) in enumerate(crumbs):
        last = i == len(crumbs) - 1
        if url and not last:
            items.append('<li><a href="%s">%s</a></li>' % (url, _esc(label)))
        else:
            items.append('<li aria-current="page">%s</li>' % _esc(label))
    return ('<nav class="breadcrumb" aria-label="Breadcrumb"><ol>%s</ol></nav>'
            % "".join(items))


def _article_page(lang, art):
    """Full English guide (en) or short localized landing page (ru / fa)."""
    path = "blog/%s/" % art["slug"]
    loc = art["ru"] if lang == "ru" else (art["fa"] if lang == "fa" else None)
    title = art["title"] if lang == "en" else "%s — Axirack" % loc["title"]
    desc = art["desc"] if lang == "en" else loc["lead"]
    crumbs = [(C.UI[lang]["bc_home"], B.abs_url(lang, "")),
              (C.UI[lang]["nav_blog"], B.abs_url(lang, "blog/")),
              (art["title"] if lang == "en" else loc["title"], None)]
    ld_blocks = [B.breadcrumb_ld(lang, path, crumbs)]
    if lang == "en":
        ld_blocks.append(B.ld({
            "@context": "https://schema.org", "@type": "BlogPosting",
            "headline": art["title"], "description": art["desc"],
            "mainEntityOfPage": B.abs_url("en", path),
            "author": {"@type": "Organization", "name": C.SITE_NAME},
            "publisher": {"@type": "Organization", "name": C.SITE_NAME},
            "inLanguage": "en", "datePublished": B.TODAY, "dateModified": B.TODAY,
        }))
    head = B.head(lang, path, "".join('<script type="application/ld+json">%s</script>\n' % b
                                      for b in ld_blocks),
                  title=title, desc=desc)
    t = C.UI[lang]
    page = (head + '<body>\n<a class="skip" href="#main">%s</a>\n' % t["skip"]
            + B.header(lang, path) + '<main id="main">\n' + _bc_html(crumbs))
    if lang == "en":
        page += ('<section class="section page-head"><div class="container">'
                 '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
                 % (_esc(art["title"]), _esc(art["desc"])))
        page += '<article class="section"><div class="container blog-article">\n'
        for heading, paras in art["sections"]:
            page += "<h2>%s</h2>\n" % _esc(heading)
            page += "".join("<p>%s</p>\n" % _esc(p) for p in paras)
        page += '<h2>Related product lines</h2><ul class="blog-links">'
        for label, target in art["links"]:
            page += '<li><a href="%s">%s <span class="arr">→</span></a></li>' % (
                B.href(lang, path, target), _esc(label))
        page += ('</ul><p class="note">Need a quotation or compatibility check? '
                 '<a href="%s">%s <span class="arr">→</span></a></p>\n'
                 % (B.href(lang, path, "contact/"), _esc(t["nav_contact"])))
        page += '</div></article>\n'
    else:
        read_en = ("Read the full guide in English" if lang == "en" else
                   ("Читать полную статью на английском" if lang == "ru" else
                    "مطالعه‌ی کامل مقاله به زبان انگلیسی"))
        page += ('<section class="section page-head"><div class="container">'
                 '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
                 % (_esc(loc["title"]), _esc(loc["lead"])))
        page += '<article class="section"><div class="container blog-article">\n'
        page += '<ul class="checks tick">%s</ul>\n' % "".join(
            "<li>%s</li>" % _esc(p) for p in loc["points"])
        page += ('<p class="note"><a href="%s">%s <span class="arr">→</span></a></p>\n'
                 % (B.href(lang, path, "blog/%s/" % art["slug"]), _esc(read_en)))
        page += '<h2>%s</h2><ul class="blog-links">' % _esc(t["nav_products"])
        for label, target in art["links"]:
            cat = C.CAT_BY_SLUG.get(target.strip("/").split("/")[-1])
            name = cat["name"][lang] if cat else label
            page += '<li><a href="%s">%s <span class="arr">→</span></a></li>' % (
                B.href(lang, path, target), _esc(name))
        page += "</ul></div></article>\n"
    page += B.banner(lang, path) + "</main>\n"
    page += (B.footer(lang, path) + B.wa_float(lang) + B.quote_modal(lang)
             + '<script src="%s"></script>\n</body>\n</html>\n'
             % B.asset(lang, path, "assets/js/main.js"))
    return page


BLOG_CSS = """
/* ---- v14 blog guide index & article layout (build_blog.py) ---- */
.topic-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }
.topic-card { display: flex; flex-direction: column; gap: 10px; padding: 20px; }
.topic-card h3 { font-size: 1.02rem; line-height: 1.4; }
.topic-card h3 a { color: var(--navy); text-decoration: none; }
.topic-card h3 a:hover { color: var(--accent); }
.topic-card p { margin: 0; font-size: 0.9rem; color: var(--muted); line-height: 1.55; }
.blog-article { max-width: 880px; }
.blog-article h2 { margin: 28px 0 10px; }
.blog-article p { line-height: 1.7; }
.blog-links { list-style: none; margin: 14px 0; padding: 0; }
.blog-links li { padding: 6px 0; }
.blog-links a { color: var(--navy); font-weight: 600; text-decoration: none; }
.blog-links a:hover { color: var(--accent); }
"""


def _inject_css():
    css_path = os.path.join(SITE, "assets", "css", "style.css")
    if not os.path.isfile(css_path):
        return False
    with open(css_path, encoding="utf-8") as f:
        css = f.read()
    marker = "/* ---- v14 blog guide index & article layout (build_blog.py) ---- */"
    if marker in css:
        return False
    with open(css_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(BLOG_CSS)
    return True


def _index_page(lang):
    path = "blog/"
    t = C.UI[lang]
    title, desc = B.tdk(lang, path)
    # Audit rule JSONLD_NO_BREADCRUMB: every non-home page carries a
    # BreadcrumbList (Home / Blog, per-language URLs).
    crumbs = [(t["bc_home"], B.abs_url(lang, "")),
              (t["nav_blog"], None)]
    breadcrumb_ld = ('<script type="application/ld+json">%s</script>\n'
                     % B.breadcrumb_ld(lang, path, crumbs))
    page = (B.head(lang, path, extra_ld=breadcrumb_ld, title=title, desc=desc)
            + '<body>\n<a class="skip" href="#main">%s</a>\n' % t["skip"]
            + B.header(lang, path) + '<main id="main">\n' + B.bc_html(lang, path))
    page += ('<section class="section page-head"><div class="container">'
             '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
             % (_esc(t["nav_blog"]), _esc(desc)))
    page += BLOG_MARKER + '<section class="section"><div class="container"><ul class="topic-list">'
    for art in ARTICLES:
        loc = art["ru"] if lang == "ru" else (art["fa"] if lang == "fa" else None)
        heading = art["title"] if lang == "en" else loc["title"]
        teaser = art["desc"] if lang == "en" else loc["lead"]
        page += ('<li><article class="topic-card card"><h3><a href="%s">%s</a></h3>'
                 '<p>%s</p><span class="more">%s <span class="arr">→</span></span>'
                 '</article></li>'
                 % (B.href(lang, path, "blog/%s/" % art["slug"]),
                    _esc(heading), _esc(teaser), _esc(t["view_products"])))
    page += ('</ul><p class="note blog-note">%s <a href="%s">%s <span class="arr">→</span></a></p>'
             '</div></section>\n'
             % (_esc(t["blog_note"]), B.href(lang, path, "contact/"), _esc(t["nav_contact"])))
    page += B.banner(lang, path) + "</main>\n"
    page += (B.footer(lang, path) + B.wa_float(lang) + B.quote_modal(lang)
             + '<script src="%s"></script>\n</body>\n</html>\n'
             % B.asset(lang, path, "assets/js/main.js"))
    return page


def main():
    print("== build_blog ==")
    _inject_css()
    n = 0
    for lang in C.LANGS:
        B.write_file(B.file_path(lang, "blog/"), _index_page(lang))
        n += 1
        for art in ARTICLES:
            B.write_file(B.file_path(lang, "blog/%s/" % art["slug"]), _article_page(lang, art))
            n += 1
    print("blog pages generated: %d (%d guides x %d langs + %d indexes)"
          % (n, len(ARTICLES), len(C.LANGS), len(C.LANGS)))
    # v14 product detail enhancement (idempotent, post-dates all builders)
    enhanced = BP.enhance_detail_files()
    print("detail pages enhanced/checked: %d" % enhanced)
    broken = B.check_links()
    print("Broken internal links: %d %s" % (len(broken), broken[:5]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
