#!/usr/bin/env python3
r"""
extract_from_dump.py — Extraction chirurgicale des raw_history sains depuis un dump pg_dump.

Usage :
    python extract_from_dump.py <dump_file> <output_csv>

Exemple :
    python extract_from_dump.py dump-postgres-202602082328.sql recovery.csv

Format du dump attendu :
    INSERT INTO public.hands VALUES ('id', 'date', 'game_type', buy_in, profit, 'raw_history', ...);
    (format pg_dump --inserts : une ligne physique par enregistrement)

Colonnes dans le dump (CREATE TABLE public.hands) :
    0 = id           (varchar, quoted)
    1 = date_played  (timestamp, quoted)
    2 = game_type    (varchar, quoted)
    3 = buy_in       (float, non quoted)
    4 = profit       (float, non quoted)
    5 = raw_history  (text, quoted)  ← cible
    6 = is_heads_up  (boolean, non quoted)
    7 = button_seat  (integer, non quoted)
    8 = owner_id     (varchar, quoted)

Encodage SQL des string literals :
    - Valeur entourée de '...'
    - Apostrophe interne encodée '' (double single-quote)
    - Après décodage : '' → '

Filtres appliqués :
    - raw_history NULL                    → skip
    - raw_history commence par '['        → skip (corrompu, liste Python)
    - raw_history ne commence pas par '{' ni '"' → skip
"""

import csv
import sys


INSERT_PREFIX = "INSERT INTO public.hands VALUES ("
INSERT_PREFIX_LEN = len(INSERT_PREFIX)


def extract_sql_string(s, pos):
    r"""
    Extrait et décode un SQL string literal depuis la position pos dans s.
    Suppose que s[pos] == "'".

    Décodage : '' → '  (seul escape présent dans ce format)

    Retourne (valeur_decodee, pos_apres_closing_quote).
    """
    assert s[pos] == "'", f"Attendu \"'\" à pos {pos}, obtenu {s[pos]!r}"
    pos += 1  # sauter le guillemet ouvrant
    chars = []
    while pos < len(s):
        c = s[pos]
        if c == "'":
            if pos + 1 < len(s) and s[pos + 1] == "'":
                # Apostrophe échappée : '' → '
                chars.append("'")
                pos += 2
            else:
                # Fin du string literal
                pos += 1
                break
        else:
            chars.append(c)
            pos += 1
    return "".join(chars), pos


def extract_non_string(s, pos):
    """
    Extrait un champ non-string (float, boolean, NULL) depuis pos.
    Se termine à la prochaine virgule ou ')'.

    Retourne (valeur_str, pos_apres).
    """
    start = pos
    while pos < len(s) and s[pos] not in (',', ')'):
        pos += 1
    return s[start:pos].strip(), pos


def parse_hands_insert(line):
    """
    Parse une ligne INSERT INTO public.hands VALUES (...) et retourne (id, raw_history).

    Retourne None si :
      - La ligne ne commence pas par INSERT_PREFIX
      - Pas assez de champs
      - raw_history est NULL, commence par '[', ou ne commence pas par '{' / '"'
    """
    line = line.rstrip("\n\r")
    if not line.startswith(INSERT_PREFIX):
        return None

    pos = INSERT_PREFIX_LEN  # pointe sur le premier champ après '('
    fields = []
    TARGET_FIELDS = 6  # extraire jusqu'à raw_history (index 5) inclus

    for _ in range(TARGET_FIELDS):
        # Sauter les espaces
        while pos < len(line) and line[pos] == ' ':
            pos += 1

        if pos >= len(line):
            return None

        c = line[pos]

        if c == "'":
            val, pos = extract_sql_string(line, pos)
        else:
            val, pos = extract_non_string(line, pos)

        fields.append(val)

        # Sauter les espaces + virgule séparateur
        while pos < len(line) and line[pos] == ' ':
            pos += 1
        if pos < len(line) and line[pos] == ',':
            pos += 1
        # Si ')' → fin du tuple (ne devrait pas arriver avant 6 champs)

    if len(fields) < 6:
        return None

    hand_id = fields[0]
    raw_history = fields[5]

    # --- Filtres ---
    if not raw_history:
        return None
    if raw_history == "NULL":
        return None
    if raw_history[0] == '[':
        # Corrompu : liste Python str(list)
        return None
    if raw_history[0] not in ('{', '"'):
        # Format inattendu
        return None

    return hand_id, raw_history


def extract_from_dump(dump_path: str, output_csv: str) -> int:
    """
    Lit le dump pg_dump en streaming et extrait (id, raw_history) des lignes saines.

    Retourne le nombre de lignes écrites dans le CSV.
    """
    written = 0

    with open(dump_path, "r", encoding="utf-8", errors="replace") as dump_file, \
         open(output_csv, "w", encoding="utf-8", newline="") as csv_file:

        writer = csv.writer(csv_file, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(["id", "raw_history"])

        for line_num, raw_line in enumerate(dump_file, start=1):
            # Progression toutes les 100 000 lignes
            if line_num % 100_000 == 0:
                print(f"  ... {line_num:,} lignes lues, {written:,} extraites", flush=True)

            # Optimisation : ignorer les lignes qui ne sont pas des INSERT hands
            if not raw_line.startswith("INSERT INTO public.hands"):
                continue

            result = parse_hands_insert(raw_line)
            if result is None:
                continue

            hand_id, raw_history = result
            writer.writerow([hand_id, raw_history])
            written += 1

    return written


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        print("\nUsage : python extract_from_dump.py <dump_file> <output_csv>")
        sys.exit(1)

    dump_path = sys.argv[1]
    output_csv = sys.argv[2]

    print(f"=== extract_from_dump.py ===")
    print(f"Dump source : {dump_path}")
    print(f"CSV cible   : {output_csv}")
    print()

    written = extract_from_dump(dump_path, output_csv)

    print()
    print(f"=== Terminé ===")
    print(f"Lignes écrites dans {output_csv} : {written:,}")
    if written == 0:
        print("[ATTENTION] Aucune ligne écrite. Vérifiez :")
        print("  - Que le dump contient bien des lignes 'INSERT INTO public.hands VALUES'")
        print("  - Que les raw_history commencent bien par '{' ou '\"'")


if __name__ == "__main__":
    main()
