# Bilans, contrôles de caisse et clôtures (étape 5)

## 1. Règle d'or : rien n'est stocké

Un bilan n'est **jamais** enregistré dans la base. À chaque affichage ou export,
le serveur relit le registre des opérations et refait les sommes
(`backend/apps/bilans/calculs.py`). Les opérations annulées sont exclues.

    Bénéfice d'une période = somme des commissions des opérations validées de la période

(Les dépenses de la boutique — loyer, électricité — ne sont pas encore gérées.)

## 2. Périodes

| Code | Période | Période de comparaison |
|---|---|---|
| `aujourdhui` | le jour même | la veille |
| `depuis_lundi` | du lundi à aujourd'hui | même plage, semaine précédente |
| `depuis_jeudi` | du dernier jeudi à aujourd'hui | même plage, 7 jours avant |
| `semaine` | les 7 derniers jours | les 7 jours d'avant |
| `mois` | du 1er du mois à aujourd'hui | même plage le mois précédent |
| `annee` | du 1er janvier à aujourd'hui | même plage l'année précédente |
| `libre` | dates choisies (3 ans maximum) | même durée, juste avant |

Les jours vont de minuit à minuit, heure de Dakar (GMT).

## 3. Contenu d'un bilan

`GET /api/bilans/?periode=mois[&point_de_vente=…][&du=…&au=…]` renvoie :
totaux (bénéfice, volume, dépôts, retraits, prêts, remboursements, approvisionnements,
rapatriements, nombre d'opérations, annulées), détail par service (avec part du bénéfice),
détail par employé (avec écart de caisse), série jour par jour, soldes théoriques
en fin de période et comparaison avec la période précédente.

Le gérant ne voit que son point de vente, même s'il en demande un autre (refus 403).

Exports : `GET /api/bilans/export/?fichier=pdf|xlsx&…`. PDF et Excel sont produits
à partir **du même dictionnaire** que l'écran : les chiffres sont identiques.
Chaque export est inscrit au journal d'audit.

## 4. Clôture de caisse (fin de journée de l'employé)

L'employé compte son cash et peut relever les soldes affichés sur ses téléphones.
Seul le **réel** est enregistré (table `controles`). Le théorique est recalculé :

    écart = réel constaté − théorique      (0 = caisse juste ; < 0 = il manque de l'argent)

- Un écart crée une alerte `ECART_CAISSE` (critique s'il manque de l'argent).
- Comme le théorique est recalculé, si une opération est annulée après coup,
  l'écart affiché change aussi : il reste toujours cohérent avec le registre.
- L'écran de l'employé ne montre pas le théorique pendant la saisie, pour qu'il
  compte vraiment au lieu de recopier le chiffre attendu.

## 5. Clôture de période (administrateur)

Clôturer un jour, un mois ou une année **verrouille le registre** à ces dates :
plus de saisie ni d'annulation. Aucun chiffre n'est figé.

Refus : période future, mois ou année pas encore terminé(e), période déjà clôturée,
caisses encore ouvertes dans la période. Une réouverture exige un motif, reste visible
dans la liste et est inscrite au journal d'audit.

## 6. Graphiques

- « Bénéfice par jour » : colonnes d'une seule couleur, sans légende (une seule série),
  infobulle avec la valeur d'abord ; regroupement par mois au-delà de 62 jours ;
  masqué pour un seul jour. Un tableau des valeurs est toujours disponible.
- « Part du bénéfice par service » : barres horizontales classées, une seule teinte ;
  le nom et la valeur sont écrits en clair à côté de chaque barre.

## 7. Scénario 2 du cahier des charges (vérifié)

Deux employés : Awa clôture sans écart ; Moussa compte 1 000 F de moins que le théorique.
L'administrateur voit toutes les opérations, le bénéfice de chacun (800 F et 400 F),
l'écart − 1 000 F CFA en rouge et l'alerte critique.
Test automatique : `backend/tests/test_etape5_bilans.py` ; captures : `docs/captures/etape5-*`.
