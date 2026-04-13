# Instagram Follower Scraper — Metrika/MXM

Herramienta CLI en Python para extraer datos públicos de seguidores de cuentas de Instagram y exportarlos como lista de leads (CSV o JSON). Replica la funcionalidad core de Mailerfind sin el módulo de envío de emails.

---

## Requisitos

- Python 3.10+
- Una cuenta de Instagram dedicada al scraping — **nunca uses tu cuenta personal**. Instagram puede banear la cuenta si detecta actividad automatizada masiva. Creá una cuenta descartable específica para esto.
- Opcional: lista de proxies residenciales para volúmenes grandes

---

## Instalación

```bash
git clone <repo-url>
cd mailfinde-wraper
pip install -r requirements.txt
cp .env.example .env
```

Editá el `.env` con tus credenciales:

```
IG_USERNAME=tu_usuario
IG_PASSWORD=tu_password
IG_SESSIONID=tu_sessionid   # opcional pero recomendado (ver abajo)
```

---

## Primer login: cómo obtener el Session ID

Si Instagram bloquea el login desde una IP nueva (error `BadPassword` aunque la contraseña sea correcta), usá el `sessionid` del browser:

1. Abrí Instagram en Chrome y logueate con la cuenta scraper
2. Presioná `F12` → pestaña **Application** → **Cookies** → `https://www.instagram.com`
3. Copiá el valor de la cookie `sessionid`
4. Pegalo en el `.env` como `IG_SESSIONID=<valor>`

Esto bypasea el login y usa la sesión ya validada del browser.

---

## Uso

### Ver info de una cuenta (sin extraer nada)

```bash
python scraper.py cocacola --dry-run
```

Salida de ejemplo:
```
--- Dry Run: @cocacola ---
  Full name     : Coca-Cola
  Followers     : 3,315,860
  Is public     : True
  Is business   : True
```

### Test rápido (primeros 10 seguidores)

```bash
python scraper.py cocacola --limit 10
```

### Extracción completa

```bash
python scraper.py cocacola
```

### Con proxies

```bash
python scraper.py cocacola --proxy-file proxies.txt --delay 3
```

### Exportar en JSON

```bash
python scraper.py cocacola --format json --output-dir ./exports
```

### Retomar extracción interrumpida

```bash
python scraper.py cocacola --resume
```

---

## Opciones CLI completas

| Flag | Default | Descripción |
|------|---------|-------------|
| `username` | — | Username objetivo (sin @) |
| `--format` | `csv` | Formato de salida: `csv` o `json` |
| `--limit N` | todos | Extraer solo los primeros N seguidores |
| `--delay N` | `2` | Segundos de delay base entre requests |
| `--proxy-file PATH` | — | Archivo con lista de proxies |
| `--dry-run` | — | Solo muestra info de la cuenta |
| `--resume` | — | Retoma desde el último checkpoint |
| `--output-dir PATH` | `./output` | Directorio de salida |
| `--checkpoint-every N` | `100` | Guardar checkpoint cada N perfiles |

---

## Formato de salida

### CSV (`output/{username}_{timestamp}.csv`)

| Columna | Descripción |
|---------|-------------|
| `username` | Usuario de Instagram |
| `full_name` | Nombre completo |
| `email` | Email (de bio o campo business) |
| `phone` | Teléfono (de bio o campo business) |
| `website` | URL externa del perfil |
| `location` | Ciudad (cuentas business) |
| `bio` | Texto completo de la bio |
| `is_business` | `True` / `False` |
| `business_category` | Categoría (ej: "Software", "Restaurant") |
| `followers_count` | Seguidores |
| `following_count` | Siguiendo |

### JSON
Misma estructura, un objeto por perfil en un array.

---

## Archivos generados

```
output/
  {username}_{timestamp}.csv     # resultado final
  {username}_failed.txt          # perfiles que fallaron tras 3 reintentos

logs/
  {username}_{timestamp}.log     # log completo de la sesión

checkpoints/
  {username}.jsonl               # datos parciales (se borra al completar)
  {username}.meta.json           # cursor + ids procesados
```

---

## Proxies

Formato del archivo de proxies (uno por línea):

```
http://ip:port
http://usuario:password@ip:port
socks5://ip:port
```

El script rota proxies automáticamente cada 50 perfiles y marca como inactivo cualquier proxy que falle.

---

## Resiliencia ante interrupciones

Si el script se corta (Ctrl+C, error de red, rate limit extremo):

- Los datos ya recopilados están guardados en `checkpoints/{username}.jsonl`
- Al volver a correr con el mismo username, pregunta si retomar o empezar de cero
- Con `--resume` retoma sin preguntar

```bash
python scraper.py cocacola --resume
```

---

## Límites y rate limiting

- Instagram limita agresivamente las requests automatizadas
- El script implementa backoff exponencial: empieza en 60s ante un 429, duplica hasta 15 minutos
- Para volúmenes de 10,000+ seguidores se recomienda usar proxies residenciales
- Tasa estimada: ~1,000 perfiles/hora con proxies activos y delay de 2s

---

## Estructura del proyecto

```
mailfinde-wraper/
├── scraper.py              # Entry point CLI
├── config.py               # Valores por defecto
├── requirements.txt
├── .env.example
├── extractors/
│   ├── followers.py        # Paginación de seguidores
│   ├── profile.py          # Enriquecimiento de perfil
│   └── parsers.py          # Regex para emails y teléfonos en bios
├── exporters/
│   ├── csv_exporter.py
│   └── json_exporter.py
└── utils/
    ├── rate_limiter.py     # Backoff exponencial + jitter ±30%
    ├── proxy.py            # Rotación de proxies
    ├── checkpoint.py       # Guardado incremental + signal handler
    └── logger.py           # Logs a archivo y consola
```

---

## Seguridad

- Las credenciales van en `.env` (está en `.gitignore`, nunca se sube al repo)
- El `sessionid` expira cuando cerrás sesión en el browser — si deja de funcionar, copiá uno nuevo
- Usá una cuenta de Instagram dedicada para scraping, no tu cuenta personal

---

## GDPR

Solo se recopilan datos que el usuario ha hecho públicos en su perfil. Cuentas privadas se omiten automáticamente. Para excluir un usuario de todas las extracciones, agregá su username a `exclusion_list.txt` (una línea por username).
