"""3.0 storage/artifact regressions; synthetic data only."""
from genshin_archive.backup import archive_counts, create_backup, reset_archive, restore_backup
from genshin_archive.db import Database

UID = '800000001'


def test_inventory_persists_replaces_and_backup_resets(tmp_path):
    db = Database(tmp_path / 'archive.db')
    with db.connect() as conn:
        conn.execute('INSERT INTO profiles(uid,nickname,created_at) VALUES (?,?,?)', (UID, 'Lumine', '2026-01-01'))
    assert db.inventory(UID) == {}
    assert db.inventory_info(UID) == {'count': 0, 'uploaded_at': None}
    db.replace_inventory(UID, {'SlimeCondensate': 258, 'UnknownFutureItem': 3}, '2026-01-02')
    assert db.inventory(UID) == {'SlimeCondensate': 258, 'UnknownFutureItem': 3}
    assert db.inventory_info(UID) == {'count': 2, 'uploaded_at': '2026-01-02'}
    backup = create_backup(db)
    db.replace_inventory(UID, {}, '2026-01-03')
    assert db.inventory_info(UID) == {'count': 0, 'uploaded_at': '2026-01-03'}
    restore_backup(db, backup)
    assert db.inventory(UID)['UnknownFutureItem'] == 3
    assert archive_counts(db)['inventory'] == 2
    reset_archive(db)
    assert db.inventory(UID) == {}
    assert db.inventory_info(UID) == {'count': 0, 'uploaded_at': None}

def test_good_v3_preserves_hidden_and_roll_metadata():
    from types import SimpleNamespace

    from genshin_archive.good import export_good, parse_good_artifacts
    meta = SimpleNamespace(
        set_ids_by_good_key=lambda: {'GladiatorsFinale': 15001},
        reliquary_curve=lambda: {},
        set_name=lambda *args: SimpleNamespace(text="Gladiator's Finale", resolved=True),
        good_keys=SimpleNamespace(known=False),
    )
    source = {
        'setKey': 'GladiatorsFinale', 'slotKey': 'flower', 'rarity': 5, 'level': 0,
        'mainStatKey': 'hp', 'location': '', 'lock': False,
        'substats': [{'key': 'critRate_', 'value': 3.9, 'initialValue': 3.89}],
        'unactivatedSubstats': [{'key': 'critDMG_', 'value': 7.8, 'initialValue': 7.77}],
        'totalRolls': 4, 'elixirCrafted': False, 'astralMark': True,
    }
    arts, skipped = parse_good_artifacts(meta, {'format': 'GOOD', 'artifacts': [source]})
    assert not skipped
    assert arts[0]['hidden'] == [{'prop': 'FIGHT_PROP_CRITICAL_HURT', 'value': 7.8, 'initial': 7.77}]
    assert arts[0]['totalRolls'] == 4 and arts[0]['astralMark'] is True
    result, _ = export_good(meta, [], bag=arts, materials={'FutureItem': 7})
    assert result['version'] == 3
    assert result['materials'] == {'FutureItem': 7}
    assert result['artifacts'][0] == source


def test_material_parser_keeps_unknown_keys_and_rejects_invalid_counts():
    from genshin_archive.good import parse_good_materials
    materials, skipped = parse_good_materials({'format': 'GOOD', 'materials': {
        'UnknownFutureItem': 3, 'ZeroItem': 0, 'NegativeItem': -1,
        'FractionItem': 1.5, 'BoolItem': True, 'StringItem': '3',
    }})
    assert materials == {'UnknownFutureItem': 3, 'ZeroItem': 0}
    assert len(skipped) == 4
    assert parse_good_materials({'format': 'GOOD'}) == (None, [])
