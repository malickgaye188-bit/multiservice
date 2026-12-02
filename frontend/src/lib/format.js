// Mise en forme à la sénégalaise, utilisée partout dans l'interface.

/** 124800 -> "124 800 F CFA" (montants entiers, séparateur de milliers). */
export function formatMontant(montant) {
  return `${new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(montant)} F CFA`
}

/** Date ISO -> "JJ/MM/AAAA" à l'heure de Dakar (GMT). */
export function formatDate(iso) {
  return new Intl.DateTimeFormat('fr-FR', { timeZone: 'Africa/Dakar' }).format(new Date(iso))
}

/** "+221771234567" -> "+221 77 123 45 67" (affichage uniquement). */
export function formatTelephone(tel) {
  const m = /^\+221(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(tel ?? '')
  return m ? `+221 ${m[1]} ${m[2]} ${m[3]} ${m[4]}` : tel
}
