"""상품 정보 저장소. 계정이 든 app.db와 나눠 products.db에 저장합니다.

상품 정보는 공개 저장소에 올리지 않습니다(.gitignore의 *.db).
값마다 어디서 언제 확인했는지 함께 남기므로, 모르는 값은 비어 있고 추측한 값은 없습니다.
"""

import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

DB_PATH = os.environ.get("PRODUCTS_DB_PATH") or Path(__file__).parent.parent / "products.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    goods_no  TEXT PRIMARY KEY,  -- 올리브영 상품 번호
    category  TEXT NOT NULL,
    brand     TEXT NOT NULL,
    name      TEXT NOT NULL,
    detailed  INTEGER NOT NULL DEFAULT 0  -- 상세 조사를 마쳤으면 1
);
CREATE TABLE IF NOT EXISTS product_facts (
    goods_no   TEXT NOT NULL REFERENCES products (goods_no),
    field      TEXT NOT NULL,
    value      TEXT NOT NULL,
    source_url TEXT NOT NULL,
    official   INTEGER NOT NULL,  -- 브랜드 공식 사이트에서 확인했으면 1
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (goods_no, field)
);
CREATE TABLE IF NOT EXISTS price_checks (  -- 찾지 못했어도 남겨, 같은 상품을 질문마다 다시 찾지 않습니다
    goods_no   TEXT PRIMARY KEY REFERENCES products (goods_no),
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

SHOP_FIELDS = ("price", "list_price", "rating", "review_count", "size")
MEN_NAME = re.compile(r"남성|남자|옴므|포\s?맨|맨즈|(?<!\w)맨(?!\w)|\b(?:homme|men)\b", re.IGNORECASE)
DETAIL_FIELDS = ("skin_type", "features", "ingredients", "how_to_use")


@dataclass(frozen=True)
class Fact:
    value: str
    source_url: str
    official: bool = False
    checked_at: str = ""


@dataclass(frozen=True)
class Product:
    goods_no: str
    category: str
    brand: str
    name: str
    facts: dict[str, Fact] = field(default_factory=dict)

    @property
    def url(self) -> str:
        return f"https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={self.goods_no}"

    @property
    def for_men(self) -> bool:
        """이름이나 판매 설명에 남성용이라고 적혀 있는지. '남성·여성 모두'처럼 함께 적힌 설명은 세지 않습니다."""
        if MEN_NAME.search(f"{self.brand} {self.name}"):
            return True
        described = " ".join(self.facts[n].value for n in ("features", "skin_type") if n in self.facts)
        return bool(re.search("남성|남자", described)) and not re.search("여성|여자|남녀", described)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(DB_PATH, timeout=30)
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def save_product(product: Product) -> None:
    with connect() as db:
        db.execute(
            "INSERT OR IGNORE INTO products (goods_no, category, brand, name) VALUES (?, ?, ?, ?)",
            (product.goods_no, product.category, product.brand, product.name),
        )
    save_facts(product.goods_no, product.facts)


def save_facts(goods_no: str, facts: dict[str, Fact], detailed: bool = False) -> None:
    """이미 있는 항목은 새 값과 새 확인 날짜로 바꿉니다."""
    with connect() as db:
        db.executemany(
            "INSERT OR REPLACE INTO product_facts (goods_no, field, value, source_url, official) "
            "VALUES (?, ?, ?, ?, ?)",
            [(goods_no, k, f.value, f.source_url, f.official) for k, f in facts.items()],
        )
        if detailed:
            db.execute("UPDATE products SET detailed = 1 WHERE goods_no = ?", (goods_no,))


def load_products(only_undetailed: bool = False) -> list[Product]:
    with connect() as db:
        facts: dict[str, dict[str, Fact]] = {}
        for goods_no, name, value, url, official, checked_at in db.execute(
            "SELECT goods_no, field, value, source_url, official, checked_at FROM product_facts"
        ):
            facts.setdefault(goods_no, {})[name] = Fact(value, url, bool(official), checked_at)
        rows = db.execute(
            "SELECT goods_no, category, brand, name FROM products WHERE detailed <= ? ORDER BY rowid",
            (0 if only_undetailed else 1,),
        ).fetchall()
    return [Product(*row, facts=facts.get(row[0], {})) for row in rows]


def save_price_check(goods_no: str) -> None:
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO price_checks (goods_no) VALUES (?)", (goods_no,))


def needs_price_check(product: Product) -> bool:
    """가격을 확인한 지 7일이 넘었는지. 하루 안에 찾아봤다면, 못 찾았더라도 다시 찾지 않습니다."""
    known = product.facts["price"].checked_at if "price" in product.facts else ""
    with connect() as db:
        (recent,) = db.execute(
            "SELECT ? > datetime('now', '-7 days') OR EXISTS (SELECT 1 FROM price_checks"
            " WHERE goods_no = ? AND checked_at > datetime('now', '-1 day'))",
            (known, product.goods_no),
        ).fetchone()
    return not recent
