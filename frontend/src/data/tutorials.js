/**
 * tutorials.js — The mini tutorial of every section of the app.
 *
 * Each one opens automatically the first time the person enters that section,
 * and stays available afterwards from the "?" help button. Keys are the
 * "topics" resolved in components/tutorial/TutorialHost.jsx (one per page, plus
 * one per tab inside Presupuesto).
 *
 * Writing rules: talk to the person ("tú"), short sentences, explain what they
 * can DO, never how the app is built.
 */

export const TUTORIALS = {
  inicio: {
    title: 'Tu resumen en un vistazo',
    steps: [
      { icon: '👋', title: 'Bienvenido a Inicio', body: 'Aquí ves de un vistazo cómo vas este mes, cómo te ha ido y hacia dónde vas si sigues igual.' },
      { icon: '💸', title: 'Presente', body: 'Cuánto te queda del presupuesto, cuánto puedes gastar por día sin pasarte y las alertas que merecen tu atención.' },
      { icon: '📈', title: 'Pasado', body: 'Compara lo que entró y lo que salió en los últimos 6 meses y descubre qué categorías subieron o bajaron.' },
      { icon: '🔮', title: 'Futuro', body: 'Cuánto ahorrarías en 6 y 12 meses a tu ritmo actual y cuándo terminarás de pagar cada deuda.' },
      { icon: '👥', title: 'Tú o el grupo', body: 'Si alguien de tu grupo te comparte sus datos, usa el selector de arriba para ver solo lo tuyo o todo junto.' },
    ],
  },

  transacciones: {
    title: 'Tus movimientos',
    steps: [
      { icon: '📋', title: 'Todo lo que entra y sale', body: 'Tus movimientos del mes, agrupados por día. Cambia de mes con las flechas de arriba.' },
      { icon: '➕', title: 'Registra un movimiento', body: 'Usa el botón “Nueva” (en el celular, el botón + de abajo). Elige si es gasto o ingreso, el monto y la categoría.' },
      { icon: '✏️', title: 'Edita o selecciona varios', body: 'Toca una fila para editarla. Toca su ícono para seleccionar varias y duplicarlas al mes siguiente o eliminarlas.' },
      { icon: '🏷️', title: 'Las etiquetas', body: '🔄 suscripción automática · 📌 gasto fijo · ⏳ pendiente de pago · 🏷 importada de un extracto, falta confirmar su categoría.' },
    ],
  },

  presupuesto: {
    title: 'Tu presupuesto',
    steps: [
      { icon: '🎯', title: 'Un tope por categoría', body: 'Define cuánto quieres gastar al mes en cada categoría. Se mantiene igual hasta que lo cambies.' },
      { icon: '🔒', title: 'Fijos y variables', body: 'Las suscripciones, cuotas y gastos fijos se suman solos al presupuesto. Lo demás es tu gasto del día a día.' },
      { icon: '🗂️', title: 'Las pestañas', body: 'Aquí también registras tus Ingresos, Deudas, Ahorros, Suscripciones y Gastos fijos. Cada pestaña tiene su propia guía.' },
      { icon: '👥', title: 'Cada quien el suyo', body: 'En un grupo, cada persona define su propio presupuesto. La vista Grupo los suma.' },
    ],
  },

  'presupuesto-income': {
    title: 'Tus ingresos',
    steps: [
      { icon: '💰', title: 'Tu ingreso mensual', body: 'Registra cuánto ganas al mes. Se repite automáticamente cada mes hasta que lo cambies, por ejemplo con un aumento.' },
      { icon: '🎁', title: 'Primas', body: 'Agrega tus primas indicando en qué mes llegan; se registran solas como ingreso ese mes.' },
      { icon: '📊', title: 'Para qué sirve', body: 'Con tus ingresos calculamos cuánto te queda, cuánto ahorras y hacia dónde vas.' },
    ],
  },

  'presupuesto-debts': {
    title: 'Tus deudas',
    steps: [
      { icon: '💳', title: 'Créditos y préstamos', body: 'Registra cada deuda con su saldo, su cuota y su tasa de interés para ver cuánto te falta y cuándo terminas.' },
      { icon: '🤖', title: 'Cuotas automáticas', body: 'Si activas el pago automático, la cuota cuenta como gasto desde el día 1 y se abona a la deuda en su fecha real.' },
      { icon: '➕', title: 'Abonos extra', body: 'Usa “Abonar” para registrar pagos adicionales; bajan el saldo y aparecen en tus transacciones.' },
      { icon: '🔁', title: 'Retanqueos', body: 'Si pides más dinero sobre la misma deuda, usa “Retanquear”: sube el saldo y se registra como ingreso del mes.' },
    ],
  },

  'presupuesto-savings': {
    title: 'Tus ahorros',
    steps: [
      { icon: '🐷', title: 'CDT, fondos y bolsillos', body: 'Registra cada ahorro con lo que tienes hoy y su tasa de rendimiento (E.A.).' },
      { icon: '📈', title: 'Cuánto gana tu dinero', body: 'Te mostramos cuánto rinde al mes, cuánto tendrías en 12 meses y, en los CDT, cuánto recibirás al vencimiento.' },
      { icon: '↕️', title: 'Ahorrar y retirar', body: 'Al ahorrar, el dinero cuenta como ahorro del mes, no como gasto. Al retirar, entra como ingreso, pero no se toma como ingreso fijo.' },
      { icon: '🔄', title: 'Actualiza el saldo', body: 'De vez en cuando escribe el saldo que muestra tu banco: la diferencia queda como rendimiento.' },
    ],
  },

  'presupuesto-subs': {
    title: 'Tus suscripciones',
    steps: [
      { icon: '🔄', title: 'Se registran solas', body: 'Netflix, Spotify, el gimnasio… regístralas una vez y cada mes se crea el gasto automáticamente.' },
      { icon: '📅', title: 'Cuentan desde el día 1', body: 'El cobro se incluye en tu presupuesto desde que empieza el mes, aunque el cargo llegue después.' },
      { icon: '💵', title: 'Cobros en dólares', body: 'Si importas el extracto de tu tarjeta, el monto se ajusta al valor real que te cobraron.' },
    ],
  },

  'presupuesto-fixed': {
    title: 'Tus gastos fijos',
    steps: [
      { icon: '📌', title: 'Pagos de cada mes sin fecha fija', body: 'Por ejemplo, el pago a la persona que te ayuda en casa: siempre lo pagas, pero no siempre el mismo día.' },
      { icon: '⏳', title: 'Pendiente hasta que lo pagues', body: 'Cada mes aparece como pendiente en Transacciones y ya cuenta en tu presupuesto.' },
      { icon: '✅', title: 'Márcalo como pagado', body: 'Cuando lo pagues, toca “Marcar pagado” en Transacciones y queda con la fecha de ese día.' },
    ],
  },

  extractos: {
    title: 'Importa tus extractos',
    steps: [
      { icon: '📄', title: 'Del PDF a tus transacciones', body: 'Sube el extracto de tu tarjeta y tomamos las fechas y los montos por ti. Solo te queda revisar los nombres y las categorías.' },
      { icon: '🔍', title: 'Sin duplicados', body: 'Antes de importar te mostramos lo que ya registraste a mano para que decidas si es el mismo gasto o uno distinto.' },
      { icon: '🧠', title: 'Aprende contigo', body: 'Cada categoría que confirmas se recuerda: el próximo mes ese comercio llegará ya categorizado.' },
      { icon: '🗂️', title: 'Todo queda agrupado', body: 'Cada extracto queda en esta lista para que veas qué entró en cada importación y lo que falta por categorizar.' },
    ],
  },

  'extractos-importar': {
    title: 'Importar un extracto',
    steps: [
      { icon: '1️⃣', title: 'Sube el PDF', body: 'Elige de quién es el extracto y arrastra el archivo. Si tiene contraseña, te la pediremos. El archivo no se guarda.' },
      { icon: '2️⃣', title: 'Elige el rango de fechas', body: 'Puedes importar todo el extracto o solo un mes con los botones rápidos.' },
      { icon: '3️⃣', title: 'Revisa los avisos', body: 'Posibles duplicados y cobros de suscripciones aparecen primero para que decidas qué hacer con cada uno.' },
      { icon: '✅', title: 'Importa', body: 'Todo entra como “por categorizar”. Después confirmas el nombre y la categoría de cada uno.' },
    ],
  },

  'extractos-detalle': {
    title: 'Categoriza lo importado',
    steps: [
      { icon: '✏️', title: 'Revisa nombre y categoría', body: 'Cada fila trae una sugerencia. Ajústala si hace falta y toca “Confirmar” (o Enter).' },
      { icon: '⚡', title: 'Un comercio, una vez', body: 'Al confirmar un comercio, sus otras compras se llenan igual: solo tendrás que confirmarlas.' },
      { icon: '🧠', title: 'De dónde viene cada sugerencia', body: '“Tu regla” es lo que decidiste antes; “IA” es una sugerencia automática; “Similar” viene de un comercio parecido.' },
      { icon: '🗑️', title: 'Editar o eliminar', body: 'Con el lápiz cambias fecha, monto o notas. Si te equivocaste de extracto, puedes eliminar la importación completa.' },
    ],
  },

  recomendaciones: {
    title: 'Ideas para mejorar',
    steps: [
      { icon: '💡', title: 'Recomendaciones del mes', body: 'Revisamos tus gastos del mes y te señalamos dónde te estás pasando y dónde podrías ahorrar.' },
      { icon: '📅', title: 'Mes a mes', body: 'Cambia de mes con las flechas para ver cómo te fue antes.' },
    ],
  },

  chat: {
    title: 'Tu asesor con IA',
    steps: [
      { icon: '💬', title: 'Pregunta lo que quieras', body: '“¿Cómo voy este mes?”, “¿puedo comprar algo de $500.000?”, “¿cuándo termino de pagar el carro?”.' },
      { icon: '📊', title: 'Responde con tus datos', body: 'Consulta tu presupuesto, tus gastos y tus deudas reales. Si le falta información, te lo dice: nunca inventa cifras.' },
      { icon: '👥', title: 'Tú o el grupo', body: 'Con el selector eliges si responde solo sobre ti o sobre todo el grupo. Nunca verá datos que no te hayan compartido.' },
    ],
  },

  grupo: {
    title: 'Tu grupo',
    steps: [
      { icon: '👥', title: 'Pareja o familia', body: 'Cada persona tiene su propio usuario dentro del grupo. Las categorías son de todos.' },
      { icon: '🔐', title: 'Tú decides quién ve tus datos', body: 'Activa a cada persona que pueda ver tus gastos, ingresos y deudas. Puedes cambiarlo cuando quieras.' },
      { icon: '✉️', title: 'Invita', body: 'Comparte el enlace de invitación. Quien se una tendrá su usuario y decidirá qué comparte.' },
      { icon: '👑', title: 'Administradores', body: 'Pueden invitar, cambiar roles y ayudar a quien olvide su contraseña.' },
    ],
  },

  cuenta: {
    title: 'Tu cuenta',
    steps: [
      { icon: '🙂', title: 'Tu perfil', body: 'Cambia tu nombre y el color con el que te ven en el grupo.' },
      { icon: '🔑', title: 'Tu contraseña', body: 'Crea o cambia tu contraseña. Si la olvidas, un administrador de tu grupo puede ayudarte a recuperarla.' },
    ],
  },
};
