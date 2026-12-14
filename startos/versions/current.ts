import { IMPOSSIBLE, VersionInfo } from '@start9labs/start-sdk'

export const current = VersionInfo.of({
  version: '0.10.42:0',
  releaseNotes: {
    en_US:
      'HyperFrames 0.10.42 (from 0.10.29). doctor --json reports local render readiness; large blur and multi-worker WebM renders are faster; check and play accept audio from an MP4. Billing add-credits no longer opens checkout on a plan without add-ons. The StartOS API, Studio authentication and hosted HeyGen credit boundaries are unchanged by this wrapper bump.',
    es_ES:
      'HyperFrames 0.10.42 (desde 0.10.29). doctor --json informa si el renderizado local está listo; los desenfoques grandes y los WebM con varios procesos son más rápidos; check y play aceptan audio de un MP4. Billing add-credits no abre el pago en planes sin complementos. Esta actualización no cambia la API de StartOS, la autenticación de Studio ni los límites de créditos de HeyGen.',
    de_DE:
      'HyperFrames 0.10.42 (von 0.10.29). doctor --json meldet, ob lokale Render bereit sind; große Unschärfen und WebM mit mehreren Workern sind schneller; check und play akzeptieren Audio aus MP4. Billing add-credits öffnet bei Tarifen ohne Zusatzguthaben keinen Checkout. Dieses Wrapper-Update ändert weder die StartOS-API noch Studio-Anmeldung oder die Grenzen für HeyGen-Guthaben.',
    pl_PL:
      'HyperFrames 0.10.42 (z 0.10.29). doctor --json informuje, czy renderowanie lokalne jest gotowe; duże rozmycia i WebM z wieloma procesami działają szybciej; check i play przyjmują dźwięk z MP4. Billing add-credits nie otwiera płatności w planie bez dodatków. Ta aktualizacja nie zmienia API StartOS, logowania Studio ani zasad kredytów HeyGen.',
    fr_FR:
      'HyperFrames 0.10.42 (depuis 0.10.29). doctor --json indique si le rendu local est prêt ; les grands flous et les WebM avec plusieurs processus sont plus rapides ; check et play acceptent le son d’un MP4. Billing add-credits n’ouvre plus de paiement pour une offre sans modules supplémentaires. Cette mise à jour ne change ni l’API StartOS, ni la connexion Studio, ni les limites de crédits HeyGen.',
  },
  migrations: {
    up: async ({ effects }) => {},
    down: IMPOSSIBLE,
  },
})
