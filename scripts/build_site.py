#!/usr/bin/env python3
"""把仓库里的 Markdown 资料集构建为静态网站 site/。

只依赖 Python 标准库：
  python3 scripts/build_site.py
产出：
  site/index.html            知识门户（真实全站搜索、角色路径、内容地图）
  site/atlas.html            案例图谱（41 条机构索引 + 3 个国际补充节点）
  site/docs/*.html           29 份文档的阅读页（含目录、来源分级、相关案例）
  site/assets/search-index.js  全站搜索索引
  site/assets/cases-data.js    案例结构化数据与原文摘录
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DOCS_OUT = SITE / "docs"
ASSETS = SITE / "assets"
REPO_URL = "https://github.com/qqeasonchen/distributed-core-banking"
SNAPSHOT_DATE = "2026-12-19"
SITE_NAME = "银行分布式核心系统资料集"

# ---------------------------------------------------------------------------
# 文档元数据（与 README 六组结构一致；27 篇正文 + README / CONTRIBUTING）
# group: (id, num, title, desc, [docs])
# doc:   (id, title, desc, tags, knowledge)
# ---------------------------------------------------------------------------
GROUPS = [
    ("global", "01", "全局认知", "先用一条时间线和一组概念，回答「是什么、从哪来」。适合作为全站入口。", [
        ("timeline", "发展时间线", "2014—2026 四阶段脉络：政策、产品、案例与国际。", "发展 时间线 2014 2026 政策 主机下切 AI 阶段", False),
        ("concepts", "核心概念与工程判断", "复式记账、账户、强一致与「分布在哪」的职责边界。", "核心概念 复式记账 账户 强一致 概念辨析", True),
    ]),
    ("engineering", "02", "方案与工程", "可复用的方法与判据：架构、应用、迁移、交付、安全与测试六条工程主线。", [
        ("architecture", "分布式架构", "单元化、流量路由、多活三形态与两地三中心。", "分布式架构 单元化 多活 两地三中心 流量路由", True),
        ("application", "应用架构：分布式应用方案", "微服务边界、分布式事务两条路线与松耦合集成。", "应用架构 分布式事务 微服务 集成 松耦合", True),
        ("migration", "迁移工程", "不停机换引擎：双写、CDC、回放、灰度与完成判据。", "迁移工程 不停机 双写 CDC 回放 灰度", True),
        ("delivery", "建设交付实施", "WBS、五大建设模式、投入基线、五年 TCO 与组织保障。", "建设交付 实施 投入 成本 TCO 组织 WBS", True),
        ("security", "安全与合规", "国密改造、密钥体系、数据分级与软件供应链治理。", "安全 合规 国密 密钥 数据分级 SBOM", True),
        ("testing", "测试与质量保障", "四级分层、机制专项测试、四层对账与全链路压测。", "测试 质量 混沌 压测 对账 回放", True),
    ]),
    ("components", "03", "技术组件", "数据库、中间件与大数据平台：选型看场景，不只看榜单。", [
        ("databases", "分布式数据库", "OceanBase / GoldenDB / GaussDB / TiDB / TDSQL 演进与选型。", "分布式数据库 OceanBase GoldenDB GaussDB TiDB TDSQL 选型", False),
        ("middleware", "中间件", "EventMesh、DeFiBus、WeRedis 与容器化取舍。", "中间件 消息总线 EventMesh DeFiBus 缓存 容器 可观测性", False),
        ("bigdata", "大数据平台", "金融级数据平台自建、Linkis 与生产 / 探索双集群。", "大数据平台 数据湖 批流一体 微众 Linkis", False),
    ]),
    ("infra", "04", "基础设施与运维", "从机房、云底座到稳态运维与应急；金融信创的产业背景单列一篇。", [
        ("infrastructure", "基础设施", "机房、全三层网络、POD 架构与蓝光归档。", "基础设施 机房 网络 云 存储 灾备", False),
        ("operations", "稳态运维", "监控、SLO、变更治理与三阶段演进。", "稳态运维 SLO 监控 变更 告警 成本", True),
        ("ecc", "运维应急体系", "ECC 总控、UIOC 故障处置与告警治理。", "运维应急 ECC 总控中心 UIOC 故障处置", False),
        ("xinchuang", "金融信创生态全景", "政策节奏、六大环节图谱与全栈信创实证。", "金融信创 国产化 鲲鹏 麒麟 一云多芯 政策", False),
    ]),
    ("business", "05", "业务专题教程", "建模、渠道、账务、存款、贷款，以及信用卡与支付清算两个专题。", [
        ("modeling", "业务建模与领域模型", "邮储三模型、中信模型驱动、DDD 与 BIAN。", "业务建模 领域模型 DDD BIAN 产品工厂", True),
        ("channels", "渠道与前置", "综合前置、交易渠道与电子银行三篇一手教程。", "渠道 前置 综合前置 交易渠道 电子银行", False),
        ("accounting", "账务处理与账户体系", "热点账户、业会分离、双余额日切与六条不变量。", "账务处理 账户体系 热点账户 业会分离 双余额 日切 会计分录", True),
        ("deposits", "存款业务", "活期、定期、计息、支取方式与不动户。", "存款 活期 定期 计息 结息 不动户", False),
        ("loans", "贷款业务", "授信、放款、还款、分期与计息。", "贷款 授信 放款 还款 分期 计息", False),
        ("credit-card", "信用卡核心", "卡账客建模、额度树、单元化与六家股份行对比。", "信用卡核心 StarCard 额度树 卡账客 单元化", True),
        ("payments-reporting", "支付清算与监管报送", "CNAPS2、对账差错闭环与 1104 / EAST / 一表通。", "支付清算 监管报送 CNAPS 网联 银联 EAST 1104", True),
    ]),
    ("reference", "06", "实践、市场与查阅", "案例档案、厂商与产品、论文标准、学习资源，以及待核实清单。", [
        ("cases", "银行实践案例", "41 条机构索引：大行收官、股份行分化、农信换芯与国际案例。", "银行实践案例 工商银行 农业银行 中国银行 建设银行 广发银行 微众银行", False),
        ("vendors", "厂商与产品", "国内外厂商、云厂商联合方案与 2026 市场格局。", "厂商 产品 长亮 神州信息 中电金信 Thought Machine Temenos", False),
        ("papers", "论文、白皮书与标准", "分布式数据库论文、厂商白皮书与监管标准。", "论文 白皮书 标准 监管 39 号文 JR/T", False),
        ("resources", "学习资源", "开源项目、社区、课程与书单。", "学习资源 开源 课程 书单 社区", False),
        ("verification", "待核实与跟踪清单", "16 条证据缺口与 11 条在建 / 观察项，逐条销项。", "待核实 跟踪 清单 证据缺口", False),
    ]),
]

EXTRA_DOCS = [
    ("readme", "README.md", "仓库说明与索引", "资料集总览、双层结构、来源标注约定与维护入口。", "README 仓库说明 总览 索引 来源", False),
    ("contributing", "CONTRIBUTING.md", "贡献与维护指南", "文档边界、来源分级、案例条目模板、提交前校验与版权约定。", "贡献 维护 CONTRIBUTING 模板 校验", False),
]

# id -> info
DOC_META: dict[str, dict] = {}
GROUP_META: dict[str, dict] = {}
ALL_DOCS: list[str] = []
for _gid, _num, _gtitle, _gdesc, _docs in GROUPS:
    GROUP_META[_gid] = {"id": _gid, "num": _num, "title": _gtitle, "desc": _gdesc}
    for _id, _title, _desc, _tags, _know in _docs:
        DOC_META[_id] = {
            "id": _id, "title": _title, "desc": _desc, "tags": _tags,
            "knowledge": _know, "group": _gid, "groupTitle": _gtitle,
            "groupNum": _num, "en": f"{_id}.md",
        }
        ALL_DOCS.append(_id)
GROUP_META["repo"] = {"id": "repo", "num": "07", "title": "仓库说明", "desc": "仓库总览与贡献维护说明。"}
for _id, _fn, _title, _desc, _tags, _know in EXTRA_DOCS:
    DOC_META[_id] = {
        "id": _id, "title": _title, "desc": _desc, "tags": _tags,
        "knowledge": _know, "group": "repo", "groupTitle": "仓库说明",
        "groupNum": "07", "en": _fn,
    }
    ALL_DOCS.append(_id)
MAIN_DOCS = [d for d in ALL_DOCS if DOC_META[d]["group"] != "repo"]
KNOWLEDGE_DOCS = [d for d in ALL_DOCS if DOC_META[d]["knowledge"]]

# ---------------------------------------------------------------------------
# 精选案例（来自 cases.md，字段与原型 B 一致；match 用于合并机构索引行）
# ---------------------------------------------------------------------------
CURATED_CASES = [
    dict(match="微众银行", id="weizhong", name="微众银行", en="WeBank", typeLabel="互联网银行", group="internet", period="early", year="2014—2015", stage="live",
         title="从零搭建全分布式核心，验证去 IOE 可行",
         headline="没有存量主机包袱，2014 年底建成全分布式架构，2015 年核心全面上线，成为行业技术试验田。",
         metrics=[["2014", "全分布式架构建成"], ["56 / 204", "核心系统 / 子系统"], ["≈10%", "账户 IT 运维成本"]],
         summary="2014 年底建成全国银行业首个完全安全可控的全分布式架构，用 9 个月建成存款、贷款、支付、银行卡系统；2015-08 App 上线，标志中国首个去 IOE 银行核心全面上线。",
         why="适合放在时间线的起点：它证明分布式架构不是外围试点，而是可以承载银行核心账务；此后「成本降至同业约十分之一」成为改造论证中的常用参照。",
         db="TDSQL", vendor="自研 + 腾讯云", sources=[["一手", "微众官网"], ["权威二手", "界面新闻 / 深圳商报"]], related=["architecture", "accounting"]),
    dict(match="民生银行", id="minsheng", name="民生银行", en="China Minsheng Bank", typeLabel="股份行", group="joint", period="early", year="2018-01", stage="live",
         title="国内首家把分布式核心账务系统真正投产",
         headline="直销银行 1200 万电子账户迁上分布式金融云，首次让核心账务跑在分布式架构上。",
         metrics=[["1200 万", "电子账户迁云"], ["12000 TPS", "吞吐能力"], ["1/10", "成本降至原核心"]],
         summary="2018-01-28 分布式核心金融云平台上线，历时近 4 年自研；日均交易 1800 万笔、平均响应 50ms，并建成对等双中心双活。",
         why="在 2018 年之前，分布式多用于外围或查询类系统。民生把「核心账务」搬上分布式，是行业从外围走向核心的关键拐点。",
         db="自研分布式平台", vendor="民生银行自研", sources=[["一手", "中国金融新闻网"], ["一手", "中国电子银行网"]], related=["architecture", "migration"]),
    dict(match="中信银行", id="citic", name="中信银行", en="China CITIC Bank", typeLabel="股份行", group="joint", period="breakthrough", year="2019—2020", stage="live",
         title="信用卡 StarCard 先行，账务核心「凌云」跟进",
         headline="先用信用卡验证 GoldenDB，再迁移大型银行账务核心：一条典型的「从外围到核心」路径。",
         metrics=[["2019-10", "StarCard 投产"], ["3 亿 / 15 亿", "客户 / 账户"], ["2 万+ 笔/秒", "账务核心交易"]],
         summary="2019-10-26 新一代信用卡核心 StarCard 投产，1 亿用户从 DB2 迁至 GoldenDB；2020-05-03 凌云账务核心投产，成为国内大型银行首个国产分布式数据库账务核心。",
         why="完整演示了渐进式路线：冠字号查询 → 门户小额 → 零售积分 → 信用卡核心 → 账务核心，前后走了 5 年。",
         db="GoldenDB", vendor="中兴 GoldenDB · 行方自研", sources=[["一手", "中信银行官网"], ["权威二手", "新华网"]], related=["migration", "databases"]),
    dict(match="张家港农商银行", id="zjg", name="张家港农商银行", en="Zhangjiagang RCB", typeLabel="农商行", group="local", period="breakthrough", year="2019-08", stage="live",
         title="首家传统核心采用国产分布式数据库",
         headline="TDSQL + 长亮科技，把「国产分布式数据库能否承载传统核心」从讨论变成投产事实。",
         metrics=[["2019-08", "新一代核心投产"], ["TDSQL", "国产分布式数据库"], ["首例", "传统核心国产化"]],
         summary="国内银行业首家在传统核心系统中采用国产分布式数据库的商业银行，为后续中小银行改造提供了可参照的样本。",
         why="中小银行资源有限，不可能全部自研。这个案例证明「成熟国产数据库 + 实施厂商」的组合路径同样可以跑通。",
         db="TDSQL", vendor="长亮科技", sources=[["一手", "张家港农商行官网"]], related=["databases", "delivery"]),
    dict(match="广发银行", id="cgb", name="广发银行", en="China Guangfa Bank", typeLabel="股份行", group="joint", period="scale", year="2023—2024", stage="live",
         title="分布式银行核心与信用卡核心双线切换",
         headline="28 个月、4000 多人次：先银行核心，再信用卡核心，均基于 GoldenDB。",
         metrics=[["28 个月", "建设周期"], ["1.2 亿+", "信用卡客户"], ["1 万+ 笔/秒", "金融交易"]],
         summary="2023-05-03 新一代分布式银行核心投产（GoldenDB，9 大业务中心 + 5 子应用，两地三中心）；2024-01-05 信用卡核心上线，支撑 1.2 亿+ 客户与单元化隔离。",
         why="同一家银行在一年半内连续完成两套核心切换，是理解「核心拆分边界」与「多工程并行组织」的好样本。",
         db="GoldenDB", vendor="广发银行自研", sources=[["一手", "广发银行官网"], ["权威二手", "新华网 / 中国工信新闻网"]], related=["credit-card", "accounting"]),
    dict(match="光大银行", id="ceb", name="光大银行", en="China Everbright Bank", typeLabel="股份行", group="joint", period="scale", year="2024", stage="live",
         title="信用卡新核心全量单轨，不重建主机",
         headline="近千人、三年、两阶段：以不停机分阶段投产，带动近 70 个关联系统同步切换。",
         metrics=[["近 70 个", "关联系统同步投产"], ["56 个", "功能重构"], ["800 万+ 行", "代码重构"]],
         summary="2024 年信用卡新核心完成全量业务切换并单轨运行，从原 IBM 主机及 Vision PLUS 全量下移至分布式开放平台；全栈自主可控，获 2023 年度金融科技发展奖一等奖。",
         why="它展示的不是「新核心替代一切」：信用卡新核心与新一代核心业务系统是两套工程，后者截至 2026 年底仍在推进。",
         db="GoldenDB / EverDB", vendor="光大银行自研", sources=[["一手", "金科创新社 · 史晨阳"], ["一手", "光大银行公告"]], related=["credit-card", "testing"]),
    dict(match="建设银行", id="ccb", name="建设银行", en="China Construction Bank", typeLabel="国有大行", group="big", period="scale", year="2024-07", stage="live",
         title="首家境内外全部核心完成主机下移",
         headline="集中式与分布式融合起步，最终把境内外核心全部迁至分布式平台。",
         metrics=[["9.1 亿", "对私客户"], ["4100 万", "对公客户"], ["10 亿+ 笔", "日均交易"]],
         summary="2024-07 海外核心收官，成为首家完成境内外全部核心从主机迁至分布式的国有大行；对私/对公/海外核心由 GoldenDB 支撑，信用卡核心采用鲲鹏 + 麒麟 + GaussDB。",
         why="大行不能「一刀切」。建行的路径体现了融合架构的长期价值：先让适合分布式的业务先行，再逐步收敛主机负载。",
         db="GoldenDB / GaussDB", vendor="建信金科 · 华为 · 中兴", sources=[["一手", "华为鲲鹏创新实践"], ["一手", "中兴通讯技术"]], related=["architecture", "xinchuang"]),
    dict(match="邮储银行", id="psbc", name="邮储银行", en="Postal Savings Bank of China", typeLabel="国有大行", group="big", period="scale", year="2022—2025", stage="live",
         title="四大核心依次换代：个人 → 公司 → 信用卡 → 资金",
         headline="六年完整时间线，6 亿+ 个人客户无感迁移，软硬件逐步实现 100% 国产化。",
         metrics=[["2022-04", "个人核心投产"], ["6 亿+", "个人客户在线迁移"], ["100%", "软硬件国产化"]],
         summary="2022-04 新一代个人业务核心投产（鲲鹏 + openGauss / GaussDB），6 亿+ 客户在线无感迁移；2024-01 公司核心、2024-12 信用卡核心、2025-07 资金核心依次落地。",
         why="适合研究「多核心分批换代」的节奏：不是一次性换掉全行核心，而是按业务域分阶段推进，每一批都留有验证窗口。",
         db="GaussDB / openGauss", vendor="华为 · 邮储银行", sources=[["一手", "邮储银行官网"]], related=["delivery", "migration"]),
    dict(match="工商银行", id="icbc", name="工商银行", en="ICBC", typeLabel="国有大行", group="big", period="finale", year="2025-11-07", stage="live",
         title="最后一台主机关停：六步实施工艺换芯",
         headline="承载近 40 年的主机核心退出，用 63 个业务领域、5200+ 任务组件与三级应急回切兜底。",
         metrics=[["63 / 5200+", "业务领域 / 任务组件"], ["4h → 1.5h", "日终批量"], ["300 亿次+", "单日服务调用"]],
         summary="2025-11-07 嘉定园区最后一台主机关停；六步实施工艺先解耦路径、再按「先境内后境外、先个人再对公」迁移；单交易 / 单批次 / 全流量三级回切，生产故障 2 分钟内恢复。2026-11 新一代核心银行系统获央行金融科技发展奖唯一特等奖。",
         why="这是「大行怎么把超大规模主机核心安全换掉」的集大成样本：架构建模、灰度、回切与仿真验证缺一不可。",
         db="国产分布式数据库", vendor="工商银行自研", sources=[["一手", "《中国金融电脑》陈志祥"], ["权威二手", "21 经济（据央行公示）"]], related=["migration", "testing"]),
    dict(match="农业银行", id="abc", name="农业银行", en="Agricultural Bank of China", typeLabel="国有大行", group="big", period="finale", year="2025-04", stage="live",
         title="银行业最大规模主机切换下线",
         headline="2025-04 完成最大规模主机切换；2026 中期 IaaS 云化率达 99%，容器化继续推进。",
         metrics=[["2025-04", "最大规模主机切换下线"], ["99%", "IaaS 云化率（2026 中期）"], ["14 万", "容器规模（2026 中期）"]],
         summary="在 2025 年完成银行业规模最大的主机切换下线；2026 年中期业绩会披露 IaaS 云化率 99%、容器云规模 14 万。",
         why="把「去主机」与「云化底座」放在一起看：主机下移不是终点，承接它的基础设施池化与云原生能力才决定后续弹性。",
         db="国产分布式数据库", vendor="农业银行自研", sources=[["权威二手", "2026 中期业绩会口径"]], related=["infrastructure", "operations"]),
    dict(match="中国银行", id="boc", name="中国银行", en="Bank of China", typeLabel="国有大行", group="big", period="finale", year="2025—2026", stage="live",
         title="最大规模批次到境内核心分布式收官",
         headline="从 2025-12 最大规模批次，到 2026-11 对公存款与公共基础服务一次性迁移，境内核心全面收官。",
         metrics=[["10 亿级", "客户规模"], ["近 10 万", "每秒交易峰值"], ["7930 万笔", "对公首工作日交易"]],
         summary="2025-12 完成 25 个总行部门、37 家境内分行、15 家境外分行的最大规模批次投产；2026-11 对公存款及公共基础服务一次性迁移，境内核心分布式架构全面建成，吞吐较转型前提升 4 倍。",
         why="对公存款是主机核心最难啃的部分。中行把「对私先行、对公收官」与境内外统筹放在同一路线里，为大型银行收官提供了完整时间线。",
         db="TDSQL 等国产分布式数据库", vendor="中国银行自研", sources=[["一手", "中国银行官网"], ["权威二手", "中国金融新闻网"]], related=["architecture", "accounting"]),
    dict(match="江苏农商联合银行", id="jsrcb", name="江苏农商联合银行", en="Jiangsu Rural Commercial United Bank", typeLabel="省级农信", group="rural", period="finale", year="2026-07—09", stage="pending",
         title="全省分批错峰：7 月溧水首家，9 月全省铺开",
         headline="省联社统筹、成员行分批割接：把分散的中小银行改造收拢为规模化工程。",
         metrics=[["2026-07", "溧水首家上线"], ["2026-09-12~13", "全省分批割接"], ["分批错峰", "推进策略"]],
         summary="2026-07 溧水首家上线，2026-09-12 至 13 紫金等成员行分批错峰割接，全省剩余批次仍在推进。",
         why="省级农信统筹解决的是「单家农商行买不起、养不起」的问题，也是理解省联社在分布式核心改造中角色的关键样本。",
         db="—（以省联社统筹方案为准）", vendor="省联社统筹 · 多家实施商", sources=[["一手", "省联社 / 成员行公告"], ["二手", "行业报道"]], related=["delivery", "cases"]),
    dict(match="湖北银行", id="hubei", name="湖北银行", en="Hubei Bank", typeLabel="城商行", group="local", period="finale", year="2026-11-21", stage="live",
         title="只换数据库底座：核心系统切达梦单轨",
         headline="不重建核心，仅替换数据库底座——「换心」不一定等于「重做心脏」。",
         metrics=[["2026-11-21", "核心切达梦单轨"], ["达梦", "数据库底座替换"], ["单轨", "不停留双轨"]],
         summary="2026-11-21 核心系统切换达梦数据库并单轨运行，属于不重建核心应用、只替换数据库底座的改造路径。",
         why="对于预算与周期受限的中小银行，这说明改造并非只有「重建核心」一种选择；数据库底座的国产化替换同样能解决自主可控问题。",
         db="达梦", vendor="达梦 · 实施方", sources=[["一手", "湖北银行公告"], ["二手", "行业报道"]], related=["databases", "xinchuang"]),
    dict(match="天津滨海农商银行", id="binhai", name="天津滨海农商银行", en="Tianjin Binhai RCB", typeLabel="农商行", group="local", period="finale", year="2026-04", stage="live",
         title="华为 IaaS + PaaS + GaussDB 全栈首例",
         headline="基础设施、平台与数据库一起换：中小银行全栈信创的一条样板路径。",
         metrics=[["2026-04", "全栈信创投产"], ["GaussDB", "分布式数据库"], ["IaaS + PaaS", "华为全栈底座"]],
         summary="2026-04 采用华为 IaaS、PaaS 与 GaussDB 全栈方案投产，是农商行体系内的全栈信创首例。",
         why="全栈信创不是大行专属。这个案例把「基础设施—平台—数据库」打包交付的模式讲清楚了，适合资源有限的中小银行参考。",
         db="GaussDB", vendor="华为", sources=[["一手", "华为案例"], ["二手", "行业报道"]], related=["xinchuang", "infrastructure"]),
    dict(match="兴业银行", id="xingye", name="兴业银行", en="Industrial Bank", typeLabel="股份行", group="joint", period="finale", year="2022—2026", stage="pending",
         title="分布式核心「一号工程」：分批建设仍在推进",
         headline="2024-06 首批零售客户信息管理系统上线，对公贷款与测试项目仍在征集推进。",
         metrics=[["2022 起", "一号工程启动"], ["2024-06", "首批项目上线"], ["2026", "对公贷款仍招标"]],
         summary="2024-06-15 分布式零售客户信息管理系统上线（130+ 关联系统、日交易量 1500 万笔+）；2026-07 对公贷款建设征集、11 月测试征集，整体仍在推进。",
         why="大型股份行的「一号工程」不是一次性交付，而是持续多年的项目群。它提醒读者：看案例时要区分「首批上线」与「整体收官」。",
         db="待披露", vendor="多家厂商", sources=[["二手", "凤凰财经"], ["一手", "行方采购公告"]], related=["delivery", "cases"]),
    dict(match="北京银行", id="bob", name="北京银行", en="Bank of Beijing", typeLabel="城商行", group="local", period="finale", year="2026-12", stage="pending",
         title="分布式核心（贷款）与引擎进入竞争性磋商",
         headline="2026-12-12 发布贷款核心与引擎磋商，贷款项目已于 12-17 二次公告，响应截止 12-28。",
         metrics=[["2026-12-12", "贷款 / 引擎磋商"], ["12-17", "贷款项目二次公告"], ["12-28", "响应截止"]],
         summary="2026-12 发布分布式核心业务系统（贷款）与分布式核心引擎竞争性磋商；贷款项目二次公告后，响应截止 12-28，尚未见成交与上线披露。",
         why="这是最新鲜的在建信号：说明 2026 年末仍有城商行在补贷款核心的分布式能力，而非所有机构都已进入收官阶段。",
         db="待定（磋商中）", vendor="待定", sources=[["一手", "北京银行采购公告"]], related=["cases", "verification"]),
    dict(match=None, extra=True, id="hbl", name="HBL（巴基斯坦）", en="Habib Bank Limited", typeLabel="国际", group="intl", period="finale", year="2026-05-07", stage="live",
         title="Temenos Core Banking 上线，一期 200 家分支",
         headline="混部云架构 + 分阶段迁移：一期覆盖常规与伊斯兰银行业务，未来覆盖 4000 万+ 账户。",
         metrics=[["200 家", "一期上线分支"], ["4000 万+", "全面推广账户"], ["2000 万笔", "预计日均交易"]],
         summary="2026-05-07 上线 Temenos Core Banking，由 Systems Limited 交付，采用 Temenos Country Model Bank 加速器与 Red Hat OpenShift 混合云架构；全面推广后覆盖 4000 万+ 账户。",
         why="海外大型银行的现代化同样强调「分阶段、并行运行」，并不是一步替换；它与国内大行的迁移工艺可以互相参照。",
         db="Temenos", vendor="Temenos · Systems Limited", sources=[["一手", "Nasdaq / GlobeNewswire"]], related=["architecture", "migration"],
         anchor="国际案例云原生核心--ai-辅助迁移"),
    dict(match=None, extra=True, id="bos", name="Bank of Sydney（澳）", en="Bank of Sydney", typeLabel="国际", group="intl", period="finale", year="2026-07", stage="live",
         title="Finacle on AWS 上线，替换 2001 年起沿用的平台",
         headline="核心、数字互动与移动银行整体上云，以 SaaS 形态替换运行 20 余年的旧平台。",
         metrics=[["2026-07", "Go-Live"], ["AWS", "云底座"], ["2001", "替换的平台年代"]],
         summary="2026-07 Infosys Finacle Digital Banking Suite 在 AWS 上线，覆盖核心银行、数字互动、网银与移动银行，替换 2001 年以来使用的 Fiserv 平台。",
         why="这是「云原生 + SaaS 核心」在中小银行的典型落地：不追求自研，而是用标准化产品缩短替换周期。",
         db="Finacle（AWS SaaS）", vendor="Infosys Finacle", sources=[["一手", "Infosys 官网"]], related=["vendors", "databases"],
         anchor="国际案例云原生核心--ai-辅助迁移"),
    dict(match=None, extra=True, id="boe", name="英格兰银行 RTGS", en="Bank of England · RTGS RT2", typeLabel="国际", group="intl", period="finale", year="2025-04", stage="live",
         title="RT2 新核心上线，被议会评为公共部门转型正面案例",
         headline="日结算约 7900 亿英镑的实时全额结算系统，用云原生新核心替换旧平台。",
         metrics=[["£790bn", "日结算规模"], ["£431m", "项目总成本"], ["2025-04", "RT2 上线"]],
         summary="英镑实时全额结算系统新核心 RT2 于 2025-04 上线，项目总成本 4.31 亿英镑，由 Accenture 作为交付伙伴；英国议会公共账目委员会将其评为公共部门数字化转型的正面案例。",
         why="与银行核心不同，央行 RTGS 承担的是金融市场基础设施。它能入选，说明「强一致 + 高可用」的现代化路径并非商业银行独有课题。",
         db="自建云原生账本", vendor="Accenture", sources=[["二手", "Global Government Forum（已核对）"]], related=["architecture", "operations"],
         anchor="国际案例云原生核心--ai-辅助迁移"),
]

# ---------------------------------------------------------------------------
# Markdown 渲染（无第三方依赖，覆盖仓库实际使用的语法）
# ---------------------------------------------------------------------------
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*```")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s+(.*)$")
HR_RE = re.compile(r"^\s*(?:-\s*){3,}$|^\s*(?:\*\s*){3,}$|^\s*(?:_\s*){3,}$")
TABLE_SEP_RE = re.compile(r"^:?-{2,}:?$")


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def esc_attr(s: str) -> str:
    return html.escape(s, quote=True)


def slugify(text: str) -> str:
    """与 scripts/check_docs.py 保持同一规则。"""
    out = []
    for ch in text.strip().lower():
        if ch in (" ", "\t"):
            out.append("-")
        elif ch in ("-", "_") or ch.isalnum():
            out.append(ch)
    return "".join(out)


def plain_inline(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = text.replace("**", "")
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    cells, buf = [], []
    in_code = False
    i = 0
    while i < len(s):
        c = s[i]
        if c == "`":
            in_code = not in_code
            buf.append(c)
        elif c == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            buf.append("|")
            i += 1
        elif c == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(c)
        i += 1
    cells.append("".join(buf).strip())
    return cells


class MdRenderer:
    def __init__(self, known_docs: set[str], link_prefix: str = ""):
        self.known_docs = known_docs
        self.link_prefix = link_prefix
        self.counts: dict[str, int] = {}
        self.headings: list[dict] = []
        self.unknown_links: list[str] = []
        self.collect_headings = True

    # ---------- inline ----------
    def inline(self, text: str) -> str:
        tokens: dict[str, str] = {}

        def tok(value: str) -> str:
            key = f"\x01{len(tokens)}\x02"
            tokens[key] = value
            return key

        # code spans first
        def code_repl(m: re.Match) -> str:
            return tok(f'<code class="inline-code">{esc(m.group(1))}</code>')

        text = re.sub(r"`([^`]+)`", code_repl, text)

        # links (supports nested brackets in label and balanced parens in URL)
        out: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            c = text[i]
            if c == "[" and not (i > 0 and text[i - 1] == "!"):
                depth = 0
                j = i
                while j < n:
                    if text[j] == "[":
                        depth += 1
                    elif text[j] == "]":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if j < n and j + 1 < n and text[j + 1] == "(":
                    k = j + 2
                    pd = 1
                    in_angle = False
                    while k < n:
                        ch = text[k]
                        if ch == "<":
                            in_angle = True
                        elif ch == ">":
                            in_angle = False
                        elif not in_angle and ch == "(":
                            pd += 1
                        elif not in_angle and ch == ")":
                            pd -= 1
                            if pd == 0:
                                break
                        k += 1
                    if k < n:
                        label = text[i + 1:j]
                        raw_target = text[j + 2:k].strip()
                        title = ""
                        tm = re.match(r'^(\S+)\s+"(.*)"$', raw_target)
                        if tm:
                            raw_target, title = tm.group(1), tm.group(2)
                        if raw_target.startswith("<") and raw_target.endswith(">"):
                            raw_target = raw_target[1:-1]
                        href, external = self.rewrite_link(raw_target)
                        attrs = f' href="{esc_attr(href)}"'
                        if title:
                            attrs += f' title="{esc_attr(title)}"'
                        if external:
                            attrs += ' target="_blank" rel="noopener noreferrer"'
                        inner = self.inline(label)
                        out.append(tok(f"<a{attrs}>{inner}</a>"))
                        i = k + 1
                        continue
            out.append(c)
            i += 1
        s = html.escape("".join(out), quote=False)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s, flags=re.S)
        for key, val in tokens.items():
            s = s.replace(key, val)
        return s

    def rewrite_link(self, target: str) -> tuple[str, bool]:
        t = target.strip()
        if t.startswith(("http://", "https://", "mailto:")):
            return t, True
        if t == "LICENSE":
            return f"{REPO_URL}/blob/main/LICENSE", True
        path, _, frag = t.partition("#")
        if not path:
            return ("#" + frag, False) if frag else ("#", False)
        p = Path(path)
        if p.suffix == ".md":
            stem = p.stem
            if stem in ("README", "CONTRIBUTING"):
                out = stem.lower() + ".html"
            elif stem in self.known_docs:
                out = stem + ".html"
            else:
                self.unknown_links.append(target)
                out = p.name
            out = self.link_prefix + out
        else:
            self.unknown_links.append(target)
            out = t
        return (out + ("#" + frag if frag else ""), False)

    # ---------- blocks ----------
    def render(self, text: str) -> str:
        return self.parse_blocks(text.splitlines())

    def heading_id(self, raw: str) -> str:
        base = slugify(raw)
        n = self.counts.get(base, 0)
        self.counts[base] = n + 1
        return base if n == 0 else f"{base}-{n}"

    @staticmethod
    def _is_block_start(line: str) -> bool:
        s = line.lstrip()
        return bool(
            FENCE_RE.match(line)
            or HEADING_RE.match(line)
            or s.startswith("|")
            or s.startswith(">")
            or LIST_RE.match(line)
            or HR_RE.match(line)
        )

    def parse_blocks(self, lines: list[str]) -> str:
        out: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            raw = lines[i]
            if not raw.strip():
                i += 1
                continue
            # fenced code
            if FENCE_RE.match(raw):
                i += 1
                buf = []
                while i < n and not FENCE_RE.match(lines[i]):
                    buf.append(lines[i])
                    i += 1
                i += 1  # skip closing fence
                out.append(f'<pre class="code-block"><code>{esc(chr(10).join(buf))}</code></pre>')
                continue
            # heading
            m = HEADING_RE.match(raw)
            if m:
                level = len(m.group(1))
                raw_title = m.group(2).strip()
                hid = self.heading_id(raw_title)
                if self.collect_headings:
                    self.headings.append({"id": hid, "text": plain_inline(raw_title), "level": level})
                out.append(
                    f'<h{level} id="{esc_attr(hid)}">{self.inline(raw_title)}'
                    f'<a class="h-anchor" href="#{esc_attr(hid)}" aria-label="复制本节链接">#</a></h{level}>'
                )
                i += 1
                continue
            # table
            if raw.lstrip().startswith("|") and i + 1 < n:
                sep_cells = split_table_row(lines[i + 1])
                if sep_cells and all(TABLE_SEP_RE.match(c.replace(" ", "")) for c in sep_cells if c):
                    header = split_table_row(raw)
                    ncol = len(header)
                    i += 2
                    rows: list[list[str]] = []
                    while i < n and lines[i].lstrip().startswith("|"):
                        cells = split_table_row(lines[i])
                        if len(cells) < ncol:
                            cells += [""] * (ncol - len(cells))
                        elif len(cells) > ncol:
                            cells = cells[:ncol - 1] + [" | ".join(cells[ncol - 1:])]
                        rows.append(cells)
                        i += 1
                    thead = "".join(f"<th>{self.inline(c)}</th>" for c in header)
                    tbody = "".join(
                        "<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>"
                        for r in rows
                    )
                    out.append(
                        f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
                        f"<tbody>{tbody}</tbody></table></div>"
                    )
                    continue
            # blockquote
            if raw.lstrip().startswith(">"):
                buf = []
                while i < n and lines[i].lstrip().startswith(">"):
                    buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                inner = self.parse_blocks(buf)
                out.append(f"<blockquote>{inner}</blockquote>")
                continue
            # list
            if LIST_RE.match(raw):
                list_html, i = self.parse_list(lines, i)
                out.append(list_html)
                continue
            if HR_RE.match(raw):
                out.append("<hr>")
                i += 1
                continue
            # paragraph
            buf = [raw.strip()]
            i += 1
            while i < n and lines[i].strip() and not self._is_block_start(lines[i]):
                buf.append(lines[i].strip())
                i += 1
            out.append(f"<p>{self.inline(' '.join(buf))}</p>")
        return "\n".join(out)

    def parse_list(self, lines: list[str], i: int) -> tuple[str, int]:
        n = len(lines)
        # 计算基准缩进
        first = LIST_RE.match(lines[i])
        base_indent = len(first.group(1))
        entries: list[dict] = []

        def flush_continuation():
            pass

        while i < n:
            line = lines[i]
            if not line.strip():
                # 空行：如果后面仍是同列表的缩进项/子项，继续；否则结束
                k = i + 1
                while k < n and not lines[k].strip():
                    k += 1
                if k >= n:
                    break
                nxt = lines[k]
                nm = LIST_RE.match(nxt)
                if (nm and len(nm.group(1)) >= base_indent) or (
                    len(nxt) - len(nxt.lstrip(" ")) > base_indent and not HR_RE.match(nxt)
                ):
                    i = k
                    continue
                break
            m = LIST_RE.match(line)
            if m:
                indent = len(m.group(1))
                if indent < base_indent:
                    break
                marker = m.group(2)
                entries.append({
                    "indent": indent,
                    "ordered": marker.endswith("."),
                    "parts": [m.group(3).strip()],
                    "children": [],
                })
                i += 1
                continue
            indent = len(line) - len(line.lstrip(" "))
            if entries and indent > entries[-1]["indent"]:
                entries[-1]["parts"].append(line.strip())
                i += 1
                continue
            break

        # 组装嵌套结构
        root = {"indent": -1, "children": [], "ordered": None}
        stack = [root]
        for e in entries:
            e["children"] = []
            while stack and e["indent"] <= stack[-1]["indent"]:
                stack.pop()
            parent = stack[-1]
            if not parent["children"] and parent is not root and parent.get("ordered") != e["ordered"]:
                pass
            parent["children"].append(e)
            stack.append(e)

        def render_children(children: list[dict], ordered: bool) -> str:
            tag = "ol" if ordered else "ul"
            cls = ""
            items_html = []
            for item in children:
                raw_text = " ".join(item["parts"]).strip()
                task = ""
                tm = re.match(r"^\[([ xX])\]\s+(.*)$", raw_text)
                if tm:
                    checked = " checked" if tm.group(1).lower() == "x" else ""
                    task = f'<input class="task-box" type="checkbox" disabled{checked}> '
                    raw_text = tm.group(2)
                    cls = ' class="task-list"'
                inner = task + self.inline(raw_text)
                if item["children"]:
                    child_ordered = item["children"][0]["ordered"]
                    inner += render_children(item["children"], child_ordered)
                items_html.append(f"<li>{inner}</li>")
            return f"<{tag}{cls}>" + "".join(items_html) + f"</{tag}>"

        html_out = render_children(root["children"], entries[0]["ordered"])
        return html_out, i


def html_to_text(fragment: str) -> str:
    h = re.sub(r"<(pre|script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S)
    h = re.sub(r"</(p|div|li|tr|h\d|blockquote|table|pre)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    h = re.sub(r"[ \t\r\f\v]+", " ", h)
    h = re.sub(r"\n\s*\n+", "\n", h)
    return h.strip()


def headings_with_lines(text: str) -> list[dict]:
    """按 check_docs 的同一锚点规则计算标题及所在行。"""
    counts: dict[str, int] = {}
    result = []
    in_fence = False
    for idx, line in enumerate(text.splitlines()):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = slugify(m.group(2))
        n = counts.get(base, 0)
        counts[base] = n + 1
        hid = base if n == 0 else f"{base}-{n}"
        result.append({"line": idx, "level": len(m.group(1)), "raw": m.group(2).strip(), "text": plain_inline(m.group(2)), "id": hid})
    return result


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_minutes(plain: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", plain))
    words = len(re.findall(r"[A-Za-z0-9]+", plain))
    return max(1, round((cjk + words * 2) / 500))


# ---------------------------------------------------------------------------
# 构建数据
# ---------------------------------------------------------------------------
def build_docs() -> dict:
    docs_out: dict[str, dict] = {}
    unknown: list[str] = []
    for doc_id in ALL_DOCS:
        meta = DOC_META[doc_id]
        src = ROOT / meta["en"]
        if not src.exists():
            raise FileNotFoundError(f"缺少文档：{src}")
        text = read_text(src)
        renderer = MdRenderer(set(MAIN_DOCS) | {"README", "CONTRIBUTING"}, link_prefix="")
        body = renderer.render(text)
        plain = html_to_text(body)
        headings = renderer.headings
        docs_out[doc_id] = {
            "meta": meta,
            "text": text,
            "html": body,
            "plain": plain,
            "headings": headings,
            "toc": [h for h in headings if h["level"] == 2] or [h for h in headings if h["level"] == 3],
            "lines": len(text.splitlines()),
            "chars": len(plain),
            "minutes": read_minutes(plain),
        }
        for u in renderer.unknown_links:
            unknown.append(f"{meta['en']}: {u}")
    if unknown:
        print("[warn] 未识别的内部链接目标（可能位于示例）：", *unknown[:10])
    return docs_out


def build_cases(docs: dict) -> dict:
    raw = read_text(ROOT / "cases.md")
    all_headings = headings_with_lines(raw)
    by_anchor: dict[str, dict] = {h["id"]: h for h in all_headings}
    raw_lines = raw.splitlines()

    # 可选：提炼条目所在节的原文摘录（按 anchor 去重缓存）
    excerpts: dict[str, dict] = {}
    known = set(MAIN_DOCS) | {"README", "CONTRIBUTING"}

    def get_excerpt(anchor: str) -> dict | None:
        if anchor in excerpts:
            return excerpts[anchor]
        h = by_anchor.get(anchor)
        if not h:
            return None
        end = len(raw_lines)
        for nxt in all_headings:
            if nxt["line"] > h["line"] and nxt["level"] <= h["level"]:
                end = nxt["line"]
                break
        body_lines = raw_lines[h["line"] + 1:end]
        while body_lines and not body_lines[0].strip():
            body_lines.pop(0)
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        r = MdRenderer(known, link_prefix="docs/")
        r.collect_headings = True
        html_fragment = r.parse_blocks(body_lines)
        excerpt = {"anchor": anchor, "title": h["text"], "html": html_fragment}
        excerpts[anchor] = excerpt
        return excerpt

    # 解析「按机构索引」表
    section = raw.split("## 按机构索引", 1)[1]
    section = re.split(r"\n## ", section, maxsplit=1)[0]
    rows = [ln for ln in section.splitlines() if ln.startswith("|")]
    data_rows = rows[2:]
    curated_by_match = {c["match"]: c for c in CURATED_CASES if c.get("match")}

    TYPE_GROUPS = [
        ("big", "国有大行"),
        ("joint", "股份行"),
        ("local", "城商行 / 农商行"),
        ("internet", "互联网银行"),
        ("rural", "省级农信"),
        ("policy", "政策性银行"),
        ("vendor", "实施厂商"),
        ("intl", "国际"),
    ]

    def map_group(type_label: str) -> str:
        t = type_label
        if "互联网" in t:
            return "internet"
        if "国有大行" in t:
            return "big"
        if "股份行" in t:
            return "joint"
        if "政策性" in t:
            return "policy"
        if "省级农信" in t:
            return "rural"
        if any(k in t for k in ("城商行", "农商行", "民营")):
            return "local"
        if "厂商" in t:
            return "vendor"
        return "intl"

    PENDING_HINTS = ("在建", "磋商", "招标", "测试", "待核实", "UAT", "征集", "推进中", "候选", "未投产", "预计")
    STATUS_OVERRIDES = {25: "pending", 37: "pending", 38: "pending", 41: "live"}

    def period_from_year(y: int) -> str:
        if y <= 2018:
            return "early"
        if y <= 2021:
            return "breakthrough"
        if y <= 2024:
            return "scale"
        return "finale"

    cases: list[dict] = []
    matched_curated: set[str] = set()
    for n, row in enumerate(data_rows, 1):
        cells = split_table_row(row)
        if len(cells) < 4:
            continue
        name = re.sub(r"\*\*", "", cells[0]).strip()
        type_label = cells[1].strip()
        summary = cells[2].strip()
        detail_cell = cells[3].strip()
        lm = re.search(r"\[([^\]]+)\]\(#([^)]+)\)", detail_cell)
        link_label = lm.group(1) if lm else detail_cell
        anchor = unquote(lm.group(2)) if lm else ""
        section_title = by_anchor.get(anchor, {}).get("text", "")
        get_excerpt(anchor) if anchor else None

        cur = curated_by_match.get(name)
        if cur:
            matched_curated.add(cur["id"])
            c = {
                "id": cur["id"], "name": cur["name"], "en": cur["en"],
                "typeLabel": cur["typeLabel"], "group": cur["group"],
                "period": cur["period"], "year": cur["year"], "stage": cur["stage"],
                "title": cur["title"], "headline": cur["headline"], "metrics": cur["metrics"],
                "summary": cur["summary"], "why": cur["why"], "db": cur["db"],
                "vendor": cur["vendor"], "sources": cur["sources"], "related": cur["related"],
                "anchor": anchor, "sectionTitle": section_title, "detailLabel": link_label,
                "curated": True, "extra": False,
            }
        else:
            years = re.findall(r"(20\d{2})", summary)
            if len(years) >= 2 and years[0] != years[-1]:
                year = f"{years[0]}—{years[-1]}"
            elif years:
                year = years[0]
            else:
                year = "—"
            max_year = max(int(y) for y in years) if years else 2026
            stage = STATUS_OVERRIDES.get(n)
            if stage is None:
                stage = "pending" if any(k in summary for k in PENDING_HINTS) else "live"
            c = {
                "id": f"idx-{n:02d}", "name": name, "en": "",
                "typeLabel": type_label, "group": map_group(type_label),
                "period": period_from_year(max_year), "year": year, "stage": stage,
                "title": "", "headline": summary, "metrics": [],
                "summary": summary, "why": "", "db": "", "vendor": "",
                "sources": [], "related": [],
                "anchor": anchor, "sectionTitle": section_title, "detailLabel": link_label,
                "curated": False, "extra": False,
            }
        cases.append(c)

    # 追加索引表未单列的国际精选案例
    for cur in CURATED_CASES:
        if cur.get("match") or cur["id"] in matched_curated:
            continue
        anchor = cur.get("anchor", "")
        get_excerpt(anchor)
        cases.append({
            "id": cur["id"], "name": cur["name"], "en": cur["en"],
            "typeLabel": cur["typeLabel"], "group": cur["group"],
            "period": cur["period"], "year": cur["year"], "stage": cur["stage"],
            "title": cur["title"], "headline": cur["headline"], "metrics": cur["metrics"],
            "summary": cur["summary"], "why": cur["why"], "db": cur["db"],
            "vendor": cur["vendor"], "sources": cur["sources"], "related": cur["related"],
            "anchor": anchor, "sectionTitle": by_anchor.get(anchor, {}).get("text", ""),
            "detailLabel": "国际案例", "curated": True, "extra": True,
        })

    return {
        "meta": {
            "total": len(cases),
            "indexRows": len(data_rows),
            "extras": sum(1 for c in cases if c["extra"]),
            "curated": sum(1 for c in cases if c["curated"]),
            "snapshot": SNAPSHOT_DATE,
            "caseDoc": "docs/cases.html",
        },
        "types": TYPE_GROUPS,
        "excerpts": excerpts,
        "cases": cases,
    }


def run_check_stats() -> dict:
    stats = {"docs": 0, "links": 0, "anchors": 0, "anomalies": 0, "errors": 0}
    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts/check_docs.py")], capture_output=True, text=True, cwd=ROOT, timeout=60)
        out = r.stdout + r.stderr
        m = re.search(r"markdown files: (\d+)", out)
        if m:
            stats["docs"] = int(m.group(1))
        m = re.search(r"internal links: (\d+), anchors checked: (\d+)", out)
        if m:
            stats["links"], stats["anchors"] = int(m.group(1)), int(m.group(2))
        m = re.search(r"table anomalies: (\d+)", out)
        if m:
            stats["anomalies"] = int(m.group(1))
        m = re.search(r"errors: (\d+)", out)
        if m:
            stats["errors"] = int(m.group(1))
    except Exception as e:  # noqa: BLE001
        print("[warn] check_docs 统计失败：", e)
    return stats


def build_search(docs: dict, cases_data: dict, stats: dict) -> dict:
    ver = read_text(ROOT / "verification.md")
    vm = re.search(r"待核实\s*\*\*(\d+)\*\*\s*条[、,，]\s*在建\s*/\s*观察项\s*\*\*(\d+)\*\*\s*条", ver)
    pending = int(vm.group(1)) if vm else 16
    tracking = int(vm.group(2)) if vm else 11
    total_lines = sum(d["lines"] for d in docs.values())
    index = {
        "generated": dt.date.today().isoformat(),
        "snapshot": SNAPSHOT_DATE,
        "stats": {
            "docs": len(docs),
            "mainDocs": len(MAIN_DOCS),
            "knowledge": len(KNOWLEDGE_DOCS),
            "groups": len(GROUPS),
            "cases": cases_data["meta"]["total"],
            "indexCases": cases_data["meta"]["indexRows"],
            "pending": pending,
            "tracking": tracking,
            "lines": total_lines,
            "internalLinks": stats["links"],
            "anchors": stats["anchors"],
            "tableAnomalies": stats["anomalies"],
            "checkErrors": stats["errors"],
        },
        "docs": [],
    }
    for doc_id in ALL_DOCS:
        d = docs[doc_id]
        m = d["meta"]
        index["docs"].append({
            "id": doc_id,
            "title": m["title"],
            "en": m["en"],
            "group": m["group"],
            "groupTitle": m["groupTitle"],
            "groupNum": m["groupNum"],
            "knowledge": m["knowledge"],
            "desc": m["desc"],
            "tags": m["tags"],
            "minutes": d["minutes"],
            "lines": d["lines"],
            "headings": [{"id": h["id"], "text": h["text"], "level": h["level"]} for h in d["headings"] if h["level"] in (2, 3)],
            "text": d["plain"],
        })
    return index


# ---------------------------------------------------------------------------
# HTML 模板
# ---------------------------------------------------------------------------
def nav_html(prefix: str, active: str, light: bool = False) -> str:
    items = [
        ("home", "index.html", "知识门户"),
        ("atlas", "atlas.html", "案例图谱"),
        ("map", "index.html#map", "内容地图"),
        ("docs", "docs/concepts.html", "文档阅读"),
        ("repo", "docs/readme.html", "仓库说明"),
    ]
    links = []
    for key, href, label in items:
        cls = " active" if key == active else ""
        links.append(f'<a class="{("nav-link" + cls).strip()}" href="{prefix}{href}">{label}</a>')
    return "\n        ".join(links)


def brand_html(prefix: str, mark: str, sub: str) -> str:
    return (
        f'<a class="brand" href="{prefix}index.html">'
        f'<span class="brand-mark">{mark}</span>'
        f'<span>{SITE_NAME}<span class="brand-sub">{sub}</span></span></a>'
    )


def render_side_nav(active_id: str, prefix: str = "") -> str:
    parts = []
    for gid, num, title, _desc, doc_list in GROUPS:
        docs_html = []
        for doc_id, dtitle, *_ in doc_list:
            cls = "side-doc active" if doc_id == active_id else "side-doc"
            docs_html.append(
                f'<a class="{cls}" href="{prefix}{doc_id}.html" data-doc="{doc_id}">'
                f'<span>{dtitle}</span><span class="en">{doc_id}.md</span></a>'
            )
        is_open = " open" if any(d[0] == active_id for d in doc_list) else ""
        parts.append(
            f'<details class="nav-group"{is_open}><summary><span><span class="gnum">{num}</span>{title}</span>'
            f'<span class="gcount">{len(doc_list)}</span></summary><div class="docs">{"".join(docs_html)}</div></details>'
        )
    extra = []
    for doc_id, fn, dtitle, *_ in EXTRA_DOCS:
        cls = "side-doc active" if doc_id == active_id else "side-doc"
        extra.append(
            f'<a class="{cls}" href="{prefix}{doc_id}.html" data-doc="{doc_id}">'
            f'<span>{dtitle}</span><span class="en">{fn}</span></a>'
        )
    parts.append(
        f'<details class="nav-group"{" open" if active_id in ("readme", "contributing") else ""}>'
        f'<summary><span><span class="gnum">07</span>仓库说明</span><span class="gcount">2</span></summary>'
        f'<div class="docs">{"".join(extra)}</div></details>'
    )
    return "\n".join(parts)


def render_portal_doc_map() -> str:
    cards = []
    for gid, num, title, desc, doc_list in GROUPS:
        chips = []
        for doc_id, dtitle, ddesc, dtags, know in doc_list:
            search = f"{dtitle} {doc_id}.md {ddesc} {dtags}".lower()
            badge = '<span class="k-dot" title="知识层">知</span>' if know else ""
            chips.append(
                f'<a class="doc-chip" href="docs/{doc_id}.html" data-doc="{doc_id}" data-search="{esc_attr(search)}">'
                f'<span class="doc-name">{badge}{dtitle}</span><span class="en">{doc_id}.md</span></a>'
            )
        cards.append(f'''
      <article class="group-card" data-group="{gid}" id="group-{gid}">
        <div class="group-head">
          <div><span class="g-num">GROUP {num}</span><h3>{title}</h3></div>
          <span class="g-count">{len(doc_list)} 篇</span>
        </div>
        <p class="group-desc">{desc}</p>
        <div class="doc-list">
          {"".join(chips)}
        </div>
      </article>''')
    return "\n".join(cards)


def portal_html(index: dict) -> str:
    s = index["stats"]
    maintenance_rows = [
        ("文档与篇数", f"{s['docs']} 份 · 正文 {s['mainDocs']} 篇 · 知识层 {s['knowledge']} 份"),
        ("案例节点", f"{s['cases']} 个（{s['indexCases']} 条机构索引 + {s['cases'] - s['indexCases']} 个国际单列）"),
        ("待核实 / 跟踪项", f"{s['pending']} 条 / {s['tracking']} 条"),
        ("内部链接与锚点", f"{s['internalLinks']} 条链接 · {s['anchors']} 个锚点 · 0 断链"),
        ("自动校验", f"表格异常 {s['tableAnomalies']} · 校验错误 {s['checkErrors']} · CI 阻断"),
        ("外链巡检", "每周一次 · 非阻断报告"),
    ]
    rows_html = "".join(f'<div class="maint-row"><span>{k}</span><span>{v}</span></div>' for k, v in maintenance_rows)
    terminal = f"$ python3 scripts/check_docs.py<br>markdown files: {s['docs']} · internal links: {s['internalLinks']} · anchors: {s['anchors']} · errors: {s['checkErrors']}"
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{SITE_NAME} — 把银行核心系统一次读懂</title>
<meta name="description" content="银行分布式核心系统资料集：29 份文档，按「案例在前、方案在后」组织，覆盖账务、架构、迁移、数据库、信用卡、支付清算与监管报送。">
<link rel="stylesheet" href="assets/site.css">
</head>
<body class="page-portal" id="top">

<div class="hero-shell">
  <div class="wrap">
    <header class="site-header dark">
      {brand_html("", "核", "DISTRIBUTED CORE BANKING")}
      <nav class="site-nav" aria-label="主导航">
        {nav_html("", "home")}
      </nav>
      <button class="nav-toggle" type="button" aria-label="打开导航" data-nav-toggle><span></span></button>
    </header>

    <div class="hero">
      <div class="hero-main">
        <p class="eyebrow">Open Knowledge Base · 资料快照 {SNAPSHOT_DATE}</p>
        <h1>把银行核心系统，<br>一次<em>读懂</em>。</h1>
        <p class="hero-lead">从复式记账到主机下切，从热点账户到分布式事务。{s['docs']} 份文档按「整体到局部」组织：<strong>案例在前、方案在后</strong>，每个数字都标清来源与可信度。</p>
        <div class="search-wrap" id="searchWrap">
          <div class="search-box" role="search">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path></svg>
            <input id="docSearch" type="search" placeholder="搜索 {s['docs']} 份文档：热点账户 / 主机下切 / GoldenDB / 一表通" aria-label="全站搜索" autocomplete="off" spellcheck="false">
            <button class="go" type="button" id="searchBtn">检索</button>
          </div>
          <div class="search-panel" id="searchPanel" role="listbox" aria-label="搜索结果" hidden></div>
        </div>
        <div class="quick">
          <span>试试</span>
          <button type="button" data-q="热点账户">热点账户</button>
          <button type="button" data-q="双余额">双余额</button>
          <button type="button" data-q="GoldenDB">GoldenDB</button>
          <button type="button" data-q="信用卡">信用卡</button>
          <button type="button" data-q="信创">信创</button>
          <button type="button" data-q="EAST">EAST</button>
          <span class="kbd-hint">按 <kbd>/</kbd> 聚焦搜索</span>
        </div>
        <div class="resume-slot" id="resumeSlot"></div>
      </div>
      <aside class="hero-side" aria-label="仓库快照">
        <div>
          <p class="snapshot-label">REPOSITORY SNAPSHOT · {SNAPSHOT_DATE}</p>
          <div class="snapshot-grid">
            <div class="stat"><strong>{s['docs']}<span>份</span></strong><p>正文与指南文档</p></div>
            <div class="stat"><strong>{s['knowledge']}<span>份</span></strong><p>提炼方案与判据的知识层</p></div>
            <div class="stat"><strong>{s['cases']}<span>个</span></strong><p>案例节点（{s['indexCases']} 条机构索引）</p></div>
            <div class="stat"><strong>{s['pending']}<span>条</span></strong><p>待核实证据缺口</p></div>
          </div>
        </div>
      </aside>
    </div>
  </div>
</div>

<section class="paths" id="paths">
  <div class="wrap">
    <div class="sec-head">
      <div>
        <p class="sec-kicker">START HERE</p>
        <h2>先选一条阅读路径</h2>
      </div>
      <p class="sec-desc">不必从第一篇读起。告诉网站你的角色或任务，它按依赖关系排好顺序，并标出每一步的产出。</p>
    </div>

    <div class="path-layout">
      <div class="path-tabs" role="tablist" aria-label="阅读路径">
        <button class="path-tab active" role="tab" data-path="beginner" aria-selected="true">
          <span class="num">01</span><span><span class="pt-title">第一次接触核心系统</span><span class="pt-sub">先建立账本直觉，再理解「分布在哪」</span></span>
        </button>
        <button class="path-tab" role="tab" data-path="architect" aria-selected="false">
          <span class="num">02</span><span><span class="pt-title">架构师 / 技术负责人</span><span class="pt-sub">从单元化、事务边界到迁移与安全闭环</span></span>
        </button>
        <button class="path-tab" role="tab" data-path="leader" aria-selected="false">
          <span class="num">03</span><span><span class="pt-title">决策者 / 项目管理者</span><span class="pt-sub">先看别人怎么走通，再算投入与组织账</span></span>
        </button>
      </div>
      <div class="path-panel" id="pathPanel" aria-live="polite"></div>
    </div>
  </div>
</section>

<section id="map">
  <div class="wrap">
    <div class="sec-head">
      <div>
        <p class="sec-kicker">KNOWLEDGE MAP</p>
        <h2>六组内容，一张地图</h2>
      </div>
      <p class="sec-desc">沿用仓库「整体 → 局部」的目录结构。输入关键词可即时过滤文档，点击任一条目直接进入阅读页。</p>
    </div>
    <div class="map-top">
      <div class="search-meta" id="searchMeta" aria-live="polite">共 {s['mainDocs']} 篇正文 · 点击带「知」标的为知识层文档</div>
      <button class="reset-btn" type="button" id="resetSearch">清除筛选</button>
    </div>

    <div class="groups" id="groups">
      {render_portal_doc_map()}
      <div class="empty-state" id="emptyState">没有匹配的文档。换一个关键词，或清除筛选。</div>
    </div>
  </div>
</section>

<section class="evidence" id="evidence">
  <div class="wrap">
    <div class="sec-head">
      <div>
        <p class="sec-kicker">TRUST LAYER</p>
        <h2>每个数字，都能回到出处</h2>
      </div>
      <p class="sec-desc">来源分级不是装饰，而是筛选器：一手的结论可直接引用，二手与待核实必须带着限定词使用。</p>
    </div>
    <div class="evidence-grid">
      <ul class="levels">
        <li><span class="badge primary">一手</span><p><strong>银行 / 厂商官网、年报、公告、官方署名文章。</strong>可直接作为结论引用，仍以原文口径为准。</p></li>
        <li><span class="badge auth">权威二手</span><p><strong>权威媒体或研究报告转述。</strong>用于补充脉络；关键数字回查原始披露。</p></li>
        <li><span class="badge second">二手</span><p><strong>一般媒体或第三方转述。</strong>只能作为线索，不写成已实现结论。</p></li>
        <li><span class="badge check">待核实</span><p><strong>仅有二手转述或搜索摘要线索。</strong>集中登记在 <a href="docs/verification.html">verification.md</a>，逐条核实销项。</p></li>
      </ul>
      <aside class="maint">
        <h3>持续维护，而不是一次性整理</h3>
        {rows_html}
        <div class="maint-code">{terminal}</div>
      </aside>
    </div>
  </div>
</section>

<footer>
  <div class="wrap foot-row">
    <span>资料截至 {SNAPSHOT_DATE}，不构成实施或投资建议 · 原创整理内容 CC BY-SA 4.0</span>
    <span><a href="{REPO_URL}" target="_blank" rel="noopener">GitHub 仓库</a> · <a href="docs/contributing.html">贡献指南</a> · <a href="{REPO_URL}/tree/main/prototypes" target="_blank" rel="noopener">原型档案</a></span>
  </div>
</footer>

<script src="assets/search-index.js"></script>
<script src="assets/portal.js"></script>
</body>
</html>
'''


def atlas_html(index: dict, cases_data: dict) -> str:
    s = index["stats"]
    meta = cases_data["meta"]
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>案例图谱 — {SITE_NAME}</title>
<meta name="description" content="把 41 条机构索引与 3 个国际单列案例放回同一条时间轴，按时期、类型、状态筛选，查看路线、指标、数据库与证据级别。">
<link rel="stylesheet" href="assets/site.css">
</head>
<body class="page-atlas" id="top">

<div class="top">
  <div class="wrap">
    <header class="site-header dark">
      {brand_html("", "图", "CASE ATLAS · 案例图谱")}
      <nav class="site-nav" aria-label="主导航">
        {nav_html("", "atlas")}
      </nav>
      <button class="nav-toggle" type="button" aria-label="打开导航" data-nav-toggle><span></span></button>
    </header>
    <div class="hero atlas-hero">
      <div>
        <p class="kicker">CASE ATLAS · 2014—2026</p>
        <h1>案例图谱</h1>
        <p class="lead">把 {meta['indexRows']} 条机构索引与 {meta['extras']} 个国际单列案例放回同一条时间轴。按类型、时期、状态筛选，点开即可看见路线、指标、原文摘录与证据级别。</p>
      </div>
      <div class="hero-stats">
        <div class="hs"><strong>{meta['total']}</strong><span>案例节点</span></div>
        <div class="hs"><strong>{meta['indexRows']}</strong><span>机构索引条目</span></div>
        <div class="hs"><strong>2014—2026</strong><span>时间跨度</span></div>
      </div>
    </div>
    <div class="timeline" id="timeline" role="tablist" aria-label="按时期筛选">
      <button class="tl-btn active" data-period="all" role="tab" aria-selected="true"><span class="range">ALL</span><span class="name">全部时期</span><span class="count" data-count="all"></span></button>
      <button class="tl-btn" data-period="early" role="tab" aria-selected="false"><span class="range">2014—2018</span><span class="name">政策驱动 + 起步</span><span class="count" data-count="early"></span></button>
      <button class="tl-btn" data-period="breakthrough" role="tab" aria-selected="false"><span class="range">2019—2021</span><span class="name">核心首例突破</span><span class="count" data-count="breakthrough"></span></button>
      <button class="tl-btn" data-period="scale" role="tab" aria-selected="false"><span class="range">2022—2024</span><span class="name">规模化推广</span><span class="count" data-count="scale"></span></button>
      <button class="tl-btn" data-period="finale" role="tab" aria-selected="false"><span class="range">2025—2026</span><span class="name">主机收官 + 在建</span><span class="count" data-count="finale"></span></button>
    </div>
  </div>
</div>

<main class="wrap">
  <section class="controls">
    <div class="control-row">
      <div class="chips" id="typeChips" aria-label="按机构类型筛选"></div>
      <label class="search">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path></svg>
        <input id="caseSearch" type="search" placeholder="搜索机构、数据库、关键词…" aria-label="搜索案例" autocomplete="off">
      </label>
    </div>
    <div class="status-row">
      <div class="stage-row">
        <div class="seg" id="stageSeg" aria-label="按状态筛选">
          <button class="active" data-stage="all">全部状态</button>
          <button data-stage="live">已投产</button>
          <button data-stage="pending">在建 / 观察</button>
        </div>
        <button class="reset-inline" type="button" id="clearFilters" hidden>清除全部筛选</button>
      </div>
      <span class="result-meta" id="resultMeta" aria-live="polite"></span>
    </div>
  </section>

  <div class="atlas-grid">
    <div class="list-pane">
      <div class="cards" id="caseCards"></div>
    </div>
    <aside class="detail-pane" aria-live="polite">
      <div class="detail-inner" id="detail"></div>
    </aside>
  </div>
</main>

<footer>
  <div class="wrap foot">
    <span>案例数据摘自 <a href="docs/cases.html">cases.md</a>（截至 {SNAPSHOT_DATE}）。精选条目附结构化指标，其余条目展示索引要点与原文摘录；完整来源链接见原文档。</span>
    <span><a href="index.html">知识门户</a> · <a href="docs/verification.html">待核实清单（{s['pending']} 条）</a></span>
  </div>
</footer>

<script src="assets/cases-data.js"></script>
<script src="assets/atlas.js"></script>
</body>
</html>
'''


def doc_html(doc_id: str, docs: dict) -> str:
    d = docs[doc_id]
    meta = d["meta"]
    idx = ALL_DOCS.index(doc_id)
    prev_id = ALL_DOCS[idx - 1] if idx > 0 else None
    next_id = ALL_DOCS[idx + 1] if idx < len(ALL_DOCS) - 1 else None

    def pager_item(pid: str | None, direction: str) -> str:
        if not pid:
            return f'<span class="pager-card pager-empty"><small>{direction}</small><span>—</span></span>'
        pm = DOC_META[pid]
        label = "← 上一篇" if direction == "PREV" else "下一篇 →"
        return (
            f'<a class="pager-card{" next" if direction != "PREV" else ""}" href="{pid}.html">'
            f'<small>{label}</small><strong>{pm["title"]}</strong><span>{pm["en"]}</span></a>'
        )

    layer_badge = '<span class="badge primary">知识层</span>' if meta["knowledge"] else '<span class="badge second">资料层</span>'
    if doc_id in ("readme", "contributing"):
        layer_badge = '<span class="badge second">仓库说明</span>'
    crumb_group = (
        f'<a href="../index.html#group-{meta["group"]}">{meta["groupTitle"]}</a>'
        if meta["group"] != "repo" else '<a href="../index.html">知识门户</a>'
    )
    source_url = f"{REPO_URL}/blob/main/{meta['en']}"
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{meta['title']} — {SITE_NAME}</title>
<meta name="description" content="{esc_attr(meta['desc'])}">
<link rel="stylesheet" href="../assets/site.css">
</head>
<body class="page-reader" id="top">
<div id="progress" aria-hidden="true"></div>

<header class="site-header light reader-header">
  <div class="wrap-wide top-inner">
    {brand_html("../", "阅", "DEEP READER · 文档阅读")}
    <nav class="site-nav" aria-label="主导航">
      {nav_html("../", "docs")}
    </nav>
    <div class="tools" aria-label="阅读工具">
      <button class="menu-btn" type="button" id="menuBtn" aria-label="打开文档目录" aria-expanded="false">目录</button>
      <span class="label">字号</span>
      <button type="button" id="fontDown" aria-label="缩小字号">A−</button>
      <button type="button" id="fontUp" aria-label="放大字号">A+</button>
    </div>
    <button class="nav-toggle" type="button" aria-label="打开导航" data-nav-toggle><span></span></button>
  </div>
</header>

<div class="sidebar-backdrop" id="sidebarBackdrop"></div>
<div class="reader-layout">
  <aside class="sidebar" id="sidebar" aria-label="文档目录">
    <div class="side-head">
      <div><p class="side-cap">LIBRARY · {len(MAIN_DOCS)} 篇正文</p><h2>文档目录</h2></div>
      <button class="side-toggle" type="button" id="toggleAll" aria-label="展开或收起全部分组">展开全部</button>
    </div>
    {render_side_nav(doc_id)}
    <div class="side-note">
      <strong>按案例查：</strong><a href="../atlas.html">打开案例图谱 →</a><br>
      <strong>回首页：</strong><a href="../index.html#map">六组内容地图</a>
    </div>
  </aside>

  <article class="reader" id="article" data-doc="{doc_id}">
    <nav class="crumbs" aria-label="面包屑">
      <a href="../index.html">首页</a><span>/</span>{crumb_group}<span>/</span><span class="current">{meta['title']}</span>
    </nav>
    <div class="doc-meta">
      {layer_badge}
      <span>{meta['en']}</span>
      <span>{d['lines']} 行</span>
      <span>约 {d['minutes']} 分钟</span>
      <span>资料快照 {SNAPSHOT_DATE}</span>
      <a class="meta-link" href="{source_url}" target="_blank" rel="noopener">在 GitHub 查看源文件 ↗</a>
    </div>
    <details class="mobile-toc" id="mobileToc">
      <summary>本文目录</summary>
      <div class="mobile-toc-body" id="mobileTocBody"></div>
    </details>
    <div class="md-body" id="mdBody">
{d['html']}
    </div>
    <nav class="doc-pager" aria-label="上一篇与下一篇">
      {pager_item(prev_id, "PREV")}
      {pager_item(next_id, "NEXT")}
    </nav>
    <div class="article-foot">
      <span>原创整理内容 CC BY-SA 4.0 · 第三方引用归原作者，仅做要点提炼与来源索引</span>
      <span>{meta['en']} · {SNAPSHOT_DATE}</span>
    </div>
  </article>

  <aside class="rail" aria-label="页内导航与关联">
    <div class="rail-card">
      <p class="rail-title">ON THIS PAGE</p>
      <h3>本文目录</h3>
      <ul class="toc" id="toc"></ul>
    </div>
    <div class="rail-card" id="relatedCard" hidden>
      <p class="rail-title">RELATED CASES</p>
      <h3>相关案例</h3>
      <div class="rel" id="relatedCases"></div>
    </div>
    <div class="rail-card">
      <p class="rail-title">SOURCE LEVELS</p>
      <h3>证据级别</h3>
      <div class="legend">
        <div><span class="badge primary">一手</span><span>官网 / 年报 / 公告</span></div>
        <div><span class="badge auth">权威二手</span><span>权威媒体 / 研究转述</span></div>
        <div><span class="badge second">二手</span><span>一般媒体 / 第三方</span></div>
        <div><span class="badge check">待核实</span><span><a href="verification.html">登记待核实清单</a></span></div>
      </div>
    </div>
    <div class="rail-card rail-nav">
      <a href="../index.html">← 返回知识门户</a>
      <a href="../atlas.html">案例图谱 →</a>
      <a href="../index.html?focus=search">全站搜索</a>
    </div>
    <a class="to-top" href="#top" data-to-top>↑ 返回顶部</a>
  </aside>
</div>

<button class="to-top-float" type="button" id="toTopFloat" aria-label="返回顶部">↑</button>
<div class="toast" id="toast" role="status" aria-live="polite"></div>

<script src="../assets/cases-data.js"></script>
<script src="../assets/reader.js"></script>
</body>
</html>
'''


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main() -> int:
    for _dir in (SITE, DOCS_OUT, ASSETS):
        if not _dir.exists():
            _dir.mkdir(parents=True)

    print("1/4 渲染 Markdown 文档…")
    docs = build_docs()
    print(f"    {len(docs)} 份文档，共 {sum(d['lines'] for d in docs.values())} 行")

    print("2/4 构建案例数据…")
    cases_data = build_cases(docs)
    print(f"    {cases_data['meta']['total']} 个案例节点（{cases_data['meta']['curated']} 个精选，{len(cases_data['excerpts'])} 段原文摘录）")

    print("3/4 计算统计与搜索索引…")
    stats = run_check_stats()
    search = build_search(docs, cases_data, stats)

    print("4/4 写出静态页面…")
    for doc_id, d in docs.items():
        (DOCS_OUT / f"{doc_id}.html").write_text(doc_html(doc_id, docs), encoding="utf-8")
    (SITE / "index.html").write_text(portal_html(search), encoding="utf-8")
    (SITE / "atlas.html").write_text(atlas_html(search, cases_data), encoding="utf-8")
    (ASSETS / "search-index.js").write_text(
        "window.DCB_SEARCH = " + json.dumps(search, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    (ASSETS / "cases-data.js").write_text(
        "window.CASE_DATA = " + json.dumps(cases_data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    # 让 GitHub Pages 跳过 Jekyll 处理，原样发布静态文件
    (SITE / ".nojekyll").write_text("", encoding="utf-8")

    total_kb = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file()) / 1024
    print(f"完成：{len(docs) + 2} 个 HTML 页面，site/ 共 {total_kb:.0f} KB")
    print(f"快照统计：{search['stats']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
