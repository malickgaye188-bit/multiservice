"""
Le journal d'audit est NON MODIFIABLE, garanti par la base PostgreSQL :
toute modification (UPDATE) ou suppression (DELETE) d'une ligne est refusée,
même par une requête SQL directe.
"""

from django.db import migrations

SQL_CREER = r"""
CREATE OR REPLACE FUNCTION journal_audit_proteger() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Le journal d''audit est en ajout seul (% interdit).', TG_OP
            USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER journal_audit_ajout_seul
    BEFORE UPDATE OR DELETE ON journal_audit
    FOR EACH ROW EXECUTE FUNCTION journal_audit_proteger();
"""

SQL_SUPPRIMER = """
DROP TRIGGER IF EXISTS journal_audit_ajout_seul ON journal_audit;
DROP FUNCTION IF EXISTS journal_audit_proteger();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_initial")]

    operations = [migrations.RunSQL(SQL_CREER, SQL_SUPPRIMER)]
