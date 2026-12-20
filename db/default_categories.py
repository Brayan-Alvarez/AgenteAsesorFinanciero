"""
default_categories.py — Starter categories for a NEW group (household).

When someone registers and creates their own group, they get this list so the
app is usable right away. Every group can then edit, add or remove categories
freely — these are only a starting point, mirroring the category table in CLAUDE.md.

Format: (name, icon, color, type, [subcategories])
"""

DEFAULT_CATEGORIES: list[tuple[str, str, str, str, list[str]]] = [
    ("Ingresos", "💰", "#22c55e", "variable", []),
    ("Vivienda", "🏠", "#f59e0b", "fixed", [
        "Arriendo", "Servicios públicos", "Administración", "Internet y TV",
        "Mantenimiento y reparaciones", "Artículos del hogar",
    ]),
    ("Alimentación", "🛒", "#22c55e", "variable", [
        "Mercado / supermercado", "Tienda y mini-mercado", "Frutas y verduras",
        "Carnicería / pescadería", "Panadería",
    ]),
    ("Restaurantes y salidas", "🍽️", "#ef4444", "variable", [
        "Restaurantes", "Domicilios (Rappi / iFood)", "Cafés y snacks", "Bares y vida nocturna",
    ]),
    ("Transporte", "🚌", "#3b82f6", "variable", [
        "SITP / Transmilenio", "Uber / taxi / InDriver", "Parqueadero",
    ]),
    ("Carro propio", "🚗", "#0ea5e9", "fixed", [
        "Gasolina", "Seguro del vehículo", "Revisión técnico-mecánica",
        "Mantenimiento y reparaciones", "Multas y trámites",
    ]),
    ("Salud", "🏥", "#14b8a6", "variable", [
        "Medicina prepagada / EPS", "Medicamentos", "Consultas médicas", "Dentista",
        "Óptica", "Gimnasio y deporte",
    ]),
    ("Educación", "📚", "#6366f1", "fixed", [
        "Matrículas y pensiones", "Cursos y certificaciones", "Libros y materiales",
        "Suscripciones de aprendizaje",
    ]),
    ("Entretenimiento", "🎮", "#a855f7", "variable", [
        "Streaming (Netflix / Spotify / etc.)", "Videojuegos", "Cine y eventos",
        "Viajes y hospedaje", "Hobbies",
    ]),
    ("Ropa y cuidado personal", "👕", "#ec4899", "variable", [
        "Ropa y calzado", "Peluquería y estética", "Productos de higiene", "Accesorios",
    ]),
    ("Tecnología", "💻", "#06b6d4", "variable", [
        "Dispositivos y accesorios", "Software y apps", "Suscripciones tech",
    ]),
    ("Mascotas", "🐾", "#84cc16", "variable", [
        "Comida", "Veterinario", "Accesorios y juguetes", "Peluquería",
    ]),
    ("Finanzas y deudas", "💳", "#dc2626", "fixed", [
        "Tarjeta de crédito", "Créditos y cuotas", "Seguros", "Impuestos",
    ]),
    ("Ahorro e inversión", "🐷", "#10b981", "fixed", [
        "Ahorro de emergencia", "Inversiones (CDT / fondos / acciones)",
        "Fondo de viaje", "Fondo de proyectos",
    ]),
    ("Regalos y donaciones", "🎁", "#d946ef", "variable", [
        "Regalos familiares", "Regalos de pareja", "Donaciones",
    ]),
    ("Gastos varios", "📦", "#94a3b8", "variable", []),
]
