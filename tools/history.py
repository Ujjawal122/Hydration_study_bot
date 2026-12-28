"""Print the local daily sip history without opening the database for writing."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path('~/.local/share/hydrobot/history.sqlite3'))
    args = parser.parse_args()
    database = args.db.expanduser().resolve()
    if not database.is_file():
        parser.error(f'No history at {database}. Start HydroBot first.')
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
        print('Local date   Sips    Water (ml)')
        for day, count, ml in db.execute(
                'SELECT day, count(*), sum(ml) FROM sips GROUP BY day ORDER BY day DESC'):
            print(f'{day} {count:6d} {ml:13.0f}')


if __name__ == '__main__':
    main()
