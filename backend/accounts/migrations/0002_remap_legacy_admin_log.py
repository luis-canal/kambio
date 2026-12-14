from django.db import migrations
from django.db import transaction


def migrate_legacy_admin_log(apps, schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))
        if "accounts_legacy_user_map" not in tables:
            return

        user_id_map = {}
        rows = []
        columns = []
        temporary_sql = None
        index_sql = []
        target_table = None

        if "django_admin_log" in tables:
            cursor.execute('PRAGMA foreign_key_list("django_admin_log")')
            foreign_keys = cursor.fetchall()
            user_foreign_key = next(
                (row for row in foreign_keys if row[3] == "user_id"),
                None,
            )
            target_table = user_foreign_key[2] if user_foreign_key else None

            if target_table == "auth_user":
                cursor.execute(
                    "SELECT legacy_id, new_id "
                    "FROM accounts_legacy_user_map"
                )
                user_id_map = dict(cursor.fetchall())
                cursor.execute('PRAGMA table_info("django_admin_log")')
                columns = [row[1] for row in cursor.fetchall()]
                user_id_index = columns.index("user_id")
                cursor.execute('SELECT * FROM "django_admin_log"')
                rows = cursor.fetchall()

                remapped_rows = []
                for row in rows:
                    values = list(row)
                    legacy_id = values[user_id_index]
                    if legacy_id not in user_id_map:
                        raise RuntimeError(
                            "O log administrativo referencia um usuário "
                            f"ausente na migração: {legacy_id}."
                        )
                    values[user_id_index] = user_id_map[legacy_id]
                    remapped_rows.append(values)
                rows = remapped_rows

                cursor.execute(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'django_admin_log'"
                )
                create_sql = cursor.fetchone()[0]
                temporary_sql = create_sql.replace(
                    'CREATE TABLE "django_admin_log"',
                    'CREATE TABLE "django_admin_log_new"',
                    1,
                ).replace(
                    'REFERENCES "auth_user" ("id")',
                    'REFERENCES "accounts_user" ("id")',
                )
                if temporary_sql == create_sql or "auth_user" in temporary_sql:
                    raise RuntimeError(
                        "Não foi possível adaptar a chave estrangeira do "
                        "log administrativo para o usuário customizado."
                    )
                cursor.execute(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type = 'index' AND tbl_name = 'django_admin_log' "
                    "AND sql IS NOT NULL"
                )
                index_sql = [row[0] for row in cursor.fetchall()]
            elif target_table != "accounts_user":
                raise RuntimeError(
                    "O log administrativo possui uma chave de usuário "
                    f"inesperada: {target_table}."
                )

        known_legacy_references = {
            "django_admin_log",
            "auth_user_groups",
            "auth_user_user_permissions",
        }
        for table in tables:
            cursor.execute(f'PRAGMA foreign_key_list("{table}")')
            references = cursor.fetchall()
            if any(row[2] == "auth_user" for row in references):
                if table not in known_legacy_references:
                    raise RuntimeError(
                        f"A tabela {table} ainda referencia auth_user; "
                        "a migração foi interrompida para preservar os dados."
                    )

        cursor.execute("PRAGMA foreign_keys = OFF")
        try:
            with transaction.atomic(using=connection.alias):
                with connection.cursor() as cursor:
                    if temporary_sql:
                        cursor.execute(
                            'DROP TABLE IF EXISTS "django_admin_log_new"'
                        )
                        cursor.execute(temporary_sql)
                        quoted_columns = ", ".join(
                            f'"{column}"' for column in columns
                        )
                        placeholders = ", ".join("%s" for _ in columns)
                        cursor.executemany(
                            f'INSERT INTO "django_admin_log_new" '
                            f"({quoted_columns}) VALUES ({placeholders})",
                            rows,
                        )
                        cursor.execute('DROP TABLE "django_admin_log"')
                        cursor.execute(
                            'ALTER TABLE "django_admin_log_new" '
                            'RENAME TO "django_admin_log"'
                        )
                        for statement in index_sql:
                            cursor.execute(statement)

                    tables = set(connection.introspection.table_names(cursor))
                    for table in (
                        "auth_user_groups",
                        "auth_user_user_permissions",
                    ):
                        if table in tables:
                            cursor.execute(f'DROP TABLE "{table}"')
                    if "auth_user" in tables:
                        cursor.execute('DROP TABLE "auth_user"')
                    cursor.execute("DROP TABLE accounts_legacy_user_map")
        finally:
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA foreign_keys = ON")


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("accounts", "0001_initial"),
        ("admin", "0003_logentry_add_action_flag_choices"),
    ]

    operations = [
        migrations.RunPython(
            migrate_legacy_admin_log,
        ),
    ]
