/**
 * savingsTypes.js — The three kinds of savings products and how they're shown.
 */

export const SAVINGS_TYPES = {
  pocket: {
    label: 'Bolsillo o cuenta de ahorro',
    short: 'Bolsillo',
    icon: '👛',
    color: '#10b981',
    description: 'Dinero separado para una meta, disponible cuando lo necesites (Nequi, Nu, cuenta de ahorros…).',
    placeholder: 'Ej. Bolsillo viaje',
  },
  cdt: {
    label: 'CDT',
    short: 'CDT',
    icon: '🏦',
    color: '#6366f1',
    description: 'Dinero a un plazo fijo con una tasa garantizada; lo recibes con sus intereses al vencimiento.',
    placeholder: 'Ej. CDT 6 meses',
  },
  fund: {
    label: 'Fondo de inversión',
    short: 'Fondo',
    icon: '📈',
    color: '#f59e0b',
    description: 'Fondos de inversión colectiva o voluntarios; su valor puede subir o bajar.',
    placeholder: 'Ej. Fondo de pensiones voluntarias',
  },
};
