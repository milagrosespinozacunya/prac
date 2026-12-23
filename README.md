# Prácticas Estadística — Lima, Perú

Scraper automático de puestos de prácticas para carreras de Estadística en Lima.
Busca en **LinkedIn, Indeed, CompuTrabajo y Bumeran** usando 18 palabras clave que cubren todas las áreas: Data Science, Data Analytics, BI, Auditoría, Actuarial, Riesgos, Compliance, Machine Learning, etc.

## Cómo funciona

1. `scraper.py` busca en las 4 plataformas con 18 keywords diferentes
2. Deduplica y clasifica los puestos por área
3. Guarda todo en `data/jobs.json`
4. `index.html` lee ese JSON y muestra una página interactiva con filtros

## Setup en GitHub

1. Crear un repositorio nuevo en GitHub
2. Subir todos estos archivos
3. Ir a **Settings > Pages** y activar GitHub Pages (source: `main`, folder: `/ (root)`)
4. Ir a **Settings > Actions > General** y verificar que Actions esté habilitado

## Ejecución

### Manual (en tu PC)
```bash
pip install -r requirements.txt
python scraper.py
```
Luego abre `index.html` en el navegador.

### Automática (GitHub Actions)
El workflow se ejecuta automáticamente de lunes a viernes a las 7:00 AM (hora Perú).
También puedes ejecutarlo manualmente desde la pestaña **Actions** en GitHub.

## Estructura
```
├── scraper.py          # Script principal
├── index.html          # Página web interactiva
├── requirements.txt    # Dependencias Python
├── data/
│   └── jobs.json       # Datos scrapeados (se actualiza automáticamente)
└── .github/
    └── workflows/
        └── update-jobs.yml  # GitHub Action para ejecución diaria
```

## Áreas que busca
- Data Analytics / Data Science
- Business Intelligence (BI)
- Auditoría / Compliance / Control Interno
- Actuarial / Riesgos
- Machine Learning / IA
- Investigación de Mercados / Pricing
- Estadística general

## Personalización

### Agregar más keywords
Edita la lista `KEYWORDS` en `scraper.py`.

### Cambiar la frecuencia
Edita el cron en `.github/workflows/update-jobs.yml`.

### Cambiar la ubicación
Modifica `LOCATION` en `scraper.py`.
