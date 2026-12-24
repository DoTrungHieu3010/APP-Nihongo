# -*- coding: utf-8 -*-
"""
Script nạp bộ dữ liệu từ vựng JLPT N5–N1 từ Kaggle
(celineboutinon/jlpt-master-vocabulary-library-n5-n1)
vào bảng public_vocab của ứng dụng (hỗ trợ cả Neon PostgreSQL và SQLite).

Cách chạy:
    python import_jlpt.py
    python import_jlpt.py --levels 5 4
"""

import argparse
import csv
import os
import sys

import kagglehub

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.database import get_connection, init_db, is_postgres, utc_now_iso

DATASET_SLUG = "celineboutinon/jlpt-master-vocabulary-library-n5-n1"
CSV_FILENAME = "JLPT_vocab_master_list.csv"


def load_jlpt_rows(csv_path: str, allowed_levels=None) -> list:
    now = utc_now_iso()
    records = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            level = (row.get("JLPT_level") or "").strip()
            if level not in {"5", "4", "3", "2", "1"}:
                continue
            if allowed_levels and level not in allowed_levels:
                continue

            raw_id = (row.get("id") or "").strip()
            word = (row.get("word") or "").strip()
            kana = (row.get("kana") or "").strip()
            romaji = (row.get("romaji") or "").strip()
            meaning = (row.get("definition") or "").strip()

            if not raw_id or not kana or not meaning:
                continue

            kanji = word if (word and word != kana) else ""
            item_id = f"jlpt_n{level}_{raw_id}"
            topic = f"JLPT N{level}"

            records.append(
                (
                    item_id,
                    kana,
                    kanji,
                    romaji or kana,
                    meaning,
                    topic,
                    "",
                    None,
                    "JLPT Master",
                    1,
                    now,
                )
            )
    return records


def bulk_insert_vocab(records: list, chunk_size: int = 500) -> int:
    init_db()
    conn = get_connection()
    try:
        before_cnt = conn.execute("SELECT COUNT(*) AS c FROM public_vocab").fetchone()["c"]
        if conn.is_postgres:
            cur = conn._conn.cursor()
            sql = (
                "INSERT INTO public_vocab "
                "(id, kana, kanji, romaji, meaning, topic, example, author_id, author_name, is_seed, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (id) DO NOTHING"
            )
            for i in range(0, len(records), chunk_size):
                cur.executemany(sql, records[i : i + chunk_size])
                conn.commit()
        else:
            sql = (
                "INSERT OR IGNORE INTO public_vocab "
                "(id, kana, kanji, romaji, meaning, topic, example, author_id, author_name, is_seed, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            for i in range(0, len(records), chunk_size):
                conn.executemany(sql, records[i : i + chunk_size])
                conn.commit()

        after_cnt = conn.execute("SELECT COUNT(*) AS c FROM public_vocab").fetchone()["c"]
        return after_cnt - before_cnt
    finally:
        conn.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Nạp từ vựng JLPT N5-N1 từ Kaggle vào DB.")
    parser.add_argument(
        "--levels",
        nargs="+",
        choices=["5", "4", "3", "2", "1"],
        help="Chỉ nạp các cấp độ cụ thể (mặc định nạp tất cả N5-N1).",
    )
    args = parser.parse_args()

    print(f"Đang tải dataset {DATASET_SLUG}...")
    dataset_dir = kagglehub.dataset_download(DATASET_SLUG)
    csv_path = os.path.join(dataset_dir, CSV_FILENAME)
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"Không tìm thấy {CSV_FILENAME} trong {dataset_dir}")

    allowed = set(args.levels) if args.levels else None
    records = load_jlpt_rows(csv_path, allowed_levels=allowed)
    target_db = "Neon PostgreSQL" if is_postgres() else "SQLite local"
    print(f"Đã đọc {len(records)} từ vựng JLPT. Đang nạp vào {target_db}...")

    inserted = bulk_insert_vocab(records)
    print(f"Hoàn tất! Đã thêm mới {inserted} từ vựng vào {target_db} (bỏ qua các từ đã tồn tại).")


if __name__ == "__main__":
    main()
