r"""Draw the entity relationship diagram of the real database as an SVG.

Detailed:
    Reads the tables, columns and foreign keys from information_schema, so the
    picture can never disagree with the database. Output: docs\rbi_erd_v2.svg.

Usage:
    .venv\Scripts\python.exe scripts\draw_erd.py                  (reads rbi_db)
    .venv\Scripts\python.exe scripts\draw_erd.py --database rbi_db_test
"""

import argparse
import sys
from html import escape
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import connect_database  # noqa: E402
from scripts.setup_database import load_dba_settings  # noqa: E402

OUTPUT = PROJECT_ROOT / "docs" / "rbi_erd_v2.svg"
WIDTH, HEADER, ROW = 290, 28, 17
# Table positions (x, y) chosen to keep the foreign key lines short.
POSITIONS = {
    "permissions": (40, 90), "role_permissions": (40, 300), "roles": (390, 190),
    "users": (740, 90), "password_history": (390, 400), "audit_trails": (740, 490),
    "barangay_name": (1090, 90), "streets": (1090, 290), "zone": (1090, 440),
    "sitio": (1090, 590), "households": (1440, 90), "inhabitants": (1440, 450),
    "inhabitant_registrations": (1090, 760),
}
GROUPS = {
    "Access control": ("permissions", "role_permissions", "roles", "users", "password_history"),
    "Audit": ("audit_trails",),
    "Address": ("barangay_name", "streets", "zone", "sitio"),
    "Records": ("households", "inhabitants", "inhabitant_registrations"),
}
COLORS = {"Access control": "#0e7c86", "Audit": "#9a5b00", "Address": "#4a6fa5", "Records": "#16744a"}


def short_type(column_type: str) -> str:
    """Summary: A compact type, for example varchar(100) or enum."""
    kind = column_type.split("(")[0].lower()
    return column_type if kind in {"varchar", "char", "decimal"} else kind.replace("unsigned", "").strip()


def read_schema(database: str):
    """Summary: Tables with their columns, and the foreign keys."""
    dba = load_dba_settings()
    connection = connect_database(dba.user, dba.password, database, dba.host, dba.port)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, COLUMN_KEY, EXTRA, IS_NULLABLE "
                "FROM information_schema.COLUMNS c JOIN information_schema.TABLES t "
                "USING (TABLE_SCHEMA, TABLE_NAME) WHERE TABLE_SCHEMA = %s "
                "AND t.TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME, ORDINAL_POSITION",
                (database,))
            tables: dict[str, list[dict]] = {}
            for row in cursor.fetchall():
                tables.setdefault(row["TABLE_NAME"], []).append(row)
            cursor.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = %s "
                "AND REFERENCED_TABLE_NAME IS NOT NULL", (database,))
            keys = list(cursor.fetchall())
    finally:
        connection.close()
    return tables, keys


def box_height(columns: list) -> int:
    return HEADER + ROW * len(columns) + 8


def draw(tables, keys) -> str:
    foreign = {(k["TABLE_NAME"], k["COLUMN_NAME"]) for k in keys}
    group_of = {name: group for group, names in GROUPS.items() for name in names}
    width = max(x for x, _ in POSITIONS.values()) + WIDTH + 80
    height = max(POSITIONS[n][1] + box_height(c) for n, c in tables.items()) + 80
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'width="{width}" height="{height}" font-family="Segoe UI, Arial, sans-serif">',
           f'<rect width="{width}" height="{height}" fill="#f7fafb"/>',
           '<text x="40" y="30" font-size="18" font-weight="700" fill="#06222e">'
           'RBI System: entity relationship diagram (version 2)</text>',
           '<g transform="translate(40,0)">']

    def row_y(table: str, column: str) -> float:
        names = [c["COLUMN_NAME"] for c in tables[table]]
        return POSITIONS[table][1] + HEADER + ROW * names.index(column) + ROW / 2

    # Relationship lines first, so boxes sit on top. Each line gets its own channel so that
    # lines never run on top of each other; lines to `users` travel along the top edge so
    # they do not pass behind other tables.
    for slot, key in enumerate(keys):
        child, parent = key["TABLE_NAME"], key["REFERENCED_TABLE_NAME"]
        (cx, _), (px, _) = POSITIONS[child], POSITIONS[parent]
        y1 = row_y(child, key["COLUMN_NAME"])
        y2 = row_y(parent, key["REFERENCED_COLUMN_NAME"])
        offset = (slot % 8) * 5
        if parent == "users" and cx > px + WIDTH:
            x1, x2 = cx, px + WIDTH
            channel, lane = cx - 12 - offset, 38 + offset
            entry = px + WIDTH + 12 + offset
            path = (f"M{x1},{y1} L{channel},{y1} L{channel},{lane} L{entry},{lane} "
                    f"L{entry},{y2} L{x2},{y2}")
            child_right, parent_side = False, True
        elif abs(cx - px) < 5:                    # same column: loop out to the left
            x1, x2 = cx, px
            bend = cx - 14 - offset
            path = f"M{x1},{y1} L{bend},{y1} L{bend},{y2} L{x2},{y2}"
            child_right, parent_side = False, False
        else:
            child_right = cx + WIDTH / 2 < px + WIDTH / 2
            x1 = cx + WIDTH if child_right else cx
            x2 = px if child_right else px + WIDTH
            middle = (x1 + x2) / 2 + offset - 15
            path = f"M{x1},{y1} L{middle},{y1} L{middle},{y2} L{x2},{y2}"
            parent_side = child_right
        out.append(f'<path d="{path}" fill="none" stroke="#7a95a1" stroke-width="1.3"/>')
        out.append(f'<text x="{x1 + (6 if child_right else -12)}" y="{y1 - 3}" font-size="10" '
                   f'fill="#52707d">N</text>')
        out.append(f'<text x="{x2 + (-12 if parent_side else 5)}" y="{y2 - 3}" font-size="10" '
                   f'fill="#52707d">1</text>')

    for name, columns in tables.items():
        x, y = POSITIONS[name]
        color = COLORS[group_of[name]]
        h = box_height(columns)
        out.append(f'<rect x="{x}" y="{y}" width="{WIDTH}" height="{h}" rx="6" fill="#ffffff" '
                   f'stroke="{color}" stroke-width="1.5"/>')
        out.append(f'<path d="M{x},{y + 6} a6,6 0 0 1 6,-6 h{WIDTH - 12} a6,6 0 0 1 6,6 v{HEADER - 6} '
                   f'h-{WIDTH} z" fill="{color}"/>')
        out.append(f'<text x="{x + 10}" y="{y + 19}" font-size="13" font-weight="700" '
                   f'fill="#ffffff">{escape(name)}</text>')
        for index, column in enumerate(columns):
            cy = y + HEADER + ROW * index + 13
            marks = []
            if column["COLUMN_KEY"] == "PRI":
                marks.append("PK")
            if (name, column["COLUMN_NAME"]) in foreign:
                marks.append("FK")
            if column["COLUMN_KEY"] == "UNI":
                marks.append("UQ")
            if "GENERATED" in column["EXTRA"].upper():
                marks.append("calc")
            weight = "700" if "PK" in marks else "400"
            null = "" if column["IS_NULLABLE"] == "NO" else "?"
            out.append(f'<text x="{x + 8}" y="{cy}" font-size="10" font-weight="700" '
                       f'fill="{color}">{" ".join(marks)}</text>')
            out.append(f'<text x="{x + 62}" y="{cy}" font-size="11" font-weight="{weight}" '
                       f'fill="#06222e">{escape(column["COLUMN_NAME"])}{null}</text>')
            out.append(f'<text x="{x + WIDTH - 8}" y="{cy}" font-size="10" text-anchor="end" '
                       f'fill="#52707d">{escape(short_type(column["COLUMN_TYPE"]))}</text>')
    legend_y = height - 30
    for position, (group, color) in enumerate(COLORS.items()):
        lx = 40 + position * 190
        out.append(f'<rect x="{lx}" y="{legend_y - 10}" width="14" height="14" rx="3" fill="{color}"/>')
        out.append(f'<text x="{lx + 22}" y="{legend_y + 2}" font-size="12" fill="#06222e">{group}</text>')
    out.append(f'<text x="{40 + 4 * 190}" y="{legend_y + 2}" font-size="11" fill="#52707d">'
               'PK primary key, FK foreign key, UQ unique, calc generated, ? may be empty; '
               '1 to N lines point from the parent (1) to the child (N). Every foreign key is '
               'RESTRICT.</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    """Summary: Draw the diagram.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Draw the ERD of the database.")
    parser.add_argument("--database", default="rbi_db")
    arguments = parser.parse_args()
    tables, keys = read_schema(arguments.database)
    missing = set(tables) - set(POSITIONS)
    if missing:
        print("Add positions for: " + ", ".join(sorted(missing)))
        return 1
    OUTPUT.write_text(draw({n: tables[n] for n in POSITIONS if n in tables}, keys), encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(tables)} tables, {len(keys)} foreign keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
