// Mise en forme à la sénégalaise, utilisée partout dans l'interface.

/** 124800 -> "124 800 F CFA" (montants entiers, séparateur de milliers). */
export function formatMontant(montant) {
  return `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(montant)} F CFA`
}

/** Date ISO -> "JJ/MM/AAAA" à l'heure de Dakar (GMT). */
export function formatDate(iso) {
  return new Intl.DateTimeFormat('fr-FR', { timeZone: 'Africa/Dakar' }).format(new Date(iso))
}
