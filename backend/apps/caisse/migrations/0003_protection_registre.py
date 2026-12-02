"""
Protection du registre des opérations AU NIVEAU DE LA BASE (PostgreSQL).

Pourquoi ? Le code Python refuse déjà de supprimer ou modifier une opération.
Mais quelqu'un pourrait se connecter directement à la base (console Supabase,
script, faille) et changer un montant. Ce déclencheur rend cela impossible :

  - DELETE sur `operations`                        -> refusé ;
  - UPDATE d'un champ financier ou d'identité      -> refusé ;
  - UPDATE d'une opération déjà annulée            -> refusé ;
  - seul passage autorisé : VALIDEE -> ANNULEE (avec auteur, date, motif).

Les erreurs portent le code SQL 23001 (restrict_violation) : Django les
remonte comme IntegrityError, comme une violation de contrainte.

(TRUNCATE, réservé à l'administrateur de la base pour vider les données de
test, n'est pas concerné.)
"""

from django.db import migrations

SQL_CREER = r"""
CREATE OR REPLACE FUNCTION operations_proteger() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Registre en ajout seul : une opération ne se supprime pas (utilisez l''annulation).'
            USING ERRCODE = 'restrict_violation';
    END IF;

    IF OLD.statut = 'ANNULEE' THEN
        RAISE EXCEPTION 'Opération % déjà annulée : elle ne peut plus changer.', OLD.id
            USING ERRCODE = 'restrict_violation';
    END IF;

    IF (NEW.cle_idempotence, NEW.point_de_vente_id, NEW.session_caisse_id, NEW.employe_id,
        NEW.service_id, NEW.type, NEW.montant, NEW.commission, NEW.reference,
        NEW.telephone_client, NEW.date_operation, NEW.cree_le)
       IS DISTINCT FROM
       (OLD.cle_idempotence, OLD.point_de_vente_id, OLD.session_caisse_id, OLD.employe_id,
        OLD.service_id, OLD.type, OLD.montant, OLD.commission, OLD.reference,
        OLD.telephone_client, OLD.date_operation, OLD.cree_le)
    THEN
        RAISE EXCEPTION 'Opération % : seuls les champs d''annulation peuvent changer.', OLD.id
            USING ERRCODE = 'restrict_violation';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER operations_ajout_seul
    BEFORE UPDATE OR DELETE ON operations
    FOR EACH ROW EXECUTE FUNCTION operations_proteger();
"""

SQL_SUPPRIMER = """
DROP TRIGGER IF EXISTS operations_ajout_seul ON operations;
DROP FUNCTION IF EXISTS operations_proteger();
"""


class Migration(migrations.Migration):
    dependencies = [("caisse", "0002_initial")]

    operations = [migrations.RunSQL(SQL_CREER, SQL_SUPPRIMER)]
