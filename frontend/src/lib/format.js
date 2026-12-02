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

/** Date ISO -> "JJ/MM/AAAA HH:MM" (heure de Dakar). */
export function formatDateHeure(iso) {
  return new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Africa/Dakar', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(new Date(iso))
}

/** Heure seule "HH:MM". */
export function formatHeure(iso) {
  return new Intl.DateTimeFormat('fr-FR', { timeZone: 'Africa/Dakar', hour: '2-digit', minute: '2-digit' })
    .format(new Date(iso))
}

/** Montant signé pour les effets : "+ 50 500 F CFA" / "− 19 700 F CFA". */
export function formatSigne(montant) {
  if (montant === 0) return formatMontant(0)
  return `${montant > 0 ? '+' : '−'} ${formatMontant(Math.abs(montant))}`
}
