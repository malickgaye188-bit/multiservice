"""Erreurs métier, traduites en réponses HTTP claires par les vues."""


class ErreurMetier(Exception):
    """Règle métier non respectée -> 400, avec un message en français pour l'utilisateur."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ConfirmationRequise(Exception):
    """
    L'opération est possible mais mérite une vérification (gros montant, solde
    qui deviendrait négatif) -> 409. Le front affiche les avertissements et
    renvoie la même demande avec confirme=true si l'employé confirme.
    """

    def __init__(self, avertissements: list[str]):
        super().__init__(" ".join(avertissements))
        self.avertissements = avertissements
