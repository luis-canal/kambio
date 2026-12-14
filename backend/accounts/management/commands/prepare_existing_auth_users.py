from django.core.management import CommandError
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder


class Command(BaseCommand):
    help = (
        "Migra a criação do usuário customizado antes da validação de "
        "históricos que ainda usam auth.User."
    )

    def handle(self, *args, **options):
        applied = MigrationRecorder(connection).applied_migrations()
        if ("accounts", "0001_initial") in applied:
            self.stdout.write("A migração inicial de usuários já foi aplicada.")
            return

        tables = set(connection.introspection.table_names())
        if "auth_user" not in tables:
            raise CommandError(
                "Não foi encontrado um banco legado com auth_user. "
                "Em um banco novo, execute `python manage.py migrate`."
            )

        executor = MigrationExecutor(connection)
        migration = executor.loader.get_migration(
            "accounts", "0001_initial"
        )
        state = executor.loader.project_state(migration.dependencies)
        # Apply the swappable user migration before the consistency check sees
        # already-applied admin migrations that now depend on it.
        executor.apply_migration(state, migration)
        self.stdout.write(
            self.style.SUCCESS(
                "Usuários existentes copiados. Agora execute "
                "`python manage.py migrate` para concluir a migração."
            )
        )
