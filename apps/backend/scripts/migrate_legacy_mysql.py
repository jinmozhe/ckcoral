"""CK Coral 旧站 MySQL 导出文件 (temp/ckcoral.sql) 7 阶段标准化数据库迁移与 5 项平账核验 CLI。

安全与工程原则：
1. 默认以 --dry-run 只读预检模式运行，输出脱敏统计报告而不修改数据库。
2. 实际落库必须显式同时传入 --apply 与 --confirm-database <目标库名> 防误操作。
3. 硬编码丢弃 pin_user.pwd 明文密码列，绝不读取、输出或落库任何明文密码；老会员账号
   默认 password_hash=None，需通过短信找回密码设置符合新规范的 Argon2id 密码。
4. 因旧站图片/视频物理文件由人工后续处理，本期严禁往 assets 表伪造假文件记录，
   全部清洗后的旧媒体相对路径统一登记到 legacy_media_references 台账表。
5. 支持重复执行（基于 legacy_id_mappings 与唯一幂等键保证全量幂等）。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.identifiers import new_uuid7
from app.db.models.address import UserAddress
from app.db.models.asset import Asset
from app.db.models.ckcoral_ops import (
    CustomerFeedback,
    LegacyIdMapping,
    LegacyMediaReference,
    LegacyOrderArchive,
    PointsRule,
)
from app.db.models.content_page import ContentPage
from app.db.models.distribution import (
    MemberLevel,
    MemberLevelCondition,
    MemberProfile,
    PointsAccount,
    PointsLedger,
    WalletAccount,
)
from app.db.models.identity import User
from app.db.models.inventory import InventoryAccount
from app.db.models.order import Order, OrderEvent, OrderItem
from app.db.models.product import Category, Product, ProductExtraCategory, ProductSku
from app.db.transaction import transaction_scope

_TARGET_TABLES = frozenset(
    {
        "pin_category",
        "pin_user_rank",
        "pin_points_rule",
        "pin_page",
        "pin_user",
        "pin_goods",
        "pin_goods_cat",
        "pin_goods_gallery",
        "pin_order",
        "pin_order_goods",
        "pin_points",
        "pin_feedback",
    }
)

_FORBIDDEN_COLUMNS: dict[str, set[str]] = {
    "pin_user": {"pwd", "password"},
}

_HK_8 = re.compile(r"^[0-9]{8}$")
_CN_11 = re.compile(r"^1[3-9][0-9]{9}$")
_E164_VALID = re.compile(r"^\+(?:852[0-9]{8}|861[3-9][0-9]{9})$")
_CREATE_START_RE = re.compile(r"^CREATE\s+TABLE\s+`([^`]+)`\s*\(", re.IGNORECASE)
_INSERT_HEADER_RE = re.compile(
    r"^INSERT\s+INTO\s+`([^`]+)`(?:\s*\(([^)]+)\))?\s+VALUES\s*(.*)$",
    re.IGNORECASE,
)

# 与前端 @vant/area-data 对齐的香港 18 区行政区精准匹配规则。
# 每项结构为：(province_code, province, city_code, city, district_code, district, keywords)
# 注意匹配顺序：更具体的跨边界地标（如深水埗区的畢架山花園、龍坪道、又一城）需置于更宽泛词（如畢架山）之前。
_EXACT_REGION_RULES: tuple[tuple[str, str, str, str, str, str, tuple[str, ...]], ...] = (
    # 香港岛 (810100)
    (
        "810000",
        "香港特别行政区",
        "810100",
        "香港岛",
        "810101",
        "中西区",
        (
            "中西區",
            "中西区",
            "中環",
            "中环",
            "上環",
            "上环",
            "西環",
            "西环",
            "堅尼地城",
            "坚尼地城",
            "石塘咀",
            "西營盤",
            "西营盘",
            "半山",
            "金鐘",
            "金钟",
            "山頂",
            "山顶",
            "羅便臣道",
            "罗便臣道",
            "花園道",
            "花园道",
            "愛都大廈",
            "爱都大厦",
            "麥當勞道",
            "麦当劳道",
            "西摩道",
            "福澤花園",
            "福泽花园",
            "皇后大道西",
            "皇后大道中",
            "central",
            "sheung wan",
            "sai ying pun",
            "kennedy town",
            "admiralty",
            "mid-levels",
            "plantation road",
            "robinson road",
            "seymour road",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810100",
        "香港岛",
        "810102",
        "湾仔区",
        (
            "灣仔",
            "湾仔",
            "銅鑼灣",
            "铜锣湾",
            "跑馬地",
            "跑马地",
            "大坑",
            "天后",
            "渣甸山",
            "司徒拔道",
            "肇輝臺",
            "肇辉台",
            "利園山道",
            "利园山道",
            "wan chai",
            "wanchai",
            "causeway bay",
            "cwb",
            "happy valley",
            "tin hau",
            "lee garden",
            "shiu fai terrace",
            "stubbs road",
            "greenville gardens",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810100",
        "香港岛",
        "810103",
        "东区",
        (
            "東區",
            "东区",
            "北角",
            "炮台山",
            "鰂魚涌",
            "鲗鱼涌",
            "太古",
            "西灣河",
            "西湾河",
            "筲箕灣",
            "筲箕湾",
            "柴灣",
            "柴湾",
            "小西灣",
            "小西湾",
            "杏花邨",
            "杏花村",
            "康怡",
            "海光街",
            "海光苑",
            "north point",
            "fortress hill",
            "quarry bay",
            "taikoo",
            "sai wan ho",
            "shau kei wan",
            "chai wan",
            "siu sai wan",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810100",
        "香港岛",
        "810104",
        "南区",
        (
            "南區",
            "南区",
            "香港仔",
            "鴨脷洲",
            "鸭脷洲",
            "鴨利洲",
            "鸭利洲",
            "黃竹坑",
            "黄竹坑",
            "薄扶林",
            "數碼港",
            "数码港",
            "淺水灣",
            "浅水湾",
            "南灣道",
            "南湾道",
            "南灣大廈",
            "南湾大厦",
            "貝沙灣",
            "贝沙湾",
            "置富花園",
            "置富花园",
            "赤柱",
            "石澳",
            "華富",
            "华富",
            "海怡",
            "aberdeen",
            "ap lei chau",
            "wong chuk hang",
            "pok fu lam",
            "repulse bay",
            "stanley",
            "chi fu fa yuen",
        ),
    ),
    # 九龙 (810200) —— 深水埗区置前以优先匹配畢架山花園、龍坪道、又一城等边界地标
    (
        "810000",
        "香港特别行政区",
        "810200",
        "九龙",
        "810203",
        "深水埗区",
        (
            "深水埗",
            "長沙灣",
            "长沙湾",
            "長沙湾",
            "长沙灣",
            "荔枝角",
            "茘枝角",
            "茘支角",
            "荔支角",
            "美孚",
            "石硤尾",
            "石硖尾",
            "又一村",
            "又一城",
            "南昌",
            "福華街",
            "福华街",
            "蘇屋村",
            "蘇屋邨",
            "苏屋村",
            "苏屋邨",
            "深旺道",
            "匯璽",
            "汇玺",
            "李鄭屋",
            "李郑屋",
            "龍坪道",
            "龙坪道",
            "畢架山花園",
            "毕架山花园",
            "sham shui po",
            "cheung sha wan",
            "lai chi kok",
            "mei foo",
            "shek kip mei",
            "beacon heights",
            "festival walk",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810200",
        "九龙",
        "810202",
        "油尖旺区",
        (
            "油尖旺",
            "尖沙咀",
            "佐敦",
            "油麻地",
            "旺角",
            "太子",
            "大角咀",
            "大角嘴",
            "柯士甸",
            "奧運",
            "奥运",
            "金魚街",
            "金鱼街",
            "魚街",
            "鱼街",
            "維港灣",
            "维港湾",
            "花園街",
            "花园街",
            "亞皆老街",
            "亚皆老街",
            "窩打老道",
            "窝打老道",
            "砵蘭街",
            "砵兰街",
            "西九紀律部隊宿舍",
            "西九纪律部队宿舍",
            "西九龍紀律部隊宿舍",
            "西九龙纪律部队宿舍",
            "tsim sha tsui",
            "jordan",
            "yau ma tei",
            "mong kok",
            "mongkok",
            "prince edward",
            "tai kok tsui",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810200",
        "九龙",
        "810201",
        "九龙城区",
        (
            "九龍城",
            "九龙城",
            "紅磡",
            "红磡",
            "土瓜灣",
            "土瓜湾",
            "何文田",
            "九龍塘",
            "九龙塘",
            "啟德",
            "启德",
            "黃埔",
            "黄埔",
            "馬頭圍",
            "马头围",
            "馬頭角",
            "马头角",
            "嘉多利山",
            "布力架街",
            "安域道",
            "畢架山",
            "毕架山",
            "kowloon city",
            "hung hom",
            "to kwa wan",
            "ho man tin",
            "kowloon tong",
            "kai tak",
            "whampoa",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810200",
        "九龙",
        "810204",
        "黄大仙区",
        (
            "黃大仙",
            "黄大仙",
            "鑽石山",
            "钻石山",
            "慈雲山",
            "慈云山",
            "樂富",
            "乐富",
            "新蒲崗",
            "新蒲岗",
            "新浦崗",
            "新浦岗",
            "譽港灣",
            "誉港湾",
            "彩虹",
            "彩雲邨",
            "彩云邨",
            "彩雲村",
            "彩云村",
            "牛池灣",
            "牛池湾",
            "橫頭磡",
            "横头磡",
            "竹園",
            "竹园",
            "wong tai sin",
            "diamond hill",
            "tsz wan shan",
            "lok fu",
            "san po kong",
            "choi hung",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810200",
        "九龙",
        "810205",
        "观塘区",
        (
            "觀塘",
            "观塘",
            "官塘",
            "牛頭角",
            "牛头角",
            "九龍灣",
            "九龙湾",
            "藍田",
            "蓝田",
            "油塘",
            "秀茂坪",
            "茶果嶺",
            "茶果岭",
            "麗港城",
            "丽港城",
            "淘大",
            "德福",
            "順利",
            "顺利",
            "鴻圖道",
            "鸿图道",
            "康寧道",
            "康宁道",
            "月華街",
            "月华街",
            "翠屏邨",
            "翠屏村",
            "kwun tong",
            "ngau tau kok",
            "kowloon bay",
            "lam tin",
            "yau tong",
            "sau mau ping",
        ),
    ),
    # 新界 (810300)
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810301",
        "北区",
        (
            "北區",
            "北区",
            "上水",
            "粉嶺",
            "粉岭",
            "皇后山",
            "皇澄樓",
            "皇澄楼",
            "打鼓嶺",
            "打鼓岭",
            "沙頭角",
            "沙头角",
            "古洞",
            "聯和墟",
            "联和墟",
            "sheung shui",
            "fanling",
            "sha tau kok",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810302",
        "大埔区",
        ("大埔", "太和", "白石角", "康樂園", "康乐园", "林村", "大美督", "汀角", "tai po", "tai wo"),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810303",
        "沙田区",
        (
            "沙田",
            "大圍",
            "大围",
            "名城",
            "火炭",
            "御龍山",
            "御龙山",
            "九肚山",
            "麗坪路",
            "丽坪路",
            "馬鞍山",
            "马鞍山",
            "石門",
            "石门",
            "小瀝源",
            "小沥源",
            "第一城",
            "烏溪沙",
            "乌溪沙",
            "禾輋",
            "瀝源",
            "沥源",
            "秦石",
            "新田圍",
            "顯徑",
            "显径",
            "圓洲角",
            "sha tin",
            "shatin",
            "tai wai",
            "fo tan",
            "ma on shan",
            "shek mun",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810304",
        "西贡区",
        (
            "西貢",
            "西贡",
            "將軍澳",
            "将军澳",
            "坑口",
            "寶琳",
            "宝琳",
            "寶林",
            "宝林",
            "新都城",
            "欣景路",
            "調景嶺",
            "调景岭",
            "康城",
            "日出康城",
            "清水灣",
            "清水湾",
            "淸水灣",
            "淸水湾",
            "傲瀧",
            "傲泷",
            "蠔涌",
            "蚝涌",
            "翠林",
            "尚德",
            "sai kung",
            "tseung kwan o",
            "tko",
            "shek kok road",
            "beaumount",
            "beaumont",
            "manor hill",
            "hang hau",
            "po lam",
            "tiu keng leng",
            "lohas park",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810305",
        "元朗区",
        (
            "元朗",
            "天水圍",
            "天水围",
            "天慈",
            "天耀",
            "天悅",
            "天悦",
            "天恆",
            "天恒",
            "天頌",
            "天颂",
            "天富",
            "天瑞",
            "銀座",
            "银座",
            "樂湖",
            "乐湖",
            "洪水橋",
            "洪水桥",
            "錦田",
            "锦田",
            "錦上路",
            "锦上路",
            "錦繡花園",
            "锦绣花园",
            "錦綉花園",
            "锦绣花园",
            "石崗",
            "石岗",
            "大棠路",
            "采葉庭",
            "采叶庭",
            "八鄉",
            "八乡",
            "流浮山",
            "屏山",
            "廈村",
            "厦村",
            "朗屏",
            "新田",
            "落馬洲",
            "落马洲",
            "yuen long",
            "tin shui wai",
            "hung shui kiu",
            "kam tin",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810306",
        "屯门区",
        (
            "屯門",
            "屯门",
            "兆康",
            "友愛",
            "友爱",
            "安定",
            "良景",
            "大興",
            "大兴",
            "山景",
            "湖景",
            "蝴蝶",
            "黃金海岸",
            "黄金海岸",
            "藍地",
            "蓝地",
            "掃管笏",
            "扫管笏",
            "tuen mun",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810307",
        "荃湾区",
        (
            "荃灣",
            "荃湾",
            "荃德花園",
            "荃德花园",
            "荃運工業中心",
            "荃运工业中心",
            "青龍頭",
            "青龙头",
            "豪景花園",
            "豪景花园",
            "欣澳",
            "深井",
            "馬灣",
            "马湾",
            "汀九",
            "梨木樹",
            "梨木树",
            "麗城",
            "丽城",
            "愉景新城",
            "tsuen wan",
            "sham tseng",
            "ma wan",
            "sunny bay",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810308",
        "葵青区",
        (
            "葵青",
            "葵涌",
            "葵湧",
            "葵盛",
            "葵芳",
            "葵興",
            "葵兴",
            "葵昌路",
            "大連排道",
            "大连排道",
            "打磚坪街",
            "打砖坪街",
            "打磚平街",
            "打砖平街",
            "青衣",
            "荔景",
            "大窩口",
            "大窝口",
            "石蔭",
            "石荫",
            "石籬",
            "石篱",
            "安蔭",
            "安荫",
            "祖堯",
            "祖尧",
            "長康",
            "長安",
            "長發",
            "kwai chung",
            "kwai fong",
            "kwai hing",
            "tsing yi",
            "lai king",
        ),
    ),
    (
        "810000",
        "香港特别行政区",
        "810300",
        "新界",
        "810309",
        "离岛区",
        (
            "離島",
            "离岛",
            "東涌",
            "东涌",
            "大嶼山",
            "大屿山",
            "愉景灣",
            "愉景湾",
            "梅窩",
            "梅窝",
            "長洲",
            "长洲",
            "南丫島",
            "南丫岛",
            "坪洲",
            "大澳",
            "赤鱲角",
            "赤腊角",
            "機場",
            "机场",
            "tung chung",
            "lantau",
            "discovery bay",
            "cheung chau",
            "lamma",
            "peng chau",
        ),
    ),
)


def _parse_mysql_tuples(values_sql: str) -> Iterator[list[str | None]]:
    """流式解析 MySQL INSERT VALUES (...),(...)，精确处理单引号、转义与 NULL。"""
    n = len(values_sql)
    i = 0
    while i < n:
        while i < n and values_sql[i] in " \t\r\n,":
            i += 1
        if i >= n or values_sql[i] != "(":
            break
        i += 1  # skip '('
        row: list[str | None] = []
        while i < n:
            while i < n and values_sql[i] in " \t\r\n":
                i += 1
            if i >= n:
                break
            ch = values_sql[i]
            if ch == ")":
                i += 1
                break
            if ch == "'":
                i += 1
                buf: list[str] = []
                while i < n:
                    c = values_sql[i]
                    if c == "\\":
                        i += 1
                        if i >= n:
                            break
                        esc = values_sql[i]
                        mapping = {"n": "\n", "r": "\r", "t": "\t", "0": "\x00", "'": "'", '"': '"', "\\": "\\"}
                        buf.append(mapping.get(esc, esc))
                        i += 1
                    elif c == "'":
                        if i + 1 < n and values_sql[i + 1] == "'":
                            buf.append("'")
                            i += 2
                        else:
                            i += 1
                            break
                    else:
                        buf.append(c)
                        i += 1
                row.append("".join(buf))
            else:
                start = i
                while i < n and values_sql[i] not in ",)":
                    i += 1
                token = values_sql[start:i].strip()
                row.append(None if token.upper() == "NULL" else token)
            while i < n and values_sql[i] in " \t\r\n":
                i += 1
            if i < n and values_sql[i] == ",":
                i += 1
            elif i < n and values_sql[i] == ")":
                i += 1
                break
        yield row


def _statement_ends_outside_quotes(line: str, in_quote: bool) -> tuple[bool, bool]:
    """扫描一行文本更新是否在单引号内，判断该行末尾（忽略空白）是否以分号结束当前 SQL 语句。"""
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_quote:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                if i + 1 < n and line[i + 1] == "'":
                    i += 2
                    continue
                in_quote = False
            i += 1
        else:
            if ch == "'":
                in_quote = True
            i += 1
    ends = (not in_quote) and line.rstrip().endswith(";")
    return ends, in_quote


def parse_legacy_dump(sql_path: Path) -> dict[str, list[dict[str, str | None]]]:
    """流式读取旧库 MySQL dump（支持大小写与多行 INSERT），硬编码剥离禁用明文密码列。"""
    schemas: dict[str, list[str]] = {}
    data: dict[str, list[dict[str, str | None]]] = {table: [] for table in _TARGET_TABLES}

    current_create: str | None = None
    active_insert_table: str | None = None
    active_insert_cols: list[str] = []
    active_insert_chunks: list[str] = []
    active_in_quote = False

    def flush_insert() -> None:
        nonlocal active_insert_table, active_insert_cols, active_insert_chunks, active_in_quote
        if active_insert_table is None:
            return
        tbl = active_insert_table
        cols = active_insert_cols or schemas.get(tbl, [])
        if cols:
            values_sql = "\n".join(active_insert_chunks).rstrip()
            if values_sql.endswith(";"):
                values_sql = values_sql[:-1]
            forbidden = _FORBIDDEN_COLUMNS.get(tbl, set())
            for values in _parse_mysql_tuples(values_sql):
                record: dict[str, str | None] = {}
                for col_name, val in zip(cols, values, strict=False):
                    if col_name in forbidden:
                        continue
                    record[col_name] = val
                data[tbl].append(record)
        active_insert_table = None
        active_insert_cols = []
        active_insert_chunks = []
        active_in_quote = False

    with sql_path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            if active_insert_table is not None:
                active_insert_chunks.append(raw_line.rstrip("\r\n"))
                ends, active_in_quote = _statement_ends_outside_quotes(raw_line, active_in_quote)
                if ends:
                    flush_insert()
                continue

            line = raw_line.strip()
            if not line or line.startswith("--") or line.startswith("/*"):
                continue

            if current_create is not None:
                if line.startswith(")"):
                    current_create = None
                    continue
                if line.startswith("`"):
                    col_end = line.find("`", 1)
                    if col_end > 1:
                        schemas[current_create].append(line[1:col_end])
                continue

            create_match = _CREATE_START_RE.match(line)
            if create_match:
                tbl = create_match.group(1)
                if tbl in _TARGET_TABLES:
                    current_create = tbl
                    schemas[tbl] = []
                continue

            ins_match = _INSERT_HEADER_RE.match(line)
            if ins_match:
                tbl = ins_match.group(1)
                if tbl not in _TARGET_TABLES:
                    continue
                explicit_cols = ins_match.group(2)
                cols = [c.strip().strip("`") for c in explicit_cols.split(",")] if explicit_cols else []
                tail = ins_match.group(3)
                active_insert_table = tbl
                active_insert_cols = cols
                active_insert_chunks = [tail]
                ends, active_in_quote = _statement_ends_outside_quotes(tail, False)
                if ends:
                    flush_insert()
    return data


def _to_int(val: str | None, default: int = 0) -> int:
    if val is None or not str(val).strip():
        return default
    try:
        return int(float(str(val).strip()))
    except ValueError:
        return default


def _to_decimal(val: str | None, default: str = "0.00") -> Decimal:
    if val is None or not str(val).strip():
        return Decimal(default)
    try:
        parsed = Decimal(str(val).strip())
        if not parsed.is_finite():
            return Decimal(default)
        return parsed.quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal(default)
    except ValueError:
        return Decimal(default)


def _to_utc(unix_ts: str | None) -> datetime:
    sec = _to_int(unix_ts, 0)
    if sec <= 0:
        return datetime.now(UTC)
    try:
        return datetime.fromtimestamp(sec, tz=UTC)
    except OverflowError:
        return datetime.now(UTC)
    except OSError:
        return datetime.now(UTC)
    except ValueError:
        return datetime.now(UTC)


def _normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"[\s\-()]", "", raw.strip())
    if not digits:
        return None
    if _E164_VALID.fullmatch(digits):
        return digits
    if digits.startswith("852") and len(digits) == 11 and _HK_8.fullmatch(digits[3:]):
        return f"+{digits}"
    if digits.startswith("86") and len(digits) == 13 and _CN_11.fullmatch(digits[2:]):
        return f"+{digits}"
    if _HK_8.fullmatch(digits):
        return f"+852{digits}"
    if _CN_11.fullmatch(digits):
        return f"+86{digits}"
    return None


def _clean_media_path(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("\\", "/")
    if not cleaned or cleaned in {"/", ".", "0", "null", "NULL"}:
        return None
    return cleaned.lstrip("/")[:500]


def _slugify(raw: str, prefix: str, legacy_id: str) -> str:
    candidate = re.sub(r"[^a-z0-9_-]+", "-", raw.strip().lower()).strip("-_")
    if not candidate or not candidate[0].isalpha():
        candidate = f"{prefix}-{legacy_id}"
    return candidate[:60]


def _resolve_legacy_address_region(address_text: str) -> tuple[str, str, str, str, str, str, bool]:
    """根据旧库自由文本地址解析标准三级行政区编码与名称。

    返回 (province_code, province, city_code, city, district_code, district, is_exact_district)。
    对于特别简略、无法识别具体区或市的地址，对应下级编码与名称留空字符串，仅保留可确认的上级区域与详细地址原文。
    """
    text = address_text.strip()
    lower = re.sub(r"\s+", " ", text.lower())

    for p_code, p_name, c_code, c_name, d_code, d_name, keywords in _EXACT_REGION_RULES:
        for kw in keywords:
            if any(ord(ch) > 127 for ch in kw):
                if kw in text:
                    return p_code, p_name, c_code, c_name, d_code, d_name, True
            else:
                # 多词英文地名允许在粘连或紧邻数字时命中，单词缩写仍要求词边界避免误伤。
                if " " in kw:
                    if kw in lower:
                        return p_code, p_name, c_code, c_name, d_code, d_name, True
                elif re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower):
                    return p_code, p_name, c_code, c_name, d_code, d_name, True

    if any(kw in text for kw in ("澳門", "澳门")) or "macau" in lower or "macao" in lower:
        return "820000", "澳门特别行政区", "", "", "", "", False

    if "深圳" in text:
        return "440000", "广东省", "440300", "深圳市", "", "", False
    if "廣州" in text or "广州" in text:
        return "440000", "广东省", "440100", "广州市", "", "", False
    if "珠海" in text:
        return "440000", "广东省", "440400", "珠海市", "", "", False
    if "東莞" in text or "东莞" in text:
        return "440000", "广东省", "441900", "东莞市", "", "", False
    if "佛山" in text:
        return "440000", "广东省", "440600", "佛山市", "", "", False
    if "中山" in text:
        return "440000", "广东省", "442000", "中山市", "", "", False

    if any(kw in text for kw in ("港島", "港岛", "香港島", "香港岛")):
        return "810000", "香港特别行政区", "810100", "香港岛", "", "", False
    if any(kw in text for kw in ("九龍", "九龙")) or re.search(r"(?<![a-z0-9])(kowloon|kln)(?![a-z0-9])", lower):
        return "810000", "香港特别行政区", "810200", "九龙", "", "", False
    if "新界" in text or re.search(r"(?<![a-z0-9])(nt|n\.t\.)(?![a-z0-9])", lower):
        return "810000", "香港特别行政区", "810300", "新界", "", "", False
    if "香港" in text or re.search(r"(?<![a-z0-9])(hong\s*kong|hk)(?![a-z0-9])", lower):
        return "810000", "香港特别行政区", "", "", "", "", False

    # 特别简略且无明确省/市/区线索的地址：不强行选择省市区，原文完整保留在 street_address。
    return "", "", "", "", "", "", False


def build_dry_run_report(data: dict[str, list[dict[str, str | None]]]) -> dict[str, Any]:
    """生成只读脱敏预检报告（绝不输出任何单条用户个人数据或明文密码）。"""
    orders = data["pin_order"]
    direct_status_counts: Counter[str] = Counter()
    isolated_reasons: Counter[str] = Counter()
    for row in orders:
        o_type = (row.get("order_type") or "").strip().lower()
        p_type = (row.get("pay_type") or "").strip().lower()
        status = (row.get("status") or "").strip()
        if o_type == "goods" and p_type == "face" and status in {"1", "2", "3"}:
            direct_status_counts[status] += 1
        else:
            isolated_reasons[
                f"order_type={o_type or 'empty'}|pay_type={p_type or 'empty'}|status={status or 'empty'}"
            ] += 1

    media_counts: Counter[str] = Counter()
    for row in data["pin_goods"]:
        for field in ("original_img", "goods_img", "goods_thumb", "files", "files_url"):
            if _clean_media_path(row.get(field)):
                media_counts[f"pin_goods.{field}"] += 1
    for row in data["pin_goods_gallery"]:
        if _clean_media_path(row.get("img_url")):
            media_counts["pin_goods_gallery.img_url"] += 1
    for row in data["pin_category"]:
        if _clean_media_path(row.get("logo")):
            media_counts["pin_category.logo"] += 1
    for row in data["pin_feedback"]:
        if _clean_media_path(row.get("pic")):
            media_counts["pin_feedback.pic"] += 1
    for row in data["pin_user"]:
        if _clean_media_path(row.get("head")):
            media_counts["pin_user.head"] += 1

    phone_valid = 0
    phone_invalid_or_empty = 0
    total_legacy_points = 0
    user_addr_total = 0
    user_addr_exact_district = 0
    user_addr_unclassified_district = 0
    for u in data["pin_user"]:
        if _normalize_phone(u.get("mobile")):
            phone_valid += 1
        else:
            phone_invalid_or_empty += 1
        total_legacy_points += max(0, _to_int(u.get("points"), 0))
        raw_addr = (u.get("address") or "").strip()
        if raw_addr:
            user_addr_total += 1
            _, _, _, _, _, _, is_exact = _resolve_legacy_address_region(raw_addr)
            if is_exact:
                user_addr_exact_district += 1
            else:
                user_addr_unclassified_district += 1

    return {
        "mode": "dry_run",
        "forbidden_columns_stripped": {k: sorted(v) for k, v in _FORBIDDEN_COLUMNS.items()},
        "table_row_counts": {tbl: len(rows) for tbl, rows in sorted(data.items())},
        "users_summary": {
            "total": len(data["pin_user"]),
            "normalized_hk_or_cn_phones": phone_valid,
            "missing_or_non_standard_phones": phone_invalid_or_empty,
            "legacy_points_sum": total_legacy_points,
        },
        "user_addresses_summary": {
            "non_empty_pin_user_addresses": user_addr_total,
            "exact_standard_district_matched": user_addr_exact_district,
            "unclassified_district_fallback": user_addr_unclassified_district,
        },
        "orders_classification": {
            "direct_meetup_eligible": dict(direct_status_counts),
            "direct_meetup_total": sum(direct_status_counts.values()),
            "isolated_to_archive_total": sum(isolated_reasons.values()),
            "isolated_top_buckets": dict(isolated_reasons.most_common(12)),
        },
        "legacy_media_references_detected": dict(media_counts),
        "assets_table_policy": "STRICT_ZERO_FAKE_RECORDS (media paths recorded only in legacy_media_references)",
    }


async def _load_mappings(session: AsyncSession) -> dict[tuple[str, str, str], UUID]:
    rows = (await session.scalars(select(LegacyIdMapping))).all()
    return {(r.legacy_table, r.legacy_id, r.entity_type): r.new_id for r in rows}


def _record_mapping(
    session: AsyncSession,
    cache: dict[tuple[str, str, str], UUID],
    *,
    legacy_table: str,
    legacy_id: str,
    entity_type: str,
    new_id: UUID,
) -> None:
    key = (legacy_table, legacy_id, entity_type)
    if key not in cache:
        session.add(
            LegacyIdMapping(
                id=new_uuid7(),
                entity_type=entity_type,
                legacy_table=legacy_table,
                legacy_id=legacy_id,
                new_id=new_id,
            )
        )
        cache[key] = new_id


async def _add_media_ref_if_missing(
    session: AsyncSession,
    seen_media: set[tuple[str, UUID, str, str]],
    *,
    entity_type: str,
    entity_id: UUID,
    legacy_table: str,
    legacy_id: str,
    field_name: str,
    raw_path: str | None,
    target_scene: str,
    target_dir_hint: str,
) -> bool:
    cleaned = _clean_media_path(raw_path)
    if not cleaned:
        return False
    dedup_key = (entity_type, entity_id, field_name, cleaned)
    if dedup_key in seen_media:
        return False
    seen_media.add(dedup_key)
    session.add(
        LegacyMediaReference(
            id=new_uuid7(),
            entity_type=entity_type,
            entity_id=entity_id,
            legacy_table=legacy_table,
            legacy_id=legacy_id,
            field_name=field_name,
            legacy_path=cleaned,
            target_scene=target_scene,
            target_dir_hint=target_dir_hint,
            status="pending_manual_copy",
        )
    )
    return True


async def apply_migration(session: AsyncSession, data: dict[str, list[dict[str, str | None]]]) -> dict[str, Any]:
    """按 M1 -> M7 严格顺序幂等落库，并在完成后执行 5 项平账核验。"""
    mappings = await _load_mappings(session)
    existing_media = {
        (r.entity_type, r.entity_id, r.field_name, r.legacy_path)
        for r in (await session.scalars(select(LegacyMediaReference))).all()
    }
    stats: Counter[str] = Counter()

    async with transaction_scope(session):
        # ---------------- M1: 分类、会员等级、积分规则、单页 ----------------
        cat_rows = data["pin_category"]
        used_cat_slugs = {s for s in (await session.scalars(select(Category.slug))).all() if s}
        for row in cat_rows:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_category", lid, "category") in mappings:
                continue
            slug = _slugify(row.get("seourl") or row.get("url") or f"cat-{lid}", "cat", lid)
            while slug in used_cat_slugs:
                slug = f"{slug[:50]}-{lid}"[:64]
            used_cat_slugs.add(slug)
            ratio = _to_decimal(row.get("money_points"), "0.00")
            if ratio < Decimal("0"):
                ratio = Decimal("0.00")
            if ratio > Decimal("10"):
                ratio = Decimal("10.00")
            cid = new_uuid7()
            session.add(
                Category(
                    id=cid,
                    name=(row.get("name") or f"分类{lid}").strip()[:100],
                    slug=slug,
                    parent_id=None,
                    description=(row.get("description") or "").strip(),
                    sort_order=max(0, _to_int(row.get("sort"), 100)),
                    points_earn_ratio=ratio,
                    is_active=_to_int(row.get("status"), 1) == 1,
                    revision=1,
                )
            )
            _record_mapping(
                session, mappings, legacy_table="pin_category", legacy_id=lid, entity_type="category", new_id=cid
            )
            stats["m1_categories_created"] += 1
        await session.flush()

        # 第二遍补齐父级分类（避免自引用和循环引用）
        for row in cat_rows:
            lid = str(row.get("id") or "").strip()
            pid = str(row.get("pid") or "0").strip()
            if not lid or pid in {"", "0"} or pid == lid:
                continue
            cid = mappings.get(("pin_category", lid, "category"))
            parent_uuid = mappings.get(("pin_category", pid, "category"))
            if cid and parent_uuid and cid != parent_uuid:
                cat_obj = await session.get(Category, cid)
                if cat_obj is not None and cat_obj.parent_id is None:
                    cat_obj.parent_id = parent_uuid

        # 会员等级与累计消费升级门槛（先插 MemberLevel 并 flush，再插子表 MemberLevelCondition）
        used_rank_codes = {c for c in (await session.scalars(select(MemberLevel.code))).all()}
        used_ranks = {r for r in (await session.scalars(select(MemberLevel.level_rank))).all()}
        next_rank_seq = (max(used_ranks) + 1) if used_ranks else 1
        pending_conditions: list[MemberLevelCondition] = []
        for row in sorted(data["pin_user_rank"], key=lambda r: (_to_int(r.get("sort"), 10), _to_int(r.get("id"), 0))):
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_user_rank", lid, "member_level") in mappings:
                continue
            code = f"legacy_rank_{lid}"[:32]
            while code in used_rank_codes:
                code = f"lr_{lid}_{next_rank_seq}"[:32]
            used_rank_codes.add(code)
            discount_raw = _to_int(row.get("discount"), 100)
            factor = Decimal(max(0, min(100, discount_raw))) / Decimal("100")
            lvl_id = new_uuid7()
            session.add(
                MemberLevel(
                    id=lvl_id,
                    code=code,
                    name=(row.get("name") or f"等级{lid}").strip()[:100],
                    discount_factor=factor.quantize(Decimal("0.000001")),
                    level_rank=next_rank_seq,
                    sort_order=max(0, _to_int(row.get("sort"), 10)),
                    revision=1,
                    is_active=_to_int(row.get("status"), 1) == 1,
                )
            )
            next_rank_seq += 1
            _record_mapping(
                session,
                mappings,
                legacy_table="pin_user_rank",
                legacy_id=lid,
                entity_type="member_level",
                new_id=lvl_id,
            )
            consume_threshold = _to_decimal(row.get("consume"), "0.00")
            if consume_threshold > Decimal("0"):
                pending_conditions.append(
                    MemberLevelCondition(
                        id=new_uuid7(),
                        level_id=lvl_id,
                        metric="consumption",
                        aggregation="cumulative",
                        amount_threshold=consume_threshold,
                        count_threshold=None,
                        is_active=_to_int(row.get("status"), 1) == 1,
                        effective_at=datetime.now(UTC),
                        revision=1,
                    )
                )
            stats["m1_member_levels_created"] += 1
        await session.flush()
        if pending_conditions:
            session.add_all(pending_conditions)
            await session.flush()

        # 积分规则
        used_rule_codes = {c for c in (await session.scalars(select(PointsRule.code))).all()}
        for row in data["pin_points_rule"]:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_points_rule", lid, "points_rule") in mappings:
                continue
            raw_model = (row.get("model") or f"rule_{lid}").strip().lower()
            code = re.sub(r"[^a-z0-9_]+", "_", raw_model).strip("_")
            if not code or not code[0].isalpha() or len(code) < 2:
                code = f"legacy_rule_{lid}"
            code = code[:48]
            if code in used_rule_codes:
                code = f"legacy_{lid}_{code}"[:48]
            used_rule_codes.add(code)
            rid = new_uuid7()
            session.add(
                PointsRule(
                    id=rid,
                    code=code,
                    name=(row.get("name") or code).strip()[:100],
                    direction="debit" if (row.get("mold") or "+").strip() == "-" else "credit",
                    default_points=max(0, _to_int(row.get("points"), 0)),
                    is_active=_to_int(row.get("status"), 1) == 1,
                    description=(row.get("content") or "").strip()[:300],
                    revision=1,
                )
            )
            _record_mapping(
                session, mappings, legacy_table="pin_points_rule", legacy_id=lid, entity_type="points_rule", new_id=rid
            )
            stats["m1_points_rules_created"] += 1

        # 独立单页
        used_page_slugs = {s for s in (await session.scalars(select(ContentPage.slug))).all()}
        for row in data["pin_page"]:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_page", lid, "content_page") in mappings:
                continue
            slug = _slugify(row.get("url") or f"page-{lid}", "page", lid)
            while slug in used_page_slugs:
                slug = f"{slug[:50]}-{lid}"[:64]
            used_page_slugs.add(slug)
            pid = new_uuid7()
            session.add(
                ContentPage(
                    id=pid,
                    slug=slug,
                    category_code="legal" if slug == "term" else "general",
                    title=(row.get("name") or row.get("title") or slug).strip()[:150],
                    content_format="page_html_v1",
                    content_html=row.get("content") or "",
                    version=1,
                    is_active=_to_int(row.get("status"), 1) == 1,
                    sort_order=max(0, _to_int(row.get("sort"), 100)),
                    remark="旧库 pin_page 迁移",
                    revision=1,
                )
            )
            _record_mapping(
                session, mappings, legacy_table="pin_page", legacy_id=lid, entity_type="content_page", new_id=pid
            )
            stats["m1_pages_created"] += 1
        await session.flush()

        # ---------------- M2: 会员账号、档案与积分/钱包账户（先插 users 并 flush，再插子表） ----------------
        used_usernames = {u.lower() for u in (await session.scalars(select(User.username))).all()}
        used_phones = {p for p in (await session.scalars(select(User.phone_e164))).all() if p}
        used_inv_codes = {c for c in (await session.scalars(select(MemberProfile.invitation_code))).all()}
        now = datetime.now(UTC)
        m2_users: list[User] = []
        m2_profiles: list[MemberProfile] = []
        m2_points_accounts: list[PointsAccount] = []
        m2_wallets: list[WalletAccount] = []
        for row in data["pin_user"]:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_user", lid, "user") in mappings:
                continue
            raw_uname = (row.get("username") or f"u{lid}").strip().lower()
            uname = re.sub(r"[^a-z0-9_.-]+", "_", raw_uname)[:50] or f"legacy_u{lid}"
            if uname.lower() in used_usernames:
                uname = f"{uname[:36]}_l{lid}"[:50]
            used_usernames.add(uname.lower())

            norm_phone = _normalize_phone(row.get("mobile"))
            if norm_phone and norm_phone in used_phones:
                norm_phone = None
                stats["m2_duplicate_phone_cleared"] += 1
            if norm_phone:
                used_phones.add(norm_phone)

            uid = new_uuid7()
            created_dt = _to_utc(row.get("create_time"))
            m2_users.append(
                User(
                    id=uid,
                    username=uname,
                    display_name=((row.get("nickname") or row.get("realname") or uname).strip()[:100]),
                    # 安全红线：严禁迁移旧站明文密码或弱哈希，老会员通过短信找回重设 Argon2id 密码。
                    password_hash=None,
                    phone_e164=norm_phone,
                    phone_verified_at=created_dt if norm_phone else None,
                    phone_verification_source="tencent_sms" if norm_phone else None,
                    is_active=_to_int(row.get("status"), 1) == 1,
                    credential_version=1,
                    created_at=created_dt,
                    updated_at=now,
                )
            )
            _record_mapping(session, mappings, legacy_table="pin_user", legacy_id=lid, entity_type="user", new_id=uid)

            inv_code = f"L{lid}"[:16]
            while inv_code in used_inv_codes:
                inv_code = hashlib.sha256(f"inv:{lid}:{uid}".encode()).hexdigest()[:12].upper()
            used_inv_codes.add(inv_code)

            rank_lid = str(row.get("rank_id") or "").strip()
            level_id = mappings.get(("pin_user_rank", rank_lid, "member_level")) if rank_lid else None
            m2_profiles.append(
                MemberProfile(
                    id=new_uuid7(),
                    user_id=uid,
                    invitation_code=inv_code,
                    level_id=level_id,
                    level_changed_at=created_dt,
                    revision=1,
                )
            )
            legacy_pts = max(0, _to_int(row.get("points"), 0))
            m2_points_accounts.append(
                PointsAccount(
                    id=new_uuid7(),
                    user_id=uid,
                    available_points=legacy_pts,
                    frozen_points=0,
                    debt_points=0,
                    revision=1,
                )
            )
            for wtype in ("commission", "consumption"):
                m2_wallets.append(
                    WalletAccount(
                        id=new_uuid7(),
                        user_id=uid,
                        wallet_type=wtype,
                        available_amount=Decimal("0.00"),
                        frozen_amount=Decimal("0.00"),
                        debt_amount=Decimal("0.00"),
                        revision=1,
                    )
                )
            stats["m2_users_created"] += 1
        if m2_users:
            session.add_all(m2_users)
            await session.flush()
            session.add_all(m2_profiles)
            session.add_all(m2_points_accounts)
            session.add_all(m2_wallets)
            await session.flush()

        # ---------------- M2.5: 会员收货地址同步（从 pin_user.address 绑定至对应 users.id） ----------------
        all_users_by_id = {u.id: u for u in (await session.scalars(select(User))).all()}
        existing_addresses_by_id = {a.id: a for a in (await session.scalars(select(UserAddress))).all()}
        users_with_default_addr = {a.user_id for a in existing_addresses_by_id.values() if a.is_default}
        existing_addr_mapping_rows = {
            (r.legacy_table, r.legacy_id, r.entity_type): r
            for r in (
                await session.scalars(
                    select(LegacyIdMapping).where(
                        LegacyIdMapping.legacy_table == "pin_user",
                        LegacyIdMapping.entity_type == "user_address",
                    )
                )
            ).all()
        }
        m2_new_addresses: list[UserAddress] = []
        for row in data["pin_user"]:
            lid = str(row.get("id") or "").strip()
            raw_addr = (row.get("address") or "").strip()
            if not lid or not raw_addr:
                continue
            target_uid = mappings.get(("pin_user", lid, "user"))
            if target_uid is None or target_uid not in all_users_by_id:
                stats["m2_addresses_orphan_user_skipped"] += 1
                continue
            user_obj = all_users_by_id[target_uid]
            mobile = user_obj.phone_e164 or _normalize_phone(row.get("mobile"))
            if not mobile:
                stats["m2_addresses_missing_phone_skipped"] += 1
                continue
            receiver_name = row.get("realname") or row.get("nickname") or user_obj.display_name or user_obj.username
            receiver_name = receiver_name.strip()[:100] or user_obj.username[:100]
            street_address = raw_addr[:300]
            p_code, p_name, c_code, c_name, d_code, d_name, is_exact = _resolve_legacy_address_region(street_address)
            if is_exact:
                stats["m2_addresses_exact_district"] += 1
            else:
                stats["m2_addresses_fallback_district"] += 1

            mapping_key = ("pin_user", lid, "user_address")
            mapped_addr_id = mappings.get(mapping_key)
            existing_addr = existing_addresses_by_id.get(mapped_addr_id) if mapped_addr_id else None
            if existing_addr is not None and existing_addr.user_id == target_uid:
                changed = (
                    existing_addr.receiver_name != receiver_name
                    or existing_addr.mobile != mobile
                    or existing_addr.province_code != p_code
                    or existing_addr.city_code != c_code
                    or existing_addr.district_code != d_code
                    or existing_addr.province != p_name
                    or existing_addr.city != c_name
                    or existing_addr.district != d_name
                    or existing_addr.street_address != street_address
                )
                if changed:
                    existing_addr.receiver_name = receiver_name
                    existing_addr.mobile = mobile
                    existing_addr.province_code = p_code
                    existing_addr.city_code = c_code
                    existing_addr.district_code = d_code
                    existing_addr.province = p_name
                    existing_addr.city = c_name
                    existing_addr.district = d_name
                    existing_addr.street_address = street_address
                    existing_addr.revision += 1
                    existing_addr.updated_at = now
                    stats["m2_addresses_updated"] += 1
                else:
                    stats["m2_addresses_unchanged"] += 1
                continue

            should_be_default = target_uid not in users_with_default_addr
            if should_be_default:
                users_with_default_addr.add(target_uid)
            addr_id = new_uuid7()
            created_dt = _to_utc(row.get("create_time"))
            addr_obj = UserAddress(
                id=addr_id,
                user_id=target_uid,
                receiver_name=receiver_name,
                mobile=mobile,
                province_code=p_code,
                city_code=c_code,
                district_code=d_code,
                province=p_name,
                city=c_name,
                district=d_name,
                street_address=street_address,
                is_default=should_be_default,
                revision=1,
                created_at=created_dt,
                updated_at=now,
            )
            m2_new_addresses.append(addr_obj)
            existing_addresses_by_id[addr_id] = addr_obj
            if mapping_key in existing_addr_mapping_rows:
                existing_addr_mapping_rows[mapping_key].new_id = addr_id
                mappings[mapping_key] = addr_id
            else:
                _record_mapping(
                    session,
                    mappings,
                    legacy_table="pin_user",
                    legacy_id=lid,
                    entity_type="user_address",
                    new_id=addr_id,
                )
            stats["m2_addresses_created"] += 1
        if m2_new_addresses:
            session.add_all(m2_new_addresses)
            await session.flush()

        # ---------------- M3: 商品、默认 SKU、库存四态与扩展分类（分批批量写入） ----------------
        default_cat_id = next(iter(cat_id for (_, _, et), cat_id in mappings.items() if et == "category"), None)
        if default_cat_id is None:
            default_cat_id = await session.scalar(select(Category.id).limit(1))
        if default_cat_id is None:
            default_cat_id = new_uuid7()
            session.add(
                Category(
                    id=default_cat_id,
                    name="历史默认分类",
                    slug="legacy-default",
                    parent_id=None,
                    description="",
                    sort_order=999,
                    points_earn_ratio=Decimal("0.00"),
                    is_active=True,
                    revision=1,
                )
            )
            await session.flush()

        used_sku_codes = {c for c in (await session.scalars(select(ProductSku.code))).all()}
        batch_products: list[Product] = []
        batch_skus: list[ProductSku] = []
        batch_invs: list[InventoryAccount] = []
        for row in data["pin_goods"]:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_goods", lid, "product") in mappings:
                continue
            cat_lid = str(row.get("cat_id") or "").strip()
            cat_id = mappings.get(("pin_category", cat_lid, "category")) or default_cat_id
            sn = (row.get("sn") or f"LG-{lid}").strip()[:64]
            sku_code = sn
            if sku_code in used_sku_codes:
                sku_code = f"{sn[:48]}-L{lid}"[:100]
            used_sku_codes.add(sku_code)

            is_deleted = _to_int(row.get("is_delete"), 0) == 1
            is_lower = _to_int(row.get("lower"), 0) == 1
            is_sold = _to_int(row.get("sale"), 0) > 0
            is_on_sale = _to_int(row.get("status"), 1) == 1 and _to_int(row.get("is_on_sale"), 1) == 1
            sealed = is_deleted or is_lower
            status_str = "on_sale" if (is_on_sale and not sealed and not is_sold) else "off_sale"
            stock_available = 1 if (not is_sold and not is_deleted and _to_int(row.get("number"), 1) > 0) else 0

            price = max(Decimal("0.00"), _to_decimal(row.get("shop_price"), "0.00"))
            market = max(Decimal("0.00"), _to_decimal(row.get("market_price"), "0.00"))
            if market <= Decimal("0.00") and price > Decimal("0.00"):
                market = (price * Decimal("1.2")).quantize(Decimal("0.01"))

            pid = new_uuid7()
            sid = new_uuid7()
            created_dt = _to_utc(row.get("create_time"))
            batch_products.append(
                Product(
                    id=pid,
                    sn=sn,
                    name=(row.get("name") or sn).strip()[:200],
                    description=row.get("content") or "",
                    description_version=0,
                    product_type="physical",
                    sale_mode="direct_meetup",
                    category_id=cat_id,
                    purchase_limit_quantity=0,
                    status=status_str,
                    is_batch_sealed=sealed,
                    batch_code="legacy",
                    is_sold_out=is_sold,
                    is_home_recommended=_to_int(row.get("is_recommend"), 0) == 1,
                    home_recommend_sort=None,
                    revision=1,
                    created_at=created_dt,
                    updated_at=now,
                )
            )
            batch_skus.append(
                ProductSku(
                    id=sid,
                    product_id=pid,
                    code=sku_code,
                    sku_no=0,
                    specification_key="",
                    specifications={},
                    price=price,
                    cost_price=None,
                    market_price=market,
                    wholesale_prices=[],
                    weight_grams=None,
                    is_active=not is_deleted,
                )
            )
            batch_invs.append(
                InventoryAccount(
                    id=new_uuid7(),
                    sku_id=sid,
                    available=stock_available,
                    reserved=0,
                    revision=1,
                )
            )
            _record_mapping(
                session, mappings, legacy_table="pin_goods", legacy_id=lid, entity_type="product", new_id=pid
            )
            _record_mapping(session, mappings, legacy_table="pin_goods", legacy_id=lid, entity_type="sku", new_id=sid)
            stats["m3_products_created"] += 1
            if len(batch_products) >= 4000:
                session.add_all(batch_products)
                await session.flush()
                session.add_all(batch_skus)
                await session.flush()
                session.add_all(batch_invs)
                await session.flush()
                batch_products.clear()
                batch_skus.clear()
                batch_invs.clear()
        if batch_products:
            session.add_all(batch_products)
            await session.flush()
            session.add_all(batch_skus)
            await session.flush()
            session.add_all(batch_invs)
            await session.flush()

        # 商品扩展分类（先加载已有映射确保重跑幂等）
        seen_extra_cats: set[tuple[UUID, UUID]] = {
            (row.product_id, row.category_id) for row in (await session.scalars(select(ProductExtraCategory))).all()
        }
        for row in data["pin_goods_cat"]:
            g_lid = str(row.get("goods_id") or "").strip()
            c_lid = str(row.get("cat_id") or "").strip()
            pid = mappings.get(("pin_goods", g_lid, "product"))
            cid = mappings.get(("pin_category", c_lid, "category"))
            if pid and cid and (pid, cid) not in seen_extra_cats:
                seen_extra_cats.add((pid, cid))
                session.add(ProductExtraCategory(product_id=pid, category_id=cid))
                stats["m3_extra_categories_created"] += 1

        # ---------------- M4: 直购订单分类迁入与非直购订单只读隔离 ----------------
        order_goods_by_order: dict[str, list[dict[str, str | None]]] = {}
        for og in data["pin_order_goods"]:
            oid_str = str(og.get("order_id") or "").strip()
            if oid_str:
                order_goods_by_order.setdefault(oid_str, []).append(og)

        existing_order_nos = {o for o in (await session.scalars(select(Order.order_no))).all() if o}
        existing_archived_ids = {a for a in (await session.scalars(select(LegacyOrderArchive.legacy_order_id))).all()}

        batch_orders: list[Order] = []
        batch_order_items: list[OrderItem] = []
        batch_order_events: list[OrderEvent] = []

        for row in data["pin_order"]:
            lid = str(row.get("id") or "").strip()
            if not lid:
                continue
            if ("pin_order", lid, "order") in mappings or lid in existing_archived_ids:
                continue

            o_type = (row.get("order_type") or "").strip().lower()
            p_type = (row.get("pay_type") or "").strip().lower()
            l_status = (row.get("status") or "").strip()
            uid_lid = str(row.get("uid") or "").strip()
            user_uuid = mappings.get(("pin_user", uid_lid, "user"))

            isolation_reason: str | None = None
            if o_type != "goods" or p_type != "face":
                isolation_reason = f"非直购当面订单（order_type={o_type or '空'}, pay_type={p_type or '空'}）"
            elif l_status not in {"1", "2", "3"}:
                isolation_reason = f"旧状态「{l_status or '空'}」不属于明确直购三态（1/2/3）"
            elif user_uuid is None:
                isolation_reason = f"关联旧会员 uid={uid_lid} 不存在，无法建立外键"

            if isolation_reason is not None:
                session.add(
                    LegacyOrderArchive(
                        id=new_uuid7(),
                        legacy_order_id=lid,
                        legacy_sn=(row.get("sn") or "")[:80],
                        legacy_uid=uid_lid[:64],
                        order_type=o_type[:32],
                        legacy_status=l_status[:32],
                        pay_type=p_type[:32],
                        price_total=_to_decimal(row.get("price_total"), "0.00"),
                        price_integral=max(0, _to_int(row.get("price_integral"), 0)),
                        price_rank=_to_decimal(row.get("price_rank"), "0.00"),
                        isolation_reason=isolation_reason[:200],
                        summary_json={
                            "create_time": _to_int(row.get("create_time"), 0),
                            "goods_id": _to_int(row.get("goods_id"), 0),
                        },
                    )
                )
                existing_archived_ids.add(lid)
                stats["m4_orders_isolated"] += 1
                continue

            assert user_uuid is not None
            status_map = {"1": "pending_meetup", "2": "completed", "3": "cancelled"}
            new_status = status_map[l_status]
            order_no = (row.get("sn") or f"LGORD{lid}").strip()[:40]
            if order_no in existing_order_nos:
                order_no = f"{order_no[:28]}-L{lid}"[:40]
            existing_order_nos.add(order_no)

            total_amount = max(Decimal("0.00"), _to_decimal(row.get("price_total"), "0.00"))
            points_used = max(0, _to_int(row.get("price_integral"), 0))
            points_discount = Decimal(points_used).quantize(Decimal("0.01"))
            rank_discount = max(Decimal("0.00"), _to_decimal(row.get("price_rank"), "0.00"))
            freight = Decimal("0.00")
            # 严格满足数据库约束：total_amount = items_amount - points_discount_amount + freight_amount
            items_amount = total_amount + points_discount
            original_amount = items_amount + rank_discount

            created_dt = _to_utc(row.get("create_time"))
            completed_dt = (
                (_to_utc(row.get("ok_time")) if _to_int(row.get("ok_time"), 0) > 0 else created_dt)
                if new_status == "completed"
                else None
            )
            cancelled_dt = created_dt if new_status == "cancelled" else None
            cancel_reason = "旧站历史取消单迁入" if new_status == "cancelled" else None

            oid = new_uuid7()
            req_id = new_uuid7()
            req_hash = hashlib.sha256(f"legacy-order:{lid}".encode()).hexdigest()
            batch_orders.append(
                Order(
                    id=oid,
                    user_id=user_uuid,
                    request_id=req_id,
                    request_hash=req_hash,
                    quote_fingerprint=req_hash,
                    order_no=order_no,
                    order_mode="direct_meetup",
                    product_type="physical",
                    status=new_status,
                    currency="HKD",
                    original_amount=original_amount,
                    rank_discount_amount=rank_discount,
                    points_used=points_used,
                    points_discount_amount=points_discount,
                    items_amount=items_amount,
                    freight_amount=freight,
                    total_amount=total_amount,
                    address_snapshot=None,
                    shipping_snapshot={"mode": "direct_meetup", "legacy_import": True},
                    buyer_level_id=None,
                    buyer_level_snapshot={"legacy_import": True},
                    commission_policy_id=None,
                    commission_result_snapshot=None,
                    pricing_version="legacy-v1",
                    expires_at=created_dt + timedelta(days=3650),
                    paid_at=None,
                    accepted_payment_attempt_id=None,
                    settlement_kind=None,
                    zero_confirmation_id=None,
                    acceptance_status="pending",
                    cancelled_at=cancelled_dt,
                    cancel_reason=cancel_reason,
                    completed_at=completed_dt,
                    admin_remark=(row.get("remarks") or "").strip()[:500],
                    revision=1,
                    created_at=created_dt,
                    updated_at=now,
                )
            )

            og_list = order_goods_by_order.get(lid, [])
            seen_sku_in_order: set[UUID] = set()
            for og in og_list:
                g_lid = str(og.get("goods_id") or "").strip()
                pid = mappings.get(("pin_goods", g_lid, "product"))
                sid = mappings.get(("pin_goods", g_lid, "sku"))
                if not pid or not sid or sid in seen_sku_in_order:
                    continue
                seen_sku_in_order.add(sid)
                qty = max(1, min(999, _to_int(og.get("goods_number"), 1)))
                unit_p = max(Decimal("0.00"), _to_decimal(og.get("goods_price"), "0.00"))
                batch_order_items.append(
                    OrderItem(
                        id=new_uuid7(),
                        order_id=oid,
                        product_id=pid,
                        sku_id=sid,
                        product_name=(og.get("goods_name") or row.get("name") or "历史直购商品").strip()[:200],
                        goods_sn=(og.get("goods_sn") or "")[:64] or None,
                        goods_image_url=None,
                        sku_code=(og.get("goods_sn") or f"LG-{g_lid}")[:100],
                        specifications={},
                        unit_price=unit_p,
                        quantity=qty,
                        line_amount=(unit_p * qty).quantize(Decimal("0.01")),
                        points_earn_ratio_snapshot=Decimal("0.0000"),
                        price_snapshot={"legacy_import": True, "unit_price": str(unit_p)},
                        commission_snapshot={"legacy_import": True},
                        category_snapshot={"legacy_import": True},
                        brand_snapshot=None,
                        weight_grams=None,
                        product_revision=1,
                    )
                )

            batch_order_events.append(
                OrderEvent(
                    id=new_uuid7(),
                    order_id=oid,
                    revision=1,
                    from_status=None,
                    to_status=new_status,
                    event_type="legacy_migrated",
                    actor_type="system",
                    actor_id=None,
                    operation_source="system",
                    reason=f"从旧库 pin_order#{lid} 迁入",
                    created_at=created_dt,
                    updated_at=created_dt,
                )
            )
            _record_mapping(session, mappings, legacy_table="pin_order", legacy_id=lid, entity_type="order", new_id=oid)
            stats["m4_direct_orders_created"] += 1
            if len(batch_orders) >= 3000:
                session.add_all(batch_orders)
                await session.flush()
                session.add_all(batch_order_items)
                session.add_all(batch_order_events)
                await session.flush()
                batch_orders.clear()
                batch_order_items.clear()
                batch_order_events.clear()
        if batch_orders:
            session.add_all(batch_orders)
            await session.flush()
            session.add_all(batch_order_items)
            session.add_all(batch_order_events)
            await session.flush()

        # ---------------- M5: 积分流水迁入与余额平账 ----------------
        accounts_by_user = {acc.user_id: acc for acc in (await session.scalars(select(PointsAccount))).all()}
        existing_ledger_keys = {k for k in (await session.scalars(select(PointsLedger.idempotency_key))).all()}
        for row in data["pin_points"]:
            lid = str(row.get("id") or "").strip()
            if not lid:
                continue
            idem = f"legacy_pin_points:{lid}"
            if idem in existing_ledger_keys:
                continue
            uid_lid = str(row.get("user_id") or "").strip()
            user_uuid = mappings.get(("pin_user", uid_lid, "user"))
            if user_uuid is None or user_uuid not in accounts_by_user:
                stats["m5_points_orphan_skipped"] += 1
                continue
            pts_abs = abs(_to_int(row.get("points"), 0))
            if pts_abs == 0:
                continue
            is_minus = (row.get("mold") or "+").strip() == "-"
            delta = -pts_abs if is_minus else pts_abs
            acc = accounts_by_user[user_uuid]
            created_dt = _to_utc(row.get("create_time"))
            session.add(
                PointsLedger(
                    id=new_uuid7(),
                    account_id=acc.id,
                    entry_type="spend" if is_minus else "grant",
                    available_delta=delta,
                    frozen_delta=0,
                    debt_delta=0,
                    source_type="manual",
                    source_id=user_uuid,
                    rule_code=(row.get("model") or "legacy_points").strip().lower()[:48] or "legacy_points",
                    balance_after=max(0, _to_int(row.get("total"), 0)),
                    idempotency_key=idem,
                    note=(row.get("content") or "旧站积分流水迁入").strip()[:200],
                    created_at=created_dt,
                    updated_at=created_dt,
                )
            )
            existing_ledger_keys.add(idem)
            stats["m5_points_ledgers_created"] += 1
        await session.flush()

        # 为流水之和与会员当前结余不一致的账户补写期初差额平账流水，确保 100% 平账
        ledger_sums = {
            acc_id: int(total_delta or 0)
            for acc_id, total_delta in (
                await session.execute(
                    select(PointsLedger.account_id, func.coalesce(func.sum(PointsLedger.available_delta), 0)).group_by(
                        PointsLedger.account_id
                    )
                )
            ).all()
        }
        for acc in accounts_by_user.values():
            diff = int(acc.available_points) - ledger_sums.get(acc.id, 0)
            idem = f"legacy_opening_balance:{acc.user_id}"
            if diff != 0 and idem not in existing_ledger_keys:
                session.add(
                    PointsLedger(
                        id=new_uuid7(),
                        account_id=acc.id,
                        entry_type="grant" if diff > 0 else "reverse",
                        available_delta=diff,
                        frozen_delta=0,
                        debt_delta=0,
                        source_type="manual",
                        source_id=acc.user_id,
                        rule_code="legacy_opening",
                        balance_after=int(acc.available_points),
                        idempotency_key=idem,
                        note="旧库历史积分余额与历史流水差额期初平账",
                    )
                )
                existing_ledger_keys.add(idem)
                stats["m5_opening_reconcile_entries"] += 1

        # ---------------- M6: 公开反馈迁入 ----------------
        users_by_name = {u.username.lower(): u.id for u in (await session.scalars(select(User))).all()}
        fallback_user_id = next(iter(users_by_name.values()), None)
        for row in data["pin_feedback"]:
            lid = str(row.get("id") or "").strip()
            if not lid or ("pin_feedback", lid, "feedback") in mappings:
                continue
            content = (row.get("content") or "").strip()
            if not content:
                continue
            author = (row.get("name") or row.get("contact") or "历史会员").strip()[:100]
            uid = users_by_name.get(author.lower()) or fallback_user_id
            if uid is None:
                continue
            reply_text = (row.get("reply") or "").strip() or None
            created_dt = _to_utc(row.get("create_time"))
            replied_dt = (
                _to_utc(row.get("reply_time")) if (reply_text and _to_int(row.get("reply_time"), 0) > 0) else None
            )
            fid = new_uuid7()
            session.add(
                CustomerFeedback(
                    id=fid,
                    user_id=uid,
                    author_name_snapshot=author,
                    content=content,
                    image_asset_ids=[],
                    is_visible=_to_int(row.get("status"), 0) == 1,
                    admin_reply=reply_text,
                    replied_at=replied_dt,
                    revision=1,
                    created_at=created_dt,
                    updated_at=now,
                )
            )
            _record_mapping(
                session, mappings, legacy_table="pin_feedback", legacy_id=lid, entity_type="feedback", new_id=fid
            )
            stats["m6_feedbacks_created"] += 1
        await session.flush()

        # ---------------- M7: 旧媒体相对路径登记到 legacy_media_references（assets 零伪造） ----------------
        for row in data["pin_goods"]:
            lid = str(row.get("id") or "").strip()
            pid = mappings.get(("pin_goods", lid, "product"))
            if not pid:
                continue
            for field, scene, hint in (
                ("original_img", "product", "apps/backend/uploads/product/legacy/"),
                ("goods_img", "product", "apps/backend/uploads/product/legacy/"),
                ("goods_thumb", "product", "apps/backend/uploads/product/legacy/"),
                ("files", "product_video", "apps/backend/uploads/product_video/legacy/"),
                ("files_url", "product_video", "apps/backend/uploads/product_video/legacy/"),
            ):
                if await _add_media_ref_if_missing(
                    session,
                    existing_media,
                    entity_type="product",
                    entity_id=pid,
                    legacy_table="pin_goods",
                    legacy_id=lid,
                    field_name=field,
                    raw_path=row.get(field),
                    target_scene=scene,
                    target_dir_hint=hint,
                ):
                    stats["m7_media_refs_created"] += 1

        for row in data["pin_goods_gallery"]:
            g_lid = str(row.get("goods_id") or "").strip()
            lid = str(row.get("id") or "").strip()
            pid = mappings.get(("pin_goods", g_lid, "product"))
            if pid and await _add_media_ref_if_missing(
                session,
                existing_media,
                entity_type="product_gallery",
                entity_id=pid,
                legacy_table="pin_goods_gallery",
                legacy_id=lid,
                field_name="img_url",
                raw_path=row.get("img_url"),
                target_scene="product",
                target_dir_hint="apps/backend/uploads/product/legacy/",
            ):
                stats["m7_media_refs_created"] += 1

        for row in data["pin_category"]:
            lid = str(row.get("id") or "").strip()
            cid = mappings.get(("pin_category", lid, "category"))
            if cid and await _add_media_ref_if_missing(
                session,
                existing_media,
                entity_type="category",
                entity_id=cid,
                legacy_table="pin_category",
                legacy_id=lid,
                field_name="logo",
                raw_path=row.get("logo"),
                target_scene="product",
                target_dir_hint="apps/backend/uploads/product/legacy/categories/",
            ):
                stats["m7_media_refs_created"] += 1

        for row in data["pin_feedback"]:
            lid = str(row.get("id") or "").strip()
            fid = mappings.get(("pin_feedback", lid, "feedback"))
            if fid and await _add_media_ref_if_missing(
                session,
                existing_media,
                entity_type="feedback",
                entity_id=fid,
                legacy_table="pin_feedback",
                legacy_id=lid,
                field_name="pic",
                raw_path=row.get("pic"),
                target_scene="feedback",
                target_dir_hint="apps/backend/uploads/feedback/legacy/",
            ):
                stats["m7_media_refs_created"] += 1

        for row in data["pin_user"]:
            lid = str(row.get("id") or "").strip()
            uid = mappings.get(("pin_user", lid, "user"))
            if uid and await _add_media_ref_if_missing(
                session,
                existing_media,
                entity_type="user_avatar",
                entity_id=uid,
                legacy_table="pin_user",
                legacy_id=lid,
                field_name="head",
                raw_path=row.get("head"),
                target_scene="avatar",
                target_dir_hint="apps/backend/uploads/avatar/legacy/",
            ):
                stats["m7_media_refs_created"] += 1

    reconciliation = await run_reconciliation_checks(session)
    return {"mode": "apply", "migration_stats": dict(stats), "reconciliation": reconciliation}


async def run_reconciliation_checks(session: AsyncSession) -> dict[str, Any]:
    """执行 5 项平账核验，返回结构化校验结果。"""
    # 1. 单笔直购订单金额恒等式核验
    bad_amount_orders = int(
        (
            await session.scalar(
                select(func.count(Order.id)).where(
                    Order.order_mode == "direct_meetup",
                    Order.total_amount != (Order.items_amount - Order.points_discount_amount + Order.freight_amount),
                )
            )
        )
        or 0
    )

    # 2. 单件货品待交易占用唯一性核验（采用服务端 COUNT 子查询避免拉取明细）
    dup_reserved_sub = (
        select(OrderItem.product_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.order_mode == "direct_meetup", Order.status == "pending_meetup")
        .group_by(OrderItem.product_id)
        .having(func.count(Order.id) > 1)
        .subquery()
    )
    dup_reserved_products = int((await session.scalar(select(func.count()).select_from(dup_reserved_sub))) or 0)

    # 3. 会员积分账户余额与不可变流水累计和平衡核验
    ledger_sum_sub = (
        select(
            PointsLedger.account_id.label("acc_id"),
            func.coalesce(func.sum(PointsLedger.available_delta), 0).label("delta_sum"),
        )
        .group_by(PointsLedger.account_id)
        .subquery()
    )
    unbalanced_points_accounts = int(
        (
            await session.scalar(
                select(func.count(PointsAccount.id))
                .outerjoin(ledger_sum_sub, ledger_sum_sub.c.acc_id == PointsAccount.id)
                .where(PointsAccount.available_points != func.coalesce(ledger_sum_sub.c.delta_sum, 0))
            )
        )
        or 0
    )

    # 4. 直购订单状态分布与隔离归档总数统计
    status_counts = {
        str(st): int(cnt)
        for st, cnt in (
            await session.execute(
                select(Order.status, func.count(Order.id))
                .where(Order.order_mode == "direct_meetup")
                .group_by(Order.status)
            )
        ).all()
    }
    archived_count = int((await session.scalar(select(func.count(LegacyOrderArchive.id)))) or 0)

    # 5. assets 零伪造核验与 legacy_media_references 统计
    fake_legacy_assets = int(
        (await session.scalar(select(func.count(Asset.id)).where(Asset.storage_driver == "legacy_fake"))) or 0
    )
    media_ref_count = int((await session.scalar(select(func.count(LegacyMediaReference.id)))) or 0)

    # 6. 会员地址绑定与映射完整性核验
    user_addresses_total = int((await session.scalar(select(func.count(UserAddress.id)))) or 0)
    mapped_user_addresses = int(
        (
            await session.scalar(
                select(func.count(LegacyIdMapping.id)).where(
                    LegacyIdMapping.legacy_table == "pin_user",
                    LegacyIdMapping.entity_type == "user_address",
                )
            )
        )
        or 0
    )
    orphan_address_mappings = int(
        (
            await session.scalar(
                select(func.count(LegacyIdMapping.id))
                .outerjoin(UserAddress, UserAddress.id == LegacyIdMapping.new_id)
                .where(
                    LegacyIdMapping.legacy_table == "pin_user",
                    LegacyIdMapping.entity_type == "user_address",
                    UserAddress.id.is_(None),
                )
            )
        )
        or 0
    )

    all_passed = (
        bad_amount_orders == 0
        and dup_reserved_products == 0
        and unbalanced_points_accounts == 0
        and fake_legacy_assets == 0
        and orphan_address_mappings == 0
    )
    return {
        "all_passed": all_passed,
        "check1_order_amount_equation_violations": bad_amount_orders,
        "check2_duplicate_pending_product_occupancies": dup_reserved_products,
        "check3_unbalanced_points_accounts": unbalanced_points_accounts,
        "check4_direct_order_status_counts": status_counts,
        "check4_isolated_non_direct_order_archives": archived_count,
        "check5_fake_assets_violations": fake_legacy_assets,
        "check5_legacy_media_references_recorded": media_ref_count,
        "check6_user_addresses_total": user_addresses_total,
        "check6_mapped_legacy_user_addresses": mapped_user_addresses,
        "check6_orphan_address_mappings": orphan_address_mappings,
    }


def _extract_db_name(database_url: str) -> str:
    parsed = urlparse(database_url.replace("postgresql+asyncpg://", "postgresql://"))
    return parsed.path.lstrip("/")


async def _run_cli(args: argparse.Namespace) -> int:
    sql_path = Path(args.sql_path).resolve()
    if not sql_path.is_file():
        print(f"ERROR: SQL backup file not found: {sql_path}", file=sys.stderr)
        return 2

    if args.verify_only:
        settings = get_settings()
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with session_factory() as session:
                report = await run_reconciliation_checks(session)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["all_passed"] else 1
        finally:
            await engine.dispose()

    parsed = parse_legacy_dump(sql_path)
    if not args.apply:
        report = build_dry_run_report(parsed)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    settings = get_settings()
    actual_db = _extract_db_name(settings.database_url)
    if not args.confirm_database or args.confirm_database != actual_db:
        print(
            f"ERROR: --apply requires --confirm-database matching target database '{actual_db}'",
            file=sys.stderr,
        )
        return 2

    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            result = await apply_migration(session, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["reconciliation"]["all_passed"] else 1
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="CK Coral 旧库 MySQL 导出 7 阶段标准化迁移与平账核验工具")
    parser.add_argument(
        "--sql-path",
        default=str(Path(__file__).resolve().parents[3] / "temp" / "ckcoral.sql"),
        help="MySQL 导出备份文件路径（默认仓库根目录 temp/ckcoral.sql）",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="显式写入 PostgreSQL 目标数据库（省略时默认执行只读 dry-run 预检）",
    )
    parser.add_argument(
        "--confirm-database",
        default="",
        help="与 --apply 配合使用，必须精确匹配 DATABASE_URL 中的目标库名防误写",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="仅连接 PostgreSQL 运行 5 项平账核验",
    )
    raise SystemExit(asyncio.run(_run_cli(parser.parse_args())))


if __name__ == "__main__":
    main()
