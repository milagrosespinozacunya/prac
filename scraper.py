#!/usr/bin/env python3
"""
Scraper de practicas PRE-PROFESIONALES para estudiantes de Estadistica en Lima, Peru.
Busca en LinkedIn, Indeed, CompuTrabajo y Bumeran.
Genera data/jobs.json que alimenta la pagina web.
Clasifica empresas como "reconocidas" o "otras".
"""

import json
import re
import time
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus, urljoin

import requests
from bs4 import BeautifulSoup

# Playwright para sitios que bloquean scrapers (Indeed, Bumeran)
try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False
    print("Playwright no disponible, Indeed y Bumeran usaran requests (pueden fallar)")

# === CONFIGURACION ===

LOCATION = "Lima, Peru"
MAX_DAYS_OLD = 7  # Descartar puestos de mas de 1 semana

# Palabras clave: enfocadas en practicas pre-profesionales para universitarios
KEYWORDS = [
    "practicante pre profesional estadistica",
    "practicante pre profesional data",
    "practicante estadistica",
    "practicante data science",
    "practicante data analytics",
    "practicante analista datos",
    "practicante actuarial",
    "practicante auditoria",
    "practicante auditoria interna",
    "practicante BI",
    "practicante business intelligence",
    "practicante riesgos",
    "practicante Power BI",
    "practicante compliance",
    "practicante control interno",
    "practicante machine learning",
    "practicante ciencia datos",
    "practicante data analyst",
    "practicante investigacion mercados",
    "practicante pricing",
    "practicas pre profesionales datos",
    "practicas pre profesionales analisis",
]

# === EMPRESAS RECONOCIDAS ===
# Big 4, bancos, aseguradoras, tech, consultoras, empresas grandes de Peru
EMPRESAS_RECONOCIDAS = {
    # Big 4
    "deloitte", "pwc", "pricewaterhousecoopers", "ey", "ernst & young", "ernst young",
    "kpmg",
    # Consultoras
    "mckinsey", "bain", "boston consulting", "bcg", "accenture", "capgemini",
    "ntt data", "everis", "indra", "ibm", "cognizant",
    # Bancos Peru
    "bcp", "banco de credito", "interbank", "scotiabank", "bbva", "continental",
    "mibanco", "banco falabella", "banco ripley", "banco pichincha", "citibank",
    "banco interamericano", "bid", "banco mundial",
    # Bancos internacionales
    "jp morgan", "jpmorgan", "goldman sachs", "morgan stanley", "hsbc",
    # Aseguradoras
    "rimac", "pacifico", "la positiva", "mapfre", "interseguro", "protecta",
    "cardif",
    # Seguros / AFP
    "prima afp", "profuturo", "habitat", "integra",
    # Tech
    "google", "microsoft", "amazon", "meta", "apple", "netflix", "uber",
    "mercado libre", "rappi", "globant", "oracle", "sap", "salesforce",
    "cisco", "intel", "hp", "hewlett", "dell", "lenovo",
    # Telecomunicaciones
    "telefonica", "movistar", "claro", "entel", "bitel",
    # Consumo masivo
    "nestle", "unilever", "procter", "p&g", "colgate", "palmolive",
    "coca cola", "coca-cola", "pepsico", "ab inbev", "backus", "aje",
    "alicorp", "gloria", "laive", "san fernando",
    # Retail
    "falabella", "ripley", "cencosud", "wong", "metro", "tottus",
    "sodimac", "promart", "oechsle", "inretail", "supermercados peruanos",
    # Mineria / Energia
    "southern", "antamina", "cerro verde", "buenaventura", "volcan",
    "minsur", "gold fields", "anglo american", "glencore",
    "enel", "engie", "luz del sur", "sedapal",
    # Construccion / Industrial
    "graña y montero", "aenza", "cosapi", "ferreyros", "caterpillar",
    "unacem", "cementos pacasmayo", "siemens", "abb", "schneider",
    # Farmaceutica / Salud
    "roche", "pfizer", "bayer", "novartis", "sanofi", "johnson & johnson",
    "abbott", "medtronic",
    # Transporte / Logistica
    "latam", "dhl", "fedex", "ups", "maersk",
    # Gobierno / Organismos
    "sunat", "bcrp", "banco central", "sbs", "superintendencia",
    "ministerio", "inei", "contraloria", "sunarp", "essalud",
    # Educacion
    "pucp", "universidad de lima", "pacifico", "esan", "usil", "upc", "utec",
    # Auditoras / Consultoras locales grandes
    "beltrán", "beltran", "gaveglio", "caipo y asociados", "paredes",
    "hernandez", "pazos", "vml", "wpp",
    # Otras empresas grandes
    "intercorp", "credicorp", "brescia", "romero", "grupo romero",
    "yanbal", "unique", "belcorp", "natura",
    "cineplanet", "cinemark",
    "niubiz", "visa", "mastercard",
    "marsh", "aon", "willis",
}

def is_empresa_reconocida(company: str) -> bool:
    """Determina si una empresa es reconocida."""
    name = company.lower().strip()
    # Buscar coincidencia directa o parcial
    for emp in EMPRESAS_RECONOCIDAS:
        if emp in name or name in emp:
            return True
    return False

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "es-PE,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Mapeo de palabras en titulo/descripcion a area
AREA_RULES = [
    (r"audit", "Auditoría"),
    (r"compliance|cumplimiento", "Auditoría"),
    (r"control interno", "Auditoría"),
    (r"actuari", "Actuarial"),
    (r"seguro.*riesgo|riesgo.*seguro", "Actuarial"),
    (r"data science|ciencia de datos|machine learning|IA|inteligencia artificial|genai|deep learning", "Data Science"),
    (r"business intelligence|\bBI\b|power\s*bi|tableau|qlik", "BI"),
    (r"riesgo|risk|credito.*riesgo", "Riesgos"),
    (r"inteligencia comercial|comercial.*data|investigacion.*mercado|pricing", "Comercial"),
    (r"estadist", "Estadistica"),
    (r"data|analytics|analis.*dato|dato|analytic|analyst|insight", "Data Analytics"),
]


def is_practicante(title: str) -> bool:
    """Verifica si el puesto es realmente de practicante/prácticas."""
    t = title.lower()

    # Palabras que indican que NO es practicante (descartarlo)
    excluir = [
        "senior", " sr ", " sr.", "líder", "lider", "lead",
        "jefe", "gerente", "manager", "director", "directora",
        "coordinador", "coordinadora", "especialista",
        "supervisor", "supervisora", "consultor senior",
        "arquitecto", "ingeniero senior", "principal",
    ]
    if any(ex in t or t.endswith(ex.strip()) for ex in excluir):
        return False

    # Palabras que indican que SÍ es practicante
    keywords_ok = [
        "practicante", "practica", "prácticas", "práctica",
        "practicas", "pre profesional", "pre-profesional",
        "preprofesional", "intern", "trainee", "becario",
        "becaria", "pasante", "pasantia", "pasantía",
        "aprendiz", "estudiante", "universitario",
        "universitaria", "programa joven", "joven talento",
        "joven profesional", "programa trainee",
        "programa semilla", "semillero",
    ]
    return any(kw in t for kw in keywords_ok)


def classify_area(title: str, desc: str = "") -> str:
    """Clasifica un puesto en un area basado en titulo y descripcion."""
    text = f"{title} {desc}".lower()
    for pattern, area in AREA_RULES:
        if re.search(pattern, text, re.IGNORECASE):
            return area
    return "Data Analytics"  # default


def job_id(title: str, company: str) -> str:
    """Genera un ID unico para evitar duplicados."""
    raw = f"{title.lower().strip()}|{company.lower().strip()}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def parse_relative_date(text: str) -> int:
    """Convierte texto relativo (hace 3 dias, 1 week ago) a numero de dias."""
    text = text.lower().strip()
    if not text:
        return 30

    # Hoy / Just posted / Recien publicado
    if any(w in text for w in ["hoy", "just", "recien", "today", "now", "hace 0", "0 d"]):
        return 0

    # Ayer
    if any(w in text for w in ["ayer", "yesterday", "1 d"]):
        return 1

    # Hace X dias / X days ago
    m = re.search(r"(\d+)\s*(d[ií]a|day|d\b|hr|hour|hora)", text)
    if m:
        n = int(m.group(1))
        if any(w in m.group(2) for w in ["hr", "hour", "hora"]):
            return 0
        return n

    # Hace X semanas / X weeks ago
    m = re.search(r"(\d+)\s*(semana|week|sem|wk)", text)
    if m:
        return int(m.group(1)) * 7

    # Hace X meses / X months ago
    m = re.search(r"(\d+)\s*(mes|month|mon)", text)
    if m:
        return int(m.group(1)) * 30

    # Fecha absoluta
    for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y"]:
        try:
            dt = datetime.strptime(text, fmt)
            return (datetime.now() - dt).days
        except ValueError:
            continue

    return 30  # default


# === SCRAPERS ===


def scrape_linkedin(keyword: str) -> list:
    """Busca en LinkedIn usando el endpoint publico de guest jobs."""
    jobs = []
    encoded_kw = quote_plus(keyword)
    encoded_loc = quote_plus("Lima, Peru")

    for start in [0, 25]:
        url = (
            f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={encoded_kw}&location={encoded_loc}"
            f"&f_TPR=r2592000&start={start}"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.find_all("div", class_="base-card")
            if not cards:
                cards = soup.find_all("li")

            for card in cards:
                title_el = card.find("h3", class_="base-search-card__title") or card.find("h3")
                company_el = card.find("h4", class_="base-search-card__subtitle") or card.find("h4")
                location_el = card.find("span", class_="job-search-card__location")
                date_el = card.find("time")
                link_el = card.find("a", class_="base-card__full-link") or card.find("a", href=True)

                if not title_el or not company_el:
                    continue

                title = title_el.get_text(strip=True)
                company = company_el.get_text(strip=True)
                location = location_el.get_text(strip=True) if location_el else "Lima"
                link = link_el["href"] if link_el and link_el.get("href") else ""

                # Filtrar: solo Lima y puestos de practicante/analista jr
                if "lima" not in location.lower() and "peru" not in location.lower() and "remoto" not in location.lower():
                    continue

                days = 30
                if date_el:
                    date_text = date_el.get("datetime", "") or date_el.get_text(strip=True)
                    if date_text and "-" in date_text:
                        try:
                            dt = datetime.fromisoformat(date_text.replace("Z", "+00:00").split("T")[0])
                            days = (datetime.now() - dt).days
                        except (ValueError, TypeError):
                            days = parse_relative_date(date_el.get_text(strip=True))
                    else:
                        days = parse_relative_date(date_el.get_text(strip=True))

                jobs.append({
                    "title": title,
                    "company": company,
                    "location": location,
                    "platform": "LinkedIn",
                    "area": classify_area(title),
                    "days": max(0, days),
                    "salary": "",
                    "url": link.split("?")[0] if link else "",
                    "id": job_id(title, company),
                    "reconocida": is_empresa_reconocida(company),
                })

        except Exception as e:
            print(f"  [LinkedIn] Error buscando '{keyword}': {e}")

        time.sleep(1.5)

    return jobs


def scrape_indeed(keyword: str, browser_page=None) -> list:
    """Busca en Indeed Peru usando Playwright (pagina reutilizada)."""
    jobs = []
    encoded_kw = quote_plus(keyword)
    url = f"https://pe.indeed.com/jobs?q={encoded_kw}&l=Lima&fromage=30"

    page = browser_page
    if not page:
        return jobs

    try:
        page.goto(url, timeout=25000, wait_until="domcontentloaded")
        page.wait_for_timeout(4000)

        html = page.content()

        # Detectar si Indeed bloqueo (CAPTCHA o pagina vacia)
        if "captcha" in html.lower() or "just a moment" in html.lower():
            print("CAPTCHA detectado, saltando...")
            return jobs

        soup = BeautifulSoup(html, "html.parser")

        cards = soup.find_all("div", class_="job_seen_beacon") or soup.find_all("div", class_="cardOutline")
        if not cards:
            # Intentar selectores alternativos
            cards = soup.find_all("div", class_=re.compile(r"job.*card|result.*card|tapItem"))

        for card in cards:
            title_el = card.find("h2", class_="jobTitle") or card.find("a", class_="jcs-JobTitle") or card.find("h2")
            company_el = card.find("span", attrs={"data-testid": "company-name"}) or card.find("span", class_="companyName") or card.find("span", class_=re.compile(r"company"))
            location_el = card.find("div", attrs={"data-testid": "text-location"}) or card.find("div", class_="companyLocation")
            date_el = card.find("span", class_="date") or card.find("span", attrs={"data-testid": "myJobsStateDate"})
            salary_el = card.find("div", class_="salary-snippet-container") or card.find("div", attrs={"data-testid": "attribute_snippet_testid"})

            if not title_el:
                continue

            title_link = title_el.find("a") or title_el
            title = title_link.get_text(strip=True)
            company = company_el.get_text(strip=True) if company_el else "Empresa"
            location = location_el.get_text(strip=True) if location_el else "Lima"

            href = ""
            a_tag = title_el.find("a") if title_el.name != "a" else title_el
            if a_tag and a_tag.get("href"):
                href = urljoin("https://pe.indeed.com", a_tag["href"])

            salary = ""
            if salary_el:
                salary = salary_el.get_text(strip=True)

            days = 7
            if date_el:
                days = parse_relative_date(date_el.get_text(strip=True))

            jobs.append({
                "title": title,
                "company": company,
                "location": location,
                "platform": "Indeed",
                "area": classify_area(title),
                "days": max(0, days),
                "salary": salary,
                "url": href,
                "id": job_id(title, company),
                "reconocida": is_empresa_reconocida(company),
            })

    except Exception as e:
        print(f"  [Indeed] Error buscando '{keyword}': {e}")

    time.sleep(2)
    return jobs


def scrape_computrabajo(keyword: str) -> list:
    """Busca en CompuTrabajo Peru."""
    jobs = []
    encoded_kw = keyword.replace(" ", "-")
    url = f"https://pe.computrabajo.com/trabajo-de-{encoded_kw}"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return jobs

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("article", class_="box_offer") or soup.find_all("div", class_="box_offer")

        if not cards:
            # Intento alternativo
            cards = soup.select("article.bRS, div.bRS, .iO")

        for card in cards:
            title_el = card.find("a", class_="js-o-link") or card.find("h1") or card.find("a", href=True)
            company_el = card.find("a", class_="fc_base") or card.find("span", class_="b_text")
            location_el = card.find("span", class_="pin") or card.find("p", class_="fs13")
            date_el = card.find("span", class_="fl") or card.find("p", class_="fs13")

            if not title_el:
                continue

            title = title_el.get_text(strip=True)
            if not title:
                continue

            company = company_el.get_text(strip=True) if company_el else "Empresa"
            location = location_el.get_text(strip=True) if location_el else "Lima"
            href = title_el.get("href", "")
            if href and not href.startswith("http"):
                href = urljoin("https://pe.computrabajo.com", href)

            days = 3
            if date_el:
                days = parse_relative_date(date_el.get_text(strip=True))

            jobs.append({
                "title": title,
                "company": company,
                "location": location,
                "platform": "CompuTrabajo",
                "area": classify_area(title),
                "days": max(0, days),
                "salary": "",
                "url": href,
                "id": job_id(title, company),
                "reconocida": is_empresa_reconocida(company),
            })

    except Exception as e:
        print(f"  [CompuTrabajo] Error buscando '{keyword}': {e}")

    time.sleep(1.5)
    return jobs


def scrape_bumeran(keyword: str, browser_page=None) -> list:
    """Busca en Bumeran Peru usando Playwright (pagina reutilizada)."""
    jobs = []
    encoded_kw = keyword.replace(" ", "-")
    url = f"https://www.bumeran.com.pe/empleos-busqueda-{encoded_kw}.html"

    page = browser_page
    if not page:
        return jobs

    try:
        page.goto(url, timeout=25000, wait_until="domcontentloaded")
        page.wait_for_timeout(4000)

        soup = BeautifulSoup(page.content(), "html.parser")

        # Buscar cards de empleo
        cards = soup.find_all("div", class_=re.compile(r"aviso|card|posting|result"))
        if not cards:
            cards = soup.find_all("a", href=re.compile(r"/empleos/"))

        for card in cards:
            title_el = card.find("h2") or card.find("a", class_=re.compile(r"titulo|title"))
            if not title_el and card.name == "a":
                title_el = card

            company_el = card.find("h3") or card.find("span", class_=re.compile(r"empresa|company"))

            if not title_el:
                continue

            title = title_el.get_text(strip=True)
            if not title or len(title) < 5:
                continue

            company = company_el.get_text(strip=True) if company_el else "Empresa"
            href = ""
            if title_el.name == "a":
                href = title_el.get("href", "")
            else:
                a_tag = card.find("a", href=True)
                if a_tag:
                    href = a_tag.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://www.bumeran.com.pe{href}"

            # Buscar fecha
            date_el = card.find("span", class_=re.compile(r"fecha|date|time|ago"))
            days = 7
            if date_el:
                days = parse_relative_date(date_el.get_text(strip=True))

            # Buscar salario
            salary_el = card.find("span", class_=re.compile(r"salario|salary|sueldo"))
            salary = salary_el.get_text(strip=True) if salary_el else ""

            jobs.append({
                "title": title,
                "company": company,
                "location": "Lima",
                "platform": "Bumeran",
                "area": classify_area(title),
                "days": max(0, days),
                "salary": salary,
                "url": href,
                "id": job_id(title, company),
                "reconocida": is_empresa_reconocida(company),
            })

    except Exception as e:
        print(f"  [Bumeran] Error buscando '{keyword}': {e}")

    time.sleep(2)
    return jobs


def scrape_jooble(keyword: str, browser_page=None) -> list:
    """Busca en Jooble Peru usando Playwright (necesita JS)."""
    jobs = []
    encoded_kw = quote_plus(keyword)
    page_url = f"https://pe.jooble.org/SearchResult?ukw={encoded_kw}&rgns=Lima"

    page = browser_page
    if not page:
        # Fallback con requests
        try:
            resp = requests.get(page_url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                return jobs
            html = resp.text
        except Exception as e:
            print(f"  [Jooble] Error: {e}")
            return jobs
    else:
        try:
            page.goto(page_url, timeout=25000, wait_until="domcontentloaded")
            page.wait_for_timeout(4000)
            html = page.content()
        except Exception as e:
            print(f"  [Jooble] Error navegando: {e}")
            return jobs

    try:
        soup = BeautifulSoup(html, "html.parser")

        # Jooble embeds job data in script tags as JSON
        scripts = soup.find_all("script")
        for script in scripts:
            text = script.string or ""
            if '"vacancies"' in text or '"items"' in text:
                match = re.search(r'"items"\s*:\s*(\[.*?\])\s*[,}]', text, re.DOTALL)
                if not match:
                    match = re.search(r'"vacancies"\s*:\s*(\[.*?\])\s*[,}]', text, re.DOTALL)
                if match:
                    try:
                        items = json.loads(match.group(1))
                        for item in items:
                            title = item.get("title", "").replace("<b>", "").replace("</b>", "")
                            company = item.get("company", "Empresa")
                            location = item.get("location", "Lima")
                            href = item.get("link", "") or item.get("url", "")
                            salary = item.get("salary", "")
                            date_text = item.get("date", "") or item.get("updated", "")
                            if not title:
                                continue
                            days = 7
                            if date_text:
                                days = parse_relative_date(date_text)
                            jobs.append({
                                "title": title, "company": company, "location": location,
                                "platform": "Jooble", "area": classify_area(title),
                                "days": max(0, days), "salary": salary if salary else "",
                                "url": href, "id": job_id(title, company),
                                "reconocida": is_empresa_reconocida(company),
                            })
                    except json.JSONDecodeError:
                        pass

        # Fallback: parsear HTML
        if not jobs:
            cards = soup.find_all("article") or soup.find_all("div", class_=re.compile(r"vacancy|job|_card"))
            for card in cards:
                title_el = card.find("a", class_=re.compile(r"link|title")) or card.find("h2") or card.find("a", href=True)
                company_el = card.find("span", class_=re.compile(r"company|employer"))
                date_el = card.find("span", class_=re.compile(r"date|time"))
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                if not title or len(title) < 5:
                    continue
                company = company_el.get_text(strip=True) if company_el else "Empresa"
                href = title_el.get("href", "")
                if href and not href.startswith("http"):
                    href = urljoin("https://pe.jooble.org", href)
                days = 7
                if date_el:
                    days = parse_relative_date(date_el.get_text(strip=True))
                jobs.append({
                    "title": title, "company": company, "location": "Lima",
                    "platform": "Jooble", "area": classify_area(title),
                    "days": max(0, days), "salary": "",
                    "url": href, "id": job_id(title, company),
                    "reconocida": is_empresa_reconocida(company),
                })

    except Exception as e:
        print(f"  [Jooble] Error parseando '{keyword}': {e}")

    time.sleep(2)
    return jobs


def scrape_talento_peru(keyword: str) -> list:
    """Busca en Talento Peru (portal del Estado peruano)."""
    jobs = []
    encoded_kw = quote_plus(keyword)
    # Intentar varias URLs posibles del API
    urls = [
        f"https://app.servir.gob.pe/DifusionOfertasExternoBackend/api/ofertas?numPagina=1&numRegistros=20&descripcionPuesto={encoded_kw}",
        f"https://www.servir.gob.pe/api/ofertas?numPagina=1&numRegistros=20&descripcionPuesto={encoded_kw}",
    ]
    url = urls[0]  # Usar la primera por defecto

    try:
        resp = requests.get(url, headers={**HEADERS, "Accept": "application/json"}, timeout=15)
        if resp.status_code != 200:
            return jobs

        data = resp.json()
        ofertas = data.get("listaOfertas", []) or data.get("data", []) or []

        for oferta in ofertas:
            title = oferta.get("descripcionPuesto", "") or oferta.get("titulo", "")
            company = oferta.get("descripcionEntidad", "") or oferta.get("entidad", "Estado")
            location = oferta.get("departamento", "Lima")
            href = oferta.get("urlDetalle", "")
            if not href:
                id_oferta = oferta.get("idOferta", "")
                if id_oferta:
                    href = f"https://app.servir.gob.pe/DifusionOfertasExterno/faces/consultas/oferta.xhtml?idOferta={id_oferta}"

            if not title:
                continue

            days = 3
            fecha = oferta.get("fechaPublicacion", "")
            if fecha:
                try:
                    dt = datetime.strptime(fecha[:10], "%Y-%m-%d")
                    days = (datetime.now() - dt).days
                except (ValueError, TypeError):
                    pass

            jobs.append({
                "title": title,
                "company": company,
                "location": location,
                "platform": "Talento Perú",
                "area": classify_area(title),
                "days": max(0, days),
                "salary": oferta.get("rangoSalarial", ""),
                "url": href,
                "id": job_id(title, company),
                "reconocida": is_empresa_reconocida(company),
            })

    except Exception as e:
        print(f"  [Talento Peru] Error buscando '{keyword}': {e}")

    time.sleep(1)
    return jobs


# === MAIN ===


def main():
    print(f"=== Scraper de Practicas para Estadistica ===")
    print(f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Keywords: {len(KEYWORDS)}")
    print(f"Playwright disponible: {HAS_PLAYWRIGHT}")
    print()

    all_jobs = {}  # id -> job (para deduplicar)

    # --- Plataformas que NO necesitan Playwright ---
    simple_scrapers = [
        ("LinkedIn", scrape_linkedin),
        ("CompuTrabajo", scrape_computrabajo),
        ("Talento Perú", scrape_talento_peru),
    ]

    for platform_name, scraper_fn in simple_scrapers:
        print(f"\n--- {platform_name} ---")
        platform_count = 0
        for kw in KEYWORDS:
            print(f"  Buscando: {kw}...", end=" ", flush=True)
            results = scraper_fn(kw)
            new = 0
            for job in results:
                if job["id"] not in all_jobs and job["days"] <= MAX_DAYS_OLD:
                    if not is_practicante(job["title"]):
                        continue
                    all_jobs[job["id"]] = job
                    new += 1
            platform_count += new
            print(f"{len(results)} encontrados, {new} nuevos")
        print(f"  Total {platform_name}: {platform_count} puestos unicos")

    # --- Plataformas que NECESITAN Playwright (un solo navegador compartido) ---
    if HAS_PLAYWRIGHT:
        pw_scrapers = [
            ("Indeed", scrape_indeed),
            ("Bumeran", scrape_bumeran),
            ("Jooble", scrape_jooble),
        ]

        print(f"\n>>> Iniciando navegador Playwright para Indeed, Bumeran y Jooble...")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                    ]
                )
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    viewport={"width": 1366, "height": 768},
                    locale="es-PE",
                )
                # Ocultar webdriver
                context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                pw_page = context.new_page()

                for platform_name, scraper_fn in pw_scrapers:
                    print(f"\n--- {platform_name} ---")
                    platform_count = 0
                    # Usar menos keywords para plataformas con Playwright (mas lento)
                    pw_keywords = KEYWORDS[:10]  # Solo las 10 mas importantes
                    for kw in pw_keywords:
                        print(f"  Buscando: {kw}...", end=" ", flush=True)
                        results = scraper_fn(kw, browser_page=pw_page)
                        new = 0
                        for job in results:
                            if job["id"] not in all_jobs and job["days"] <= MAX_DAYS_OLD:
                                if not is_practicante(job["title"]):
                                    continue
                                all_jobs[job["id"]] = job
                                new += 1
                        platform_count += new
                        print(f"{len(results)} encontrados, {new} nuevos")
                    print(f"  Total {platform_name}: {platform_count} puestos unicos")

                browser.close()
            print(">>> Navegador Playwright cerrado.")
        except Exception as e:
            print(f">>> Error con Playwright: {e}")
    else:
        print("\n>>> Playwright no disponible. Indeed, Bumeran y Jooble no se buscaran.")

    # Ordenar por dias (mas recientes primero)
    jobs_list = sorted(all_jobs.values(), key=lambda j: j["days"])

    # Guardar JSON
    output = {
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total": len(jobs_list),
        "platforms": list(set(j["platform"] for j in jobs_list)),
        "companies": len(set(j["company"] for j in jobs_list)),
        "jobs": jobs_list,
    }

    out_path = Path(__file__).parent / "data" / "jobs.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n=== Resultado ===")
    print(f"Total puestos: {len(jobs_list)}")
    print(f"Plataformas: {', '.join(output['platforms'])}")
    print(f"Empresas: {output['companies']}")
    print(f"Guardado en: {out_path}")

    # Stats por area
    areas = {}
    for j in jobs_list:
        areas[j["area"]] = areas.get(j["area"], 0) + 1
    print(f"\nPor area:")
    for area, count in sorted(areas.items(), key=lambda x: -x[1]):
        print(f"  {area}: {count}")


if __name__ == "__main__":
    main()
