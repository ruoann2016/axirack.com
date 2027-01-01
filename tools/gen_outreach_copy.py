# -*- coding: utf-8 -*-
"""生成站外平台发布文案包 —— 从 site_content.py 事实源直接抽取，杜绝手工转写出错。

用法： python tools/gen_outreach_copy.py
输出： website/10-站外平台发布文案包.md
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site_content as sc  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "10-站外平台发布文案包.md")

LANG_LABEL = {"en": "English", "ru": "Русский", "fa": "فارسی"}


def company_profile(lg):
    """按语言拼出公司简介三个长度版本。"""
    a = sc.ABOUT[lg]
    p1 = a["p1"]
    strengths = a["strengths"]
    lines = []
    lines.append("### 短版（≤120 字符 / 社交简介、目录平台一句话）")
    lines.append("")
    lines.append("```")
    lines.append(p1.split(". ")[0].rstrip(".") + ".")
    lines.append("```")
    lines.append("")
    lines.append("### 中版（约 300–400 字符 / LinkedIn 公司页、Yandex Business、Made-in-China）")
    lines.append("")
    lines.append("```")
    lines.append(p1)
    lines.append("")
    lines.append("- " + strengths[0])
    lines.append("- " + strengths[1])
    lines.append("- " + strengths[2])
    lines.append("```")
    lines.append("")
    lines.append("### 长版（完整介绍 / 官网 About、平台公司档案、新闻稿模板）")
    lines.append("")
    lines.append("```")
    lines.append(p1)
    lines.append("")
    lines.append("**" + a["strengths_h"] + "**")
    lines.append("")
    for s in strengths:
        lines.append("- " + s)
    lines.append("")
    lines.append("**" + a["how_h"] + "**")
    lines.append("")
    for h in a["how"]:
        lines.append("- " + h)
    lines.append("")
    lines.append("**" + a["promise_h"] + "**")
    lines.append("")
    lines.append("- " + a["promise"])
    lines.append("```")
    return "\n".join(lines)


def contacts_block(lg):
    t = sc.TRUST
    c = t.get(lg, t.get("en"))
    rows = ["| 项目 | 值 |", "|---|---|"]
    rows.append(f"| Website | {sc.BASE_URL} |")
    rows.append(f"| Email | {sc.EMAIL} |")
    rows.append(f"| Contact | {sc.CONTACT_PERSON} |")
    rows.append(f"| WeChat | {sc.WEECHAT_ID} |")
    rows.append(f"| Telegram | {sc.TELEGRAM_LINK} |")
    rows.append(f"| Location | {sc.LOCATION} |")
    return "\n".join(rows)


def main():
    parts = []
    parts.append("# Axirack 站外平台发布文案包\n")
    parts.append("> 本文件由 `tools/gen_outreach_copy.py` 从 `tools/site_content.py` 事实源自动生成，"
                 "文案与站内完全一致。**发布站外平台时直接复制对应段落**，不要另写，避免口径不一。\n")
    parts.append("生成时间：2027-01-01 ｜ 站点：https://axirack.com\n")
    parts.append("\n---\n")

    # 1. 三语公司介绍
    parts.append("\n## 一、公司简介（三语，可直接复制）\n")
    for lg in ("en", "ru", "fa"):
        parts.append(f"\n### {LANG_LABEL[lg]}\n")
        parts.append(company_profile(lg))
        parts.append("\n")

    # 2. 联系方式矩阵
    parts.append("\n---\n")
    parts.append("\n## 二、联系方式矩阵（所有平台统一填写，不要改写）\n")
    parts.append(contacts_block("en"))
    parts.append("\n")

    # 3. 13 条产品线的三语描述
    parts.append("\n---\n")
    parts.append("\n## 三、13 条产品线描述（目录平台 / 行业黄页 / 分类页通用）\n")
    parts.append("\n> 每条含 `name`（分类名）、`short`（一句话）、`intro`（一段话）。"
                 "填 B2B 平台的分类描述时用 `short`，填公司介绍段落用 `intro`。\n")
    for cat in sc.CATS:
        parts.append(f"\n### {cat['name']['en']}  ·  `{cat['slug']}`\n")
        for lg in ("en", "ru", "fa"):
            parts.append(f"\n**{LANG_LABEL[lg]}**\n")
            parts.append(f"- Short: {cat['short'][lg]}")
            parts.append(f"- Intro: {cat['intro'][lg]}")
            parts.append("")
        if cat.get("products"):
            parts.append("\n代表型号：\n")
            for p in cat["products"][:7]:
                parts.append(f"- {p['model']} — {' / '.join(p['params'])}")
            parts.append("")

    # 4. 平台投放指令
    parts.append("\n---\n")
    parts.append("\n## 四、平台投放指令（按优先级）\n")
    parts.append("""
### P0 —— 必须做（一次性，收益最大）

| # | 平台 | 动作 | 复制上文哪一段 | 验收 |
|---|---|---|---|---|
| 1 | **Google Search Console** | 添加资源 `https://axirack.com/`（网址前缀）→ DNS 验证 → 提交 `https://axirack.com/sitemap.xml` | 无 | GSC 覆盖状态「有效」 |
| 2 | **Bing Webmaster Tools** | 从 GSC 一键导入 → 提交 sitemap → **IndexNow 填 key `01999dcebdb745b3`** | 无 | 索引状态可见、IndexNow 状态「已验证」 |
| 3 | **Yandex Webmaster** | 验证 `https://axirack.com/` → 提交 sitemap → 单独提交 `https://axirack.com/fa/` 与 `https://axirack.com/ru/` | 无 | 站点地图状态「已处理」 |
| 4 | **LinkedIn 公司页** | 新建 `Axirack` 公司页 | 公司简介·中版(en) + 产品线表格 | 关注数 > 0，页面无「Add employees」占位 |
| 5 | **VK** | 建企业组 `Axirack`，发 3 条产品动态（俄语区 B2B 主战场） | 公司简介·中版(ru) + 3 条产品线 short | 群组通过审核 |
| 6 | **Telegram 频道** | 建公开频道 + 机器人在**个人私聊**也可用 | 公司简介·中版(en) | 频道可公开访问 |
| 7 | **Made-in-China** | 免费展位（优先于付费） | 公司简介·中版(en) + 产品线 | 展位通过审核并可搜索 |

### P1 —— 30 天内做

| # | 平台 | 动作 | 说明 |
|---|---|---|---|
| 8 | **Yandex Business** | 注册企业档案 | 俄语区地图/目录流量入口 |
| 9 | **Google Business Profile** | 若有实体办公地址再开 | 无实体地址会降权，不建议凭空捏造 |
| 10 | **Alibaba 国际站 / Global Sources** | 开店 | 付费，但自带 B2B 买家流量 |
| 11 | **Baidu 爱采购 / 1688** | 开店 | 服务中文区与俄语中亚买家 |
| 12 | **行业目录** | ServerMarket / Channel Futures / Find-A-Vendor | 提交公司档案 + 链接回官网 |
| 13 | **GitHub** | 建 `axirack` 组织 + 公开 `axirack.com` 仓库 | 对海外技术买家建立可信度，同时承载 Actions 自动化 |
| 14 | **Reddit / Hacker News** | 只发技术型内容（100G 光模块选型、leaf-spine 光预算），不发硬广 | 技术社区对广告免疫 |

### P2 —— 持续做

- 每月至少 2 篇技术文章（英文），同步到 LinkedIn / VK / Telegram / 官网 blog；
- 每季度更新一次产品线描述与库存型录；
- 有新品或价格调整时用 IndexNow 主动推送（已自动化）。

---

## 五、禁止事项（避免处罚与封号）

1. **不要在不同平台复制同一段文案到第三方黄页**——Google 会对重复内容降权，Yahoo 更狠。每个平台做**差异化改写**。
2. **不要在 VK / Telegram 群组硬广刷屏**：先回答技术问题，再给链接。
3. **不要伪造客户案例、认证、库存量**——B2B 买家会反向查证，一次被识破永久失去信任。
4. **不要为了收录去购买外链包**——Google 多次更新打击，收益极低。
5. **不要在 Cloudflare 开启 Email Routing**——会替换 MX，打断 SpaceMail 企业邮箱收信，导致 `info@axirack.com` 收不到询盘。
6. **Tawk.to 的停用 AI Agent 请到后台永久移除**（站点侧已彻底移除脚本，后台残留不影响前台，但建议清理）。
""")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))

    print("written:", OUT)
    print("size: %.1f KB" % (os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    main()
