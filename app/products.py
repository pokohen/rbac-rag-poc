"""상품 정보 저장소. 계정이 든 app.db와 나눠 products.db에 저장합니다.

상품 정보는 공개 저장소에 올리지 않습니다(.gitignore의 *.db).
값마다 어디서 언제 확인했는지 함께 남기므로, 모르는 값은 비어 있고 추측한 값은 없습니다.
"""

import os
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
"""

SHOP_FIELDS = ("price", "list_price", "rating", "review_count", "size")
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
